import datetime
import logging
from typing import Type, Union
from uuid import UUID

import brewtils.models
import brewtils.schemas
from brewtils.models import BaseModel
from brewtils.schema_parser import SchemaParser
from bson import ObjectId
from marshmallow import ValidationError

__all__ = [
    "Request",
    "Topic",
    "System",
    "Event",
    "Replication",
    "Job",
    "Garden",
    "File",
    "FileChunk",
    "Role",
    "User",
    "UserToken",
    "Configuration",
]

logger = logging.getLogger(__name__)
ModelType = Union[
    Type[brewtils.models.Request],
    Type[brewtils.models.Topic],
    Type[brewtils.models.System],
    Type[brewtils.models.Event],
    Type[brewtils.models.Replication],
    Type[brewtils.models.Job],
    Type[brewtils.models.Garden],
    Type[brewtils.models.File],
    Type[brewtils.models.FileChunk],
    Type[brewtils.models.Role],
    Type[brewtils.models.User],
    Type[brewtils.models.UserToken],
]

ModelItem = Union[
    brewtils.models.Request,
    brewtils.models.Topic,
    brewtils.models.System,
    brewtils.models.Event,
    brewtils.models.Replication,
    brewtils.models.Job,
    brewtils.models.Garden,
    brewtils.models.File,
    brewtils.models.FileChunk,
    brewtils.models.Role,
    brewtils.models.User,
    brewtils.models.UserToken,
    dict,
]


class MongoSchema:
    brewtils_model: BaseModel = None

    # Add schema if fields are excluded
    mongo_schema: brewtils.schemas.BaseSchema = None

    collection: str = None

    indexes = []


class Request(MongoSchema):
    collection = "request"
    brewtils_model = brewtils.models.Request
    mongo_schema = brewtils.schemas.RequestSchema(exclude=("parent", "children"))
    indexes = [
        # These are used for sorting all requests
        {"name": "command_display_name_index", "fields": ["command_display_name"]},
        {"name": "command_type_index", "fields": ["command_type"]},
        {"name": "system_index", "fields": ["system"]},
        {"name": "instance_name_index", "fields": ["instance_name"]},
        {"name": "namespace_index", "fields": ["namespace"]},
        {"name": "status_index", "fields": ["status"]},
        {"name": "created_at_index", "fields": ["created_at"]},
        {"name": "status_updated_at_index", "fields": ["status_updated_at"]},
        {"name": "comment_index", "fields": ["comment"]},
        {"name": "parent_id_index", "fields": ["parent_id"]},
        {"name": "parent_index", "fields": ["has_parent"]},
        {"name": "hidden_index", "fields": ["hidden"]},
        # These are for sorting parent requests
        {
            "name": "parent_command_display_name_index",
            "fields": ["has_parent", "command_display_name"],
        },
        {"name": "parent_system_index", "fields": ["has_parent", "system"]},
        {
            "name": "parent_instance_name_index",
            "fields": ["has_parent", "instance_name"],
        },
        {"name": "parent_status_index", "fields": ["has_parent", "status"]},
        {"name": "parent_created_at_index", "fields": ["has_parent", "created_at"]},
        {"name": "parent_comment_index", "fields": ["has_parent", "comment"]},
        # These are used for filtering all requests while sorting on created time
        {
            "name": "created_at_command_display_name_index",
            "fields": ["-created_at", "command_display_name"],
        },
        {"name": "created_at_system_index", "fields": ["-created_at", "system"]},
        {
            "name": "created_at_instance_name_index",
            "fields": ["-created_at", "instance_name"],
        },
        {"name": "created_at_status_index", "fields": ["-created_at", "status"]},
        # These are used for filtering parent while sorting on created time
        {
            "name": "parent_created_at_command_display_name_index",
            "fields": ["has_parent", "-created_at", "command_display_name"],
        },
        {
            "name": "parent_created_at_system_index",
            "fields": ["has_parent", "-created_at", "system"],
        },
        {
            "name": "parent_created_at_instance_name_index",
            "fields": ["has_parent", "-created_at", "instance_name"],
        },
        {
            "name": "parent_created_at_status_index",
            "fields": ["has_parent", "-created_at", "status"],
        },
        # These are used for filtering hidden while sorting on created time
        # I THINK this makes the set of indexes above superfluous, but I'm keeping
        # both as a safety measure
        {
            "name": "hidden_parent_created_at_command_display_name_index",
            "fields": [
                "hidden",
                "has_parent",
                "-created_at",
                "command_display_name",
            ],
        },
        {
            "name": "hidden_parent_created_at_system_index",
            "fields": ["hidden", "has_parent", "-created_at", "system"],
        },
        {
            "name": "hidden_parent_created_at_instance_name_index",
            "fields": ["hidden", "has_parent", "-created_at", "instance_name"],
        },
        {
            "name": "hidden_parent_created_at_status_index",
            "fields": ["hidden", "has_parent", "-created_at", "status"],
        },
        # This is used for text searching
        {
            "name": "text_index",
            "fields": [
                "system",
                "command_display_name",
                "command_type",
                "comment",
                "status",
                "instance_name",
            ],
            "partialFilterExpression": {
                "system": {"$type": "string"},
                "command_display_name": {"$type": "string"},
                "command_type": {"$type": "string"},
                "comment": {"$type": "string"},
                "status": {"$type": "string"},
                "instance_name": {"$type": "string"},
            },
        },
    ]


class Topic(MongoSchema):
    collection = "topic"
    brewtils_model = brewtils.models.Topic
    indexes = [{"name": "unique_index", "fields": ["name"], "unique": True}]


class System(MongoSchema):
    collection = "system"
    brewtils_model = brewtils.models.System
    indexes = [
        {
            "name": "unique_index",
            "fields": ["namespace", "name", "version"],
            "unique": True,
        }
    ]


class Event(MongoSchema):
    collection = "event"
    brewtils_model = brewtils.models.Event


class Replication(MongoSchema):
    collection = "replication"
    brewtils_model = brewtils.models.Replication
    indexes = [
        {
            "name": "expires_at_index",
            "fields": ["expires_at"],
            "expireAfterSeconds": 1,
        },
    ]


class Job(MongoSchema):
    collection = "job"
    brewtils_model = brewtils.models.Job
    indexes = [
        {
            "name": "next_run_time_index",
            "fields": ["next_run_time"],
            "sparse": True,
        },
        {
            "name": "job_system_fields",
            "fields": [
                "request_template.namespace",
                "request_template.system",
                "request_template.system_version",
            ],
        },
    ]


class Garden(MongoSchema):
    collection = "garden"
    brewtils_model = brewtils.models.Garden
    mongo_schema = brewtils.schemas.GardenSchema(exclude=["children"])

    indexes = [
        {"name": "unique_index", "fields": ["name"], "unique": True},
        {
            "name": "local_unique_index",
            "fields": ["connection_type"],
            "unique": True,
            "partialFilterExpression": {"connection_type": "LOCAL"},
        },
    ]


class File(MongoSchema):
    collection = "file"
    brewtils_model = brewtils.models.File
    mongo_schema = brewtils.schemas.FileSchema(exclude=["owner", "request", "job"])


class FileChunk(MongoSchema):
    collection = "file_chunk"
    brewtils_model = brewtils.models.FileChunk
    mongo_schema = brewtils.schemas.FileChunkSchema(exclude=["owner"])


class Role(MongoSchema):
    collection = "role"
    brewtils_model = brewtils.models.Role
    indexes = [{"name": "unique_index", "fields": ["name"], "unique": True}]


class User(MongoSchema):
    collection = "user"
    brewtils_model = brewtils.models.User
    mongo_schema = brewtils.schemas.UserSchema(exclude=["local_roles"])

    indexes = [{"name": "unique_index", "fields": ["username"], "unique": True}]


class UserToken(MongoSchema):
    collection = "user_token"
    brewtils_model = brewtils.models.UserToken

    indexes = [
        {"name": "username_index", "fields": ["username"]},
        {"name": "uuid_index", "fields": ["uuid"]},
        {
            "name": "expires_at_index",
            "fields": ["expires_at"],
            "expireAfterSeconds": 0,
        },
    ]


class Configuration(MongoSchema):
    collection = "configuration"


def get_collection_schema(model: BaseModel | str) -> MongoSchema:

    for schema in [
        Request,
        Topic,
        System,
        Event,
        Replication,
        Job,
        Garden,
        File,
        FileChunk,
        Role,
        User,
        UserToken,
        Configuration,
    ]:
        # Fix compare class vs initialized class
        try:
            if isinstance(model, str):
                if model == schema.collection:
                    return schema
            elif schema.brewtils_model:
                if (
                    hasattr(model, "__class__")
                    and model.__class__.__name__ == schema.brewtils_model.__name__
                ):
                    return schema
                if (
                    hasattr(model, "__name__")
                    and model.__name__ == schema.brewtils_model.__name__
                ):
                    return schema
        except Exception as ex:
            raise ex

    return None


def clean_id(doc, to_mongo=False):

    try:
        if doc is None:
            return None

        if isinstance(doc, dict):
            if to_mongo:
                if "id" in doc:
                    if doc["id"] is not None:
                        doc["_id"] = ObjectId(doc["id"])
                    del doc["id"]
                if "uuid" in doc and isinstance(doc["uuid"], UUID):
                    doc["uuid"] = str(doc["uuid"])
            else:
                if "_id" in doc:
                    if doc["_id"] is not None and (
                        isinstance(doc["_id"], ObjectId) or isinstance(doc["_id"], str)
                    ):
                        doc["id"] = str(doc["_id"])
                    del doc["_id"]

        return doc
    except Exception as ex:
        logger.error(ex)
        raise ex


def clean_dates(doc):
    if doc is None:
        return None

    if isinstance(doc, dict):
        for key, value in doc.items():
            doc[key] = clean_dates(value)
    elif isinstance(doc, list):
        return [clean_dates(value) for value in doc]
    elif isinstance(doc, datetime.datetime):
        return doc.replace(tzinfo=datetime.timezone.utc)

    return doc


def to_brewtils(doc: dict | list, mongoSchema: MongoSchema):

    if doc is None:
        return None

    if isinstance(doc, list):
        return [to_brewtils(value, mongoSchema) for value in doc]

    if not isinstance(doc, dict):
        return doc

    if mongoSchema.brewtils_model:

        clean_ids = clean_id(doc)
        clean_model = clean_dates(clean_ids)

        if mongoSchema.mongo_schema:
            # This removes any excluded fields that got set to None
            clean_model = mongoSchema.mongo_schema.load(clean_model)

        try:
            model = SchemaParser().parse(
                clean_model, mongoSchema.brewtils_model, from_string=False
            )
            return model
        except Exception as ex:

            from bson.json_util import dumps

            logger.error(f"Failed to load\n{dumps(clean_model, indent=4)}")

            logger.error(ex)
            raise ex

    return doc


def from_brewtils(model: ModelItem | list, mongoSchema: MongoSchema = None):

    if model is None:
        return None

    if isinstance(model, dict):
        for key, value in model.items():
            if (
                isinstance(value, dict)
                or isinstance(value, list)
                or isinstance(value, BaseModel)
            ):
                model[key] = from_brewtils(value)
        return model

    if isinstance(model, list):
        return [from_brewtils(value, mongoSchema) for value in model]

    if not isinstance(model, BaseModel):
        return clean_id(model, to_mongo=True)

    if mongoSchema is None:
        mongoSchema = get_collection_schema(model)

    return_dict = model

    # Convert over to raw dictionary and convert back to ensure datetime fields
    # are mapped properly for mongo
    if mongoSchema is not None and mongoSchema.mongo_schema is not None:
        raw_model = mongoSchema.mongo_schema.dump(model)
        return_dict = mongoSchema.mongo_schema.load(raw_model)
    else:
        try:
            raw_model = SchemaParser.serialize(model, to_string=False)
            return_dict = getattr(brewtils.schemas, model.__class__.schema)().load(
                raw_model
            )
        except (TypeError, ValidationError):
            pass

    if mongoSchema:
        return clean_id(return_dict, to_mongo=True)
    return return_dict
