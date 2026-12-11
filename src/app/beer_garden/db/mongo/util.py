# -*- coding: utf-8 -*-
import logging
from datetime import datetime, timedelta, timezone

from brewtils.errors import ModelValidationError
from brewtils.models import Connection, Event, Events
from bson.objectid import ObjectId
from packaging.version import Version
from pymongo import MongoClient
from pymongo.errors import CollectionInvalid

import beer_garden
import beer_garden.config as config
from beer_garden.db.mongo.api import get_db
from beer_garden.db.mongo.indexes import check_indexes, update_ttl_indexes
from beer_garden.db.mongo.migration import ensure_model_migration
from beer_garden.db.mongo.schema import (
    Configuration,
    File,
    FileChunk,
    Garden,
    Request,
    System,
    Topic,
    from_brewtils,
    to_brewtils,
)

logger = logging.getLogger(__name__)


def initial_setup():
    """Do everything necessary to ensure the database is in a 'good' state"""

    # Ensure collections exist
    for doc in (
        beer_garden.db.mongo.schema.Garden,
        beer_garden.db.mongo.schema.Job,
        beer_garden.db.mongo.schema.Request,
        beer_garden.db.mongo.schema.System,
        beer_garden.db.mongo.schema.UserToken,
        beer_garden.db.mongo.schema.User,
        beer_garden.db.mongo.schema.Role,
        beer_garden.db.mongo.schema.Replication,
        beer_garden.db.mongo.schema.Topic,
    ):
        if doc.collection not in get_db().list_collection_names():
            logger.info(f"Ensuring collection {doc.collection} exists")
            try:
                get_db().create_collection(doc.collection)
            except CollectionInvalid:
                pass  # Handles race conditions if created concurrently

    ensure_model_migration()

    for doc in (
        beer_garden.db.mongo.schema.Garden,
        beer_garden.db.mongo.schema.Job,
        beer_garden.db.mongo.schema.Request,
        beer_garden.db.mongo.schema.System,
        beer_garden.db.mongo.schema.UserToken,
        beer_garden.db.mongo.schema.User,
        beer_garden.db.mongo.schema.Role,
        beer_garden.db.mongo.schema.Replication,
        beer_garden.db.mongo.schema.Topic,
    ):
        check_indexes(doc)

    if not is_legacy_mongodb():
        update_ttl_indexes()

    # This sets the last configuration for future migrations to reference
    reset_last_configuration()

    ensure_local_garden()


def ensure_local_garden():
    """Creates an entry in the database for the local garden

    The local garden info is configured via the configuration file. Internally
    however, it is better to treat local and remote gardens the same in terms of how
    we access them, etc. For that reason, we read the garden info from the configuration
    and create or update the Garden database entry for it.
    """

    doc = get_db()[Garden.collection].find_one({"connection_type": "LOCAL"})
    existing = doc is not None
    if not existing:
        doc = {"connection_type": "LOCAL"}

    garden = to_brewtils(doc, Garden)

    garden.name = config.get("garden.name")

    if config.get("parent.sync_interval") > 0:
        garden.metadata["_unresponsive_timeout"] = (
            config.get("parent.sync_interval") * 3
        )
    elif garden.metadata:
        garden.metadata.pop("_unresponsive_timeout", None)

    garden.publishing_connections = []

    if config.get("parent.http.enabled"):
        config_map = {
            "parent.http.host": "host",
            "parent.http.port": "port",
            "parent.http.ssl.enabled": "ssl",
            "parent.http.url_prefix": "url_prefix",
            "parent.http.ssl.ca_cert": "ca_cert",
            "parent.http.ssl.ca_verify": "ca_verify",
            "parent.http.ssl.client_cert": "client_cert",
            "parent.http.client_timeout": "client_timeout",
            "parent.http.username": "username",
            "parent.http.password": "password",
            "parent.http.access_token": "access_token",
            "parent.http.refresh_token": "refresh_token",
        }

        http_connection = Connection(api="HTTP", status="PUBLISHING")

        for key in config_map:
            http_connection.config.setdefault(config_map[key], config.get(key))
        garden.publishing_connections.append(http_connection)

    if config.get("parent.stomp.enabled") and config.get(
        "parent.stomp.send_destination"
    ):
        config_map = {
            "parent.stomp.host": "host",
            "parent.stomp.port": "port",
            "parent.stomp.send_destination": "send_destination",
            "parent.stomp.subscribe_destination": "subscribe_destination",
            "parent.stomp.username": "username",
            "parent.stomp.password": "password",
            "parent.stomp.ssl": "ssl",
            "parent.stomp.headers": "headers",
        }

        stomp_connection = Connection(api="STOMP", status="PUBLISHING")

        for key in config_map:
            stomp_connection.config.setdefault(config_map[key], config.get(key))
        garden.publishing_connections.append(stomp_connection)

    garden.version = beer_garden.__version__

    if existing:
        result = get_db()[Garden.collection].update_one(
            filter={"connection_type": "LOCAL"},
            update={"$set": from_brewtils(garden, Garden)},
        )
        return result
    else:
        get_db()[Garden.collection].insert_one(from_brewtils(garden, Garden))


def is_legacy_mongodb():
    db_config = config.get("db")

    sync_conn = MongoClient(
        host=config.get("connection.host", db_config),
        port=config.get("connection.port", db_config),
        username=config.get("connection.username", db_config),
        password=config.get("connection.password", db_config),
        authSource=config.get("connection.authentication_source", db_config),
        tz_aware=True,
    )

    mongo_version = sync_conn.server_info().get("version", "0.0.0")
    sync_conn.close()
    # # Supports MongoGB 6.0+
    return Version(mongo_version) < Version("7.0.0")


def reset_last_configuration():

    get_db()[Configuration.collection].delete_many({})

    # We only want to save certain fields from the config

    configuration = {
        "action_ttl": config.get("db.prune.ttl.action", default=-1),
        "info_ttl": config.get("db.prune.ttl.info", default=15),
        "file_ttl": config.get("db.prune.ttl.file", default=15),
        "version": str(beer_garden.__version__),
    }
    get_db()[Configuration.collection].insert_one(configuration)


def prune_topics():
    """
    Prune topics by removing invalid subscribers and deleting topics with no valid
    subscribers.

    This function iterates over all topics and checks each subscriber's validity based
    on their type and existence in the 'system' and 'garden' collections in the database.
    Subscribers of type 'GENERATED' or 'ANNOTATED' are validated against the 'garden'
    and 'system' collections. If a topic has no valid subscribers, it is deleted.
    Otherwise, the topic's subscribers are updated to include only valid subscribers.

    Returns:
        None
    """

    command_hash = []

    for doc in get_db()[System.collection].find(
        {"garden_name": config.get("garden.name")},
        {
            "garden_name": 1,
            "name": 1,
            "namespace": 1,
            "version": 1,
            "instances.name": 1,
            "commands.name": 1,
        },
    ):
        system = to_brewtils(doc, System)

        for instance in system.instances:
            for command in system.commands:
                command_hash.append(
                    (
                        f"{system.garden_name}.{system.namespace}.{system.name}."
                        f"{system.version}.{instance.name}.{command.name}"
                    )
                )

    deleted_topic_count = 0
    deleted_subscriber_count = 0
    for doc in get_db()[Topic.collection].find():
        topic = to_brewtils(doc, Topic)
        valid_subscribers = []
        for subscriber in topic.subscribers:
            if subscriber.subscriber_type in ["GENERATED", "ANNOTATED"]:
                if (
                    f"{subscriber.garden}.{subscriber.namespace}.{subscriber.system}."
                    f"{subscriber.version}.{subscriber.instance}.{subscriber.command}"
                ) in command_hash:
                    valid_subscribers.append(subscriber)

            else:
                valid_subscribers.append(subscriber)

        if len(topic.subscribers) > 0 and len(valid_subscribers) == 0:
            get_db()[Topic.collection].delete_one(filter={"_id": ObjectId(topic.id)})
            deleted_topic_count = deleted_topic_count + 1
        elif len(valid_subscribers) != len(topic.subscribers):
            topic.subscribers = valid_subscribers
            get_db()[Topic.collection].update_one(
                filter={"_id": ObjectId(topic.id)}, update=from_brewtils(topic, Topic)
            )
            deleted_subscriber_count = deleted_subscriber_count + 1

    return deleted_topic_count, deleted_subscriber_count


def unassign_files():
    # Pruning Orphaned Files that think they are associated with a Request or Job
    # but the Request or Job no longer exists in the database

    job_pipeline = [
        {
            "$match": {
                "owner_type": "JOB",
                "job": {"$ne": None},
            }
        },
        {
            "$lookup": {
                "from": "job",
                "localField": "job",
                "foreignField": "_id",
                "as": "lookup_result",
            }
        },
        {"$match": {"lookup_result": {"$size": 0}}},
        {"$project": {"_id": 1}},
    ]

    file_ids = []
    file_ids_str = []

    for doc in get_db()[File.collection].aggregate(job_pipeline):
        file_ids.append(doc["_id"])
        file_ids_str.append(str(doc["_id"]))

    if len(file_ids) > 0:
        batch_size = config.get("db.prune.batch_size")

        if batch_size > 0:
            for i in range(0, len(file_ids), batch_size):
                get_db()[File.collection].update_many(
                    {"_id": {"$in": file_ids[i : i + batch_size]}},
                    {
                        "$unset": {
                            "job": "",
                            "request": "",
                            "owner_id": "",
                            "owner_type": "",
                        }
                    },
                )

                # Legacy code needs the owner field set to properly prune
                if not is_legacy_mongodb():
                    get_db()[FileChunk.collection].update_many(
                        {"file_id": {"$in": file_ids_str[i : i + batch_size]}},
                        {"$unset": {"owner": ""}},
                    )
        else:
            get_db()[File.collection].update_many(
                {"_id": {"$in": file_ids}},
                {
                    "$unset": {
                        "job": "",
                        "request": "",
                        "owner_id": "",
                        "owner_type": "",
                    }
                },
            )

            # Legacy code needs the owner field set to properly prune
            if not is_legacy_mongodb():
                get_db()[FileChunk.collection].update_many(
                    {"file_id": {"$in": file_ids_str}}, {"$unset": {"owner": ""}}
                )
        logger.error(f"{len(file_ids)} Files unassigned owners")
    else:
        logger.debug("No missed owners for Files")


def cancel_local_outstanding():
    """
    Helper function for run to mark requests still outstanding after a certain
    amount of time as canceled.

    Update the newest requests first to give the oldest a chance to finish before
    being canceled.
    """

    prune_config = config.get("db.prune")
    cancel_threshold = prune_config.get("in_progress_request_expiration")
    if cancel_threshold > 0:
        timeout = datetime.now(timezone.utc) - timedelta(minutes=cancel_threshold)

        outstanding_request_docs = (
            get_db()[Request.collection]
            .find(
                {
                    "status": {"$in": ["IN_PROGRESS", "CREATED"]},
                    "updated_at": {"$lte": timeout},
                    "target_garden": config.get("garden.name"),
                }
            )
            .sort("updated_at", -1)
        )

        cancel_outstanding_requests(
            outstanding_request_docs,
        )


# Can be used to cancel outstanding requests for any query
def cancel_outstanding_requests(
    outstanding_request_docs,
):
    from beer_garden.events import publish

    counter = 0
    try:
        for request_doc in outstanding_request_docs:
            try:
                request = to_brewtils(request_doc, Request)

                request.status = "CANCELED"
                request.status_updated_at = datetime.now(timezone.utc)
                get_db()[Request.collection].update_one(
                    filter={"_id": ObjectId(request.id)},
                    update={
                        "$set": {
                            "status": request.status,
                            "status_updated_at": request.status_updated_at,
                        }
                    },
                )

                publish(
                    Event(
                        name=Events.REQUEST_CANCELED.name,
                        payload_type="Request",
                        payload=to_brewtils(
                            {
                                "id": request.id,
                                "status": request.status,
                                "status_updated_at": request.status_updated_at,
                                "metadata": request.metadata,
                                "target_garden": request.target_garden,
                            },
                            Request,
                        ),
                        metadata={"UI_RELOAD": True},
                    )
                )
                counter = counter + 1
            except ModelValidationError:
                # If the Request was already cancelled or completed, then skip cancelling it
                logger.error(
                    f"ModelValidationError: Failed to update outstanding Request {request.id}"
                )

    finally:

        if counter > 0:
            logger.error(f"{counter} outstanding Requests cancelled")

        else:
            logger.debug("No outstanding Requests cancelled")
