# -*- coding: utf-8 -*-
import logging

from brewtils.models import Request
from pymongo import ASCENDING, DESCENDING, IndexModel, UpdateMany
from pymongo.errors import OperationFailure

import beer_garden.config as config
from beer_garden.db.mongo.api import get_db
from beer_garden.db.mongo.schema import MongoSchema
from beer_garden.errors import IndexOperationError

logger = logging.getLogger(__name__)


def update_request_ttl_indexes(command_type, ttl, previous_ttl):

    request_index = f"{command_type.lower()}_updated_at_index_tt"
    gridfs_index = f"{command_type.lower()}_updated_at_gridfs_index_ttl"
    gridfs_chunk_index = f"{command_type.lower()}_updated_at_gridfs_chunk_index_ttl"
    raw_file_index = f"{command_type.lower()}_updated_at_raw_file_index_ttl"
    file_index = f"{command_type.lower()}_updated_at_file_index_ttl"
    file_chunk_index = f"{command_type.lower()}_updated_at_file_chunk_index_ttl"

    if ttl != previous_ttl or ttl < 0:
        if request_index in get_db()["request"].index_information():
            get_db()["request"].drop_index(request_index)
            logger.warning(f"Dropped old {request_index} index")

        if gridfs_index in get_db()["fs.files"].index_information():
            get_db()["fs.files"].drop_index(gridfs_index)
            logger.warning(f"Dropped old {gridfs_index} index")

        if gridfs_chunk_index in get_db()["fs.chunks"].index_information():
            get_db()["fs.chunks"].drop_index(gridfs_chunk_index)
            logger.warning(f"Dropped old {gridfs_chunk_index} index")

        if file_index in get_db()["file"].index_information():
            get_db()["file"].drop_index(file_index)
            logger.warning(f"Dropped old {file_index} index")

        if file_chunk_index in get_db()["file_chunk"].index_information():
            get_db()["file_chunk"].drop_index(file_chunk_index)
            logger.warning(f"Dropped old {file_chunk_index} index")

    if ttl > -1:
        if request_index not in get_db()["request"].index_information():
            get_db()["request"].create_index(
                [("updated_at", 1)],
                name=request_index,
                expireAfterSeconds=ttl * 60,
                partialFilterExpression={
                    "root_command_type": command_type,
                    "status": {"$in": list(Request.COMPLETED_STATUSES)},
                },
            )
            logger.warning(f"Created new {request_index} index")

        if gridfs_index not in get_db()["fs.files"].index_information():
            get_db()["fs.files"].create_index(
                [("updated_at", 1)],
                name=gridfs_index,
                expireAfterSeconds=ttl * 60,
                partialFilterExpression={
                    "root_command_type": command_type,
                    "status": {"$in": list(Request.COMPLETED_STATUSES)},
                },
            )
            logger.warning(f"Created new {gridfs_index} index")

        if gridfs_chunk_index not in get_db()["fs.chunks"].index_information():
            get_db()["fs.chunks"].create_index(
                [("updated_at", 1)],
                name=gridfs_chunk_index,
                expireAfterSeconds=ttl * 60,
                partialFilterExpression={
                    "root_command_type": command_type,
                    "status": {"$in": list(Request.COMPLETED_STATUSES)},
                },
            )
            logger.warning(f"Created new {gridfs_chunk_index} index")

        if raw_file_index not in get_db()["raw_file"].index_information():
            get_db()["raw_file"].create_index(
                [("updated_at", 1)],
                name=raw_file_index,
                expireAfterSeconds=ttl * 60,
                partialFilterExpression={
                    "root_command_type": command_type,
                    "status": {"$in": list(Request.COMPLETED_STATUSES)},
                },
            )
            logger.warning(f"Created new {raw_file_index} index")

        if file_index not in get_db()["file"].index_information():
            get_db()["file"].create_index(
                [("updated_at", 1)],
                name=file_index,
                expireAfterSeconds=ttl * 60,
                partialFilterExpression={
                    "owner_type": "REQUEST",
                    "root_command_type": command_type,
                    "status": {"$in": list(Request.COMPLETED_STATUSES)},
                },
            )
            logger.warning(f"Created new {file_index} index")

        if file_chunk_index not in get_db()["file_chunk"].index_information():
            get_db()["file_chunk"].create_index(
                [("updated_at", 1)],
                name=file_chunk_index,
                expireAfterSeconds=ttl * 60,
                partialFilterExpression={
                    "owner_type": "REQUEST",
                    "root_command_type": command_type,
                    "status": {"$in": list(Request.COMPLETED_STATUSES)},
                },
            )
            logger.warning(f"Created new {file_chunk_index} index")


def update_file_ttl_indexes(ttl, previous_ttl):

    file_index = "updated_at_file_index_ttl"
    file_chunk_index = "updated_at_file_chunk_index_ttl"

    if ttl != previous_ttl or ttl < 0:

        if file_index in get_db()["file"].index_information():
            get_db()["file"].drop_index(file_index)
            logger.warning(f"Dropped old {file_index} index")

        if file_chunk_index in get_db()["file_chunk"].index_information():
            get_db()["file_chunk"].drop_index(file_chunk_index)
            logger.warning(f"Dropped old {file_chunk_index} index")

    if ttl > -1:

        if file_index not in get_db()["file"].index_information():
            get_db()["file"].create_index(
                [("updated_at", 1)],
                name=file_index,
                expireAfterSeconds=ttl * 60,
                partialFilterExpression={
                    "owner_type": "JOB",
                    "job": None,
                },
            )
            logger.warning(f"Created new {file_index} index")

        if file_chunk_index not in get_db()["file_chunk"].index_information():
            get_db()["file_chunk"].create_index(
                [("updated_at", 1)],
                name=file_chunk_index,
                expireAfterSeconds=ttl * 60,
                partialFilterExpression={
                    "owner": None,
                },
            )
            logger.warning(f"Created new {file_chunk_index} index")


def update_ttl_indexes():

    action_ttl = config.get("db.prune.ttl.action", default=-1)
    info_ttl = config.get("db.prune.ttl.info", default=15)
    file_ttl = config.get("db.prune.ttl.file", default=15)

    previous_config = get_db()["configuration"].find_one()

    if not previous_config:
        previous_config = {}

    # TEMP and ADMIN are given 1 minute TTLs by default
    # This is to ensure that APIs can recall the request
    # before the TTL expires

    update_request_ttl_indexes(
        "ACTION", action_ttl, previous_config.get("action_ttl", -1)
    )
    update_request_ttl_indexes("INFO", info_ttl, previous_config.get("info_ttl", 15))
    update_request_ttl_indexes("TEMP", 1, 1)
    update_request_ttl_indexes("ADMIN", 1, 1)

    update_file_ttl_indexes(file_ttl, previous_config.get("file_ttl", 15))


def ensure_indexes(schema: MongoSchema):
    existing = get_db()[schema.collection].index_information()

    schema_indexes = []
    for spec_index in schema.indexes:
        if isinstance(spec_index, dict):

            if spec_index["name"] not in existing:
                logger.warning(
                    "Found missing %s index for %s, about to build it. This could "
                    "take a while :)",
                    spec_index["name"],
                    schema.collection,
                )

            new_index = {"background": True}
            fields = []
            for key, value in spec_index.items():
                if key == "fields":
                    fields = value
                else:
                    new_index[key] = value

            ordered_fields = []
            for field in fields:
                if field.startswith("-"):
                    ordered_fields.append((field[1:], DESCENDING))
                else:
                    ordered_fields.append((field, ASCENDING))

            if "expireAfterSeconds" in new_index and len(ordered_fields) > 1:
                raise IndexOperationError("Expiration can only have one target field")
            schema_indexes.append(IndexModel(ordered_fields, **new_index))

    if len(schema_indexes) > 0:
        get_db()[schema.collection].create_indexes(schema_indexes)


def check_indexes(schema: MongoSchema):
    """Ensures indexes are correct.

    If any indexes are missing they will be created.

    If any of them are 'wrong' (fields have changed, etc.) all the indexes for
    that collection will be dropped and rebuilt.

    Args:
        schema (MongoSchema): The model schema

    Returns:
        None

    Raises:
        beergarden.IndexOperationError
    """

    try:

        existing = get_db()[schema.collection].index_information()

        if schema.collection == "request" and "parent_instance_index" in existing:
            raise IndexOperationError("Old Request index found, rebuilding")

        # Build up list of current indexes
        spec_indexes = []
        for spec_index in schema.indexes:
            if isinstance(spec_index, dict):
                spec_indexes.append(spec_index["name"])
            elif isinstance(spec_index, str):
                raise IndexOperationError(
                    f"Index {spec_index} does not have name, must rebuild all indexes"
                )

        # Only check for BG created indexes that end in "_index"
        # This skips manual pruner indexes because they end in "_index_ttl"
        for index, _ in existing.items():
            if index.endswith("_index") and index and index not in spec_indexes:
                logger.warning(
                    "Found extra %s index for %s, about to delete it. This could "
                    "take a while :)",
                    index,
                    schema.collection,
                )
                get_db()[schema.collection].drop_index(index)

        ensure_indexes(schema)

    except (IndexOperationError, OperationFailure):
        logger.warning(
            "%s collection indexes verification failed, attempting to rebuild",
            schema.collection,
        )

        # Unfortunately mongoengine sucks. The index that failed is only
        # returned as part of the error message. I REALLY don't want to parse
        # an error string to find the index to drop. Also, ME only verifies /
        # creates the indexes in bulk - there's no way to iterate through the
        # index definitions and try them one by one. Since our indexes should be
        # small and built in the background anyway just redo all of them

        try:
            get_db()[schema.collection].drop_indexes()
            logger.warning("Dropped indexes for %s collection", schema.collection)
        except OperationFailure:
            logger.error(
                "Dropping %s indexes failed, please check the database configuration",
                schema.collection,
            )
            raise

        if schema.collection == "request":
            logger.warning(
                "Request definition is potentially out of date. About to check and "
                "update if necessary - this could take several minutes."
            )

            # bg-utils 2.3.3 -> 2.3.4 create the `has_parent` field
            _update_request_has_parent_model()

            logger.warning("Request definition check/update complete.")

        try:
            ensure_indexes(schema)
            logger.warning("%s indexes rebuilt successfully", schema.collection)
        except OperationFailure:
            logger.error(
                "%s index rebuild failed, please check the database configuration",
                schema.collection,
            )
            raise


def _update_request_has_parent_model():
    from .schema import Request as SchemaRequest

    updates = []
    updates.append(UpdateMany({"parent_id": None}, {"$set": {"has_parent": False}}))
    updates.append(
        UpdateMany(
            {"parent_id": {"$not": {"$eq": None}}}, {"$set": {"has_parent": True}}
        )
    )
    get_db()[SchemaRequest.collection].bulk_write(updates, ordered=False)
