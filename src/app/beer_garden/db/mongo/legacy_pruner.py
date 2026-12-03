# -*- coding: utf-8 -*-
import logging
from datetime import datetime, timedelta, timezone

from bson import ObjectId

import beer_garden.config as config
import beer_garden.db.api as db
from beer_garden.db.mongo.schema import File, FileChunk, Job, Request
from beer_garden.errors import NotFoundException

logger = logging.getLogger(__name__)

display_name = "Legacy Mongo Pruner"


def prune_by_name(ttl_name):
    prune_requests(ttl_name)


def prune_info_requests():
    prune_by_name("info")


def prune_action_requests():
    prune_by_name("action")


def prune_admin_requests():
    prune_by_name("admin")


def prune_temp_requests():
    prune_by_name("temp")


def prune_requests(ttl_name):

    batch_size = config.get("db.prune.batch_size")
    current_time = datetime.now(timezone.utc)

    if ttl_name in ["admin", "temp"]:
        ttl_length = config.get("db.prune.interval", default=15)
    else:
        ttl_length = config.get(f"db.prune.ttl.{ttl_name}")

    raw_query = {
        "$and": [
            {"updated_at": {"$lt": current_time - timedelta(minutes=ttl_length)}},
            {"status": {"$in": ["SUCCESS", "CANCELED", "ERROR"]}},
        ]
    }

    if ttl_name == "admin":

        raw_query = db.combine_raw_query(
            raw_query,
            {"$or": [{"has_parent": False}, {"has_parent": None}, {"parent_id": None}]},
        )
        raw_query = db.combine_raw_query(raw_query, {"command_type": "ADMIN"})

    elif ttl_name == "temp":
        raw_query = db.combine_raw_query(raw_query, {"command_type": "TEMP"})
    elif ttl_name == "action":
        raw_query = db.combine_raw_query(
            raw_query,
            {"$or": [{"has_parent": False}, {"has_parent": None}, {"parent_id": None}]},
        )
        raw_query = db.combine_raw_query(
            raw_query,
            {
                "$or": [
                    {"command_type": "ACTION"},
                    {"command_type": None},
                    {"command_type": {"$exists": False}},
                ]
            },
        )
    elif ttl_name == "info":
        raw_query = db.combine_raw_query(
            raw_query,
            {"$or": [{"has_parent": False}, {"has_parent": None}, {"parent_id": None}]},
        )
        raw_query = db.combine_raw_query(raw_query, {"command_type": "INFO"})

    request_cursor = db.get_db()[Request.collection].query(raw_query, {"_id": 1})

    request_ids = []

    prune_request_cursor(
        request_cursor,
        batch_size,
        "Expired",
        request_ids,
    )

    if len(request_ids) > 0:
        delete_requests(
            batch_size,
            request_ids,
            "Expired",
        )


def prune_request_cursor(
    request_cursor,
    batch_size,
    label,
    request_ids,
):
    """
    Helper function to prune a cursor of requests
    request_ids, request_raw_files, request_grids_fs_files modify the list in place
    so parent function can access for final delete
    """
    for request in request_cursor:
        try:
            request_ids.append(request["_id"])

            # Get children
            if request:
                child_cursor = db.get_db()[Request.collection].query(
                    {"parent_id": str(request["_id"])}, {"_id": 1}
                )
                prune_request_cursor(child_cursor, batch_size, label, request_ids)

        except NotFoundException:
            logger.error(
                f"NotFoundException: Attempted to delete request {request.id} "
                "but does not exist in database"
            )


def delete_requests(batch_size, request_ids, label):

    if batch_size > 0:

        for batch in [
            request_ids[i : i + batch_size]
            for i in range(0, len(request_ids), batch_size)
        ]:
            db.get_db()[File.collection].update_many(
                {"owner_id": {"$in": batch}, "owner_type": "REQUEST"},
                {"$set": {"owner_type": None}},
            )
            db.get_db()[Request.collection].delete_many({"_id": {"$in": batch}})
            db.get_db()["fs.chunks"].delete_many({"request_id": {"$in": batch}})
            db.get_db()["fs.files"].delete_many({"request_id": {"$in": batch}})

    else:

        db.get_db()["fs.chunks"].delete_many({"request_id": {"$in": request_ids}})
        db.get_db()["fs.files"].delete_many({"request_id": {"$in": request_ids}})
        db.get_db()[File.collection].update_many(
            {"owner_id": {"$in": request_ids}, "owner_type": "REQUEST"},
            {"$set": {"owner_type": None}},
        )
        db.get_db()[Request.collection].delete_many({"_id": {"$in": request_ids}})

    logger.error(f"{len(request_ids)} {label} Requests deleted")


def prune_files():
    ttl_length = config.get("db.prune.ttl.file")

    if ttl_length > -1:

        file_ids = []
        gridfs_ids = []

        delete_older_than = datetime.now(timezone.utc) - timedelta(minutes=ttl_length)
        batch_size = config.get("db.prune.batch_size")

        try:
            for file in db.get_db()[File.collection].query(
                {
                    "$and": [
                        {"updated_at": {"$lt": delete_older_than}},
                        {"owner_type": None},
                    ]
                },
                {"_id": 1},
            ):
                file_ids.append(file["_id"])
                if batch_size > 0 and len(file_ids) > batch_size:
                    delete_files(batch_size, file_ids, gridfs_ids, "Expired")
        finally:
            if len(file_ids) > 0:
                delete_files(batch_size, file_ids, gridfs_ids, "Expired")


def delete_files(batch_size, file_ids, gridfs_ids, label):

    if batch_size > 0:
        for batch in [
            file_ids[i : i + batch_size] for i in range(0, len(file_ids), batch_size)
        ]:
            db.get_db()[FileChunk.collection].delete_many(
                {"files_id": {"$in": [str(raw_id) for raw_id in batch]}}
            )
            db.get_db()[File.collection].delete_many({"_id": {"$in": batch}})

    else:
        db.get_db()[FileChunk.collection].delete_many(
            {"files_id": {"$in": [str(raw_id) for raw_id in file_ids]}}
        )
        db.get_db()[File.collection].delete_many({"_id": {"$in": file_ids}})

        db.get_db()["fs.chunks"].delete_many(
            {"files_id": {"$in": [str(raw_id) for raw_id in gridfs_ids]}}
        )
        db.get_db()["fs.files"].delete_many({"_id": {"$in": gridfs_ids}})

    logger.error(f"{len(file_ids)} {label} Files deleted")

    if len(gridfs_ids) > 0:
        logger.debug(f"{len(gridfs_ids)} GridFS files deleted " f"for {label} Files")


def prune_orphan_files():
    ttl = config.get("db.prune.interval", default=15)
    if ttl < 0:
        return
    timeout = datetime.now(timezone.utc) - timedelta(minutes=ttl)

    batch_size = config.get("db.prune.batch_size")
    orphaned_files = db.get_db()[File.collection].query(
        {"updated_at": {"$lte": timeout}}, {"_id": 1, "owner_id": 1, "owner_type": 1}
    )
    if batch_size > 0:
        prune_orphan_file_records(orphaned_files.batch_size(batch_size))
    else:
        prune_orphan_file_records(orphaned_files)


def prune_orphan_file_records(orphaned_files):
    counter = 0

    file_ids = []
    try:
        for file in orphaned_files:
            try:
                if file["owner_type"] == "JOB":
                    if (
                        db.get_db()[Job.collection].count_documents(
                            {"_id": ObjectId(file["owner_id"])}, limit=1
                        )
                        == 0
                    ):
                        file_ids.append(file["_id"])
                elif file["owner_type"] == "REQUEST":
                    if (
                        db.get_db()[Request.collection].count_documents(
                            {"_id": ObjectId(file["owner_id"])}, limit=1
                        )
                        == 0
                    ):
                        file_ids.append(file["_id"])
            except NotFoundException:
                file.delete()
                counter = counter + 1
    finally:

        if len(file_ids) > 0:
            db.get_db()[File.collection].delete_many({"_id": {"$in": file_ids}})
            logger.error(f"{len(file_ids)} Files missing owner, deleted orphans")

        else:
            logger.debug("No missed owners for Files")


def prune_missed_temp_command():
    """
    If the completion event is missed for a TEMP event, clean up the
    Request from the database
    """
    ttl = config.get("db.prune.interval", default=15)
    if ttl < 0:
        return
    timeout = datetime.now(timezone.utc) - timedelta(minutes=ttl)

    raw_filter = {
        "$and": [
            {"command_type": "TEMP"},
            {"status": {"$in": ["CANCELED", "SUCCESS", "ERROR", "INVALID"]}},
            {"updated_at": {"$lte": timeout}},
            {"has_parent": True},
        ]
    }

    batch_size = config.get("db.prune.batch_size")

    temp_requests = db.get_db()[Request.collection].query(
        raw_filter, {"_id": 1, "parent_id": 1}
    )
    if batch_size > 0:
        prune_missed_temp_requests(temp_requests.batch_size(batch_size))
    else:
        prune_missed_temp_requests(temp_requests)


def prune_missed_temp_requests(temp_requests):
    request_ids = []
    try:
        for request in temp_requests:
            if (
                db.get_db()[Request.collection].count_documents(
                    {
                        "_id": ObjectId(request["parent_id"]),
                        "status": {
                            "$in": [
                                "CREATED",
                                "RECEIVED",
                                "IN_PROGRESS",
                            ]
                        },
                    },
                    limit=1,
                )
                == 0
            ):
                request_ids.append(request["_id"])
    finally:

        if len(request_ids) > 0:
            db.get_db()[Request.collection].delete_many({"_id": {"$in": request_ids}})
            logger.error(
                f"{len(request_ids)} TEMP Requests deleted due to "
                "Parent Request is completed or missing"
            )

        else:
            logger.debug("No missed TEMP Requests")


def prune_grid_fs():
    """
    Helper function to remove files from GridFS that are no longer
    referenced by the database.
    """

    prune_config_ttl = config.get("db.prune.ttl", default=15)
    file_threshold = prune_config_ttl.get("file")

    max_request_size = max(
        [prune_config_ttl.get("info"), prune_config_ttl.get("action")]
    )
    if max_request_size > 0:
        if file_threshold > 0:
            file_threshold = file_threshold + max_request_size
        else:
            file_threshold = max_request_size

    if file_threshold > 0:
        timeout = datetime.now(timezone.utc) - timedelta(minutes=file_threshold)

        files = db.get_db()["fs.files"]

        filter = {"uploadDate": {"$lte": timeout}}

        batch_size = config.get("db.prune.batch_size")

        if batch_size > 0:
            total_files = files.count_documents(filter) + 1

            batches = round(total_files / batch_size) + 1

            for i in range(batches, 0, -1):
                outstanding_files = (
                    files.find(filter, {"_id": 1, "request_id": 1})
                    .limit(batch_size)
                    .skip(batch_size * (i - 1))
                )
                prune_grid_fs_files(files, list(outstanding_files))

        else:
            outstanding_files = files.find(filter, {"_id": 1, "request_id": 1})
            prune_grid_fs_files(files, list(outstanding_files))


def prune_grid_fs_files(files, outstanding_files):

    # This should be a small subset of grid fs files, so check each individually
    # Then bulk delete
    outstanding_ids = []
    for outstanding_file in outstanding_files:
        if "request_id" not in outstanding_file or (
            Request.objects(id=outstanding_file["request_id"]).only("id").count() == 0
        ):
            outstanding_ids.append(outstanding_file["_id"])

    counter = len(outstanding_ids)

    if counter > 0:
        db.get_db()["fs.chunks"].delete_many({"files_id": {"$in": outstanding_ids}})
        files.delete_many({"_id": {"$in": outstanding_ids}})
        logger.error(f"Deleted {counter} orphaned files from GridFS")

    else:
        logger.debug("No orphaned files found in GridFS")


def prune_orphan_command_type_info():
    prune_orphan_command_type("INFO")


def prune_orphan_command_type_action():
    prune_orphan_command_type("ACTION")


def prune_orphan_command_type_admin():
    prune_orphan_command_type("ADMIN")


def prune_orphan_command_type(command_type):
    ttl = config.get("db.prune.interval", default=15)

    if command_type == "ACTION":
        cmd_ttl_length = config.get("db.prune.ttl.action")
        if cmd_ttl_length > 0:
            ttl = ttl + cmd_ttl_length
    elif command_type == "INFO":
        cmd_ttl_length = config.get("db.prune.ttl.info")
        if cmd_ttl_length > 0:
            ttl = ttl + cmd_ttl_length

    timeout = datetime.now(timezone.utc) - timedelta(minutes=ttl)

    raw_filter = {
        "$and": [
            {"command_type": command_type},
            {"status": {"$in": ["CANCELED", "SUCCESS", "ERROR", "INVALID"]}},
            {"updated_at": {"$lte": timeout}},
            {"has_parent": True},
        ]
    }

    batch_size = config.get("db.prune.batch_size")

    orphaned_requests = db.get_db()[Request.collection].query(
        raw_filter, {"_id": 1, "parent_id": 1}
    )
    if batch_size > 0:
        prune_orphan_requests(
            orphaned_requests.batch_size(batch_size),
            command_type,
            batch_size=batch_size,
        )
    else:
        prune_orphan_requests(orphaned_requests, command_type)


def prune_orphan_requests(orphaned_requests, command_type, batch_size=None):
    request_ids = []

    try:
        for request in orphaned_requests:
            if (
                db.get_db()[Request.collection].count_documents(
                    {"_id": ObjectId(request["parent_id"])}, limit=1
                )
                == 0
            ):
                request_ids.append(request["_id"])

    finally:

        if len(request_ids) > 0:
            db.get_db()[Request.collection].delete_many({"_id": {"$in": request_ids}})
            logger.error(
                (
                    f"{len(request_ids)} orphaned {command_type} Requests deleted "
                    f"{', batch size: ' + str(batch_size) if batch_size else ''}"
                )
            )

        else:
            logger.debug(
                (
                    f"No orphaned {command_type} Requests "
                    f"{', batch size: ' + str(batch_size) if batch_size else ''}"
                )
            )
