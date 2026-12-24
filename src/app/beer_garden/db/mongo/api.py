import json
import logging
from typing import List, Optional
from uuid import UUID

import pymongo
from box import Box
from brewtils.models import BaseModel
from brewtils.schema_parser import SchemaParser
from bson.errors import InvalidId
from bson.objectid import ObjectId
from gridfs.asynchronous import AsyncGridFSBucket
from gridfs.synchronous import GridFSBucket
from pymongo import AsyncMongoClient, InsertOne, MongoClient, UpdateOne
from pymongo.errors import ConnectionFailure, DuplicateKeyError

import beer_garden.config as config
from beer_garden.db.mongo.schema import (
    ModelItem,
    ModelType,
    from_brewtils,
    get_collection_schema,
    to_brewtils,
)
from beer_garden.errors import NotFoundException, NotUniqueException

logger = logging.getLogger(__name__)
async_db: Optional[AsyncMongoClient] = None
sync_db: Optional[MongoClient] = None


def get_db():
    if sync_db is None:
        create_connection(db_config=config.get("db"))
    return sync_db


def get_db_async():
    if async_db is None:
        create_connection_async(db_config=config.get("db"))
    return async_db


def create_connection_async(db_config: Box = None) -> None:
    """Register a database connection

    Args:
        db_config: Yapconf-generated configuration object

    Returns:
        None
    """
    global async_db

    async_conn = AsyncMongoClient(
        host=config.get("connection.host", db_config),
        port=config.get("connection.port", db_config),
        username=config.get("connection.username", db_config),
        password=config.get("connection.password", db_config),
        authSource=config.get("connection.authentication_source", db_config),
        tz_aware=True,
    )
    async_db = async_conn[config.get("name", db_config)]


def create_connection(db_config: Box = None) -> None:
    """Register a database connection

    Args:
        db_config: Yapconf-generated configuration object

    Returns:
        None
    """
    global sync_db

    sync_conn = MongoClient(
        host=config.get("connection.host", db_config),
        port=config.get("connection.port", db_config),
        username=config.get("connection.username", db_config),
        password=config.get("connection.password", db_config),
        authSource=config.get("connection.authentication_source", db_config),
        tz_aware=True,
    )
    sync_db = sync_conn[config.get("name", db_config)]


async def check_connection_async(db_config):
    """Check connectivity to the mongo database

    Returns:
        bool: True if successful, False otherwise (unable to connect)

    Raises:
        Any pymongo error *except* ConnectionFailure
    """

    try:
        async_conn = AsyncMongoClient(
            host=config.get("connection.host", db_config),
            port=config.get("connection.port", db_config),
            username=config.get("connection.username", db_config),
            password=config.get("connection.password", db_config),
            authSource=config.get("connection.authentication_source", db_config),
            tz_aware=True,
        )
        # The ping command is lightweight and forces a server connection check
        await async_conn.admin.command("ping")
        async_conn.close()
        return True
    except ConnectionFailure as ex:
        logger.debug(ex)
        return False


def check_connection(db_config):
    """Check connectivity to the mongo database

    Returns:
        bool: True if successful, False otherwise (unable to connect)

    Raises:
        Any pymongo error *except* ConnectionFailure
    """

    try:
        sync_conn = MongoClient(
            host=config.get("connection.host", db_config),
            port=config.get("connection.port", db_config),
            username=config.get("connection.username", db_config),
            password=config.get("connection.password", db_config),
            authSource=config.get("connection.authentication_source", db_config),
            tz_aware=True,
        )
        # The ping command is lightweight and forces a server connection check
        sync_conn.admin.command("ping")
        sync_conn.close()
        return True
    except ConnectionFailure as ex:
        logger.debug(ex)
        return False


def combine_raw_query(raw_query: dict, new_query: dict):

    # If raw_query is none/empty, return new query
    if raw_query is None or len(raw_query) == 0:
        return new_query

    # If new query is none/empty, return raw_query
    if new_query is None or len(new_query) == 0:
        return raw_query

    # Append to AND query, else roll both up to an AND query
    if "$and" in raw_query:
        raw_query["$and"].append(new_query)
        return raw_query
    else:
        return {"$and": [raw_query, new_query]}


def is_id_key(key: str):
    return key == "id" or key.endswith(".id")


def update_key_value(key: str, value, suffix: str = None):

    if suffix:
        key = key.removesuffix(suffix)

    if key == "id":
        key = "_id"

    if isinstance(value, BaseModel):
        value = SchemaParser.serialize(value, to_string=False)

    value = update_value(key, value)

    return key, value


def update_value(key: str, value):

    if key == "_id" or key.endswith("._id"):
        if isinstance(value, list):
            updated_values = []
            for key_value in value:
                updated_values.append(update_value(key, key_value))
            return updated_values
        if isinstance(value, str):
            try:
                return ObjectId(value)
            except InvalidId:
                return value
        if isinstance(value, ObjectId):
            return value
        if isinstance(value, dict):
            if hasattr(value, "_id"):
                return update_value(key, value._id)

    if isinstance(value, UUID):
        return str(value)

    return value


def kwargs_raw_query(**kwargs):

    if not kwargs:
        return None

    query = kwargs.pop("raw_query", None)

    for key in kwargs:

        raw_field, raw_value = update_key_value(key, kwargs[key])

        query = combine_raw_query(
            query,
            {raw_field: raw_value},
        )

    return query


def _query_variables(model_class: ModelType, **kwargs):

    schema = get_collection_schema(model_class)

    # Not Needed at this level
    kwargs.pop("serialize_kwargs", None)

    raw_query = from_brewtils(kwargs.pop("raw_query", None))

    filter_params = kwargs.pop("filter_params", None)

    include_fields = kwargs.pop("include_fields", None)
    exclude_fields = kwargs.pop("exclude_fields", None)

    find_fields = kwargs.pop("projection", None)
    order_by = kwargs.pop("order_by", None)
    start = int(kwargs.pop("start")) if kwargs.get("start") else None
    length = int(kwargs.pop("length")) if kwargs.get("length") else None

    text_search = kwargs.pop("text_search", None)

    hint = kwargs.pop("hint", None)

    filter = combine_raw_query(raw_query, kwargs_raw_query(**kwargs))
    if filter_params:
        filter = combine_raw_query(filter, kwargs_raw_query(**filter_params))

    if text_search:
        filter = combine_raw_query(filter, {"$text": {"$search": text_search}})

    find_kwargs = {}

    if include_fields:
        if find_fields is None:
            find_fields = {}

        for include_field in include_fields:
            find_fields[include_field] = 1
    if exclude_fields:
        if find_fields is None:
            find_fields = {}

        for exclude_field in exclude_fields:
            find_fields[exclude_field] = 0

    if order_by:
        if order_by.startswith("-"):
            find_kwargs["sort"] = [(order_by[1:], pymongo.DESCENDING)]
        else:
            find_kwargs["sort"] = [(order_by, pymongo.ASCENDING)]

    if start is not None:
        find_kwargs["skip"] = start

    if length is not None:
        find_kwargs["limit"] = length

    if (
        hint
        and len(schema.indexes) > 0
        and any(index["name"] == hint for index in schema.indexes)
    ):
        find_kwargs["hint"] = hint

    if filter is None:
        filter = {}
    return (schema, filter, find_fields, find_kwargs, length)


async def count_async(
    model_class: ModelType,
    **kwargs,
) -> int:
    """Count the number of items matching a query

    Args:
        model_class: The Brewtils model class to query for
        raw_query:
        **kwargs: Arguments to control the query. Equivalent to 'filter_params' from the
            'query' function.

    Returns:
        The number of items

    """

    schema, filter, *_ = _query_variables(model_class, **kwargs)

    total = await get_db_async()[schema.collection].count_documents(filter)

    if total is None:
        return 0

    return total


def count(
    model_class: ModelType,
    **kwargs,
) -> int:
    """Count the number of items matching a query

    Args:
        model_class: The Brewtils model class to query for
        **kwargs: Arguments to control the query. Equivalent to 'filter_params' from the
            'query' function.

    Returns:
        The number of items

    """
    schema, filter, *_ = _query_variables(model_class, **kwargs)

    try:
        total = get_db()[schema.collection].count_documents(filter)
    except Exception as ex:
        raise ex

    if total is None:
        return 0
    return total


async def update_one_async(
    collection: str | ModelType = None,
    raw_query: dict = None,
    update: dict = None,
    reload_model=True,
) -> None | ModelType:
    """Update a single document

    Args:
        collection: Name of collection to modify
        filter: Filter parameters
        update: Update parameter

    Returns:
        None

    """

    if not isinstance(collection, str):
        schema = get_collection_schema(collection)
        collection = schema.collection
    await get_db_async()[collection].update_one(filter=raw_query, update=update)

    if reload_model:
        updated_model = await query_unique_async(collection, raw_query=raw_query)
        return updated_model


def update_one(
    collection: str | ModelType = None,
    raw_query: dict = None,
    update: dict = None,
    reload_model=True,
) -> None | ModelType:
    """Update a single document

    Args:
        collection: Name of collection to modify
        filter: Filter parameters
        update: Update parameter

    Returns:
        None

    """

    if not isinstance(collection, str):
        schema = get_collection_schema(collection)
        collection = schema.collection

    results = get_db()[collection].update_one(filter=raw_query, update=update)

    if results.matched_count == 0:
        raise Exception("Failed to match models in database")

    if reload_model:
        return query_unique(collection, raw_query=raw_query)


async def update_async(updated_model: ModelType) -> Optional[ModelItem]:
    """Update a single document

    Returns:
        None

    """

    schema = get_collection_schema(updated_model)

    update_dict = from_brewtils(updated_model, schema)

    await update_one_async(
        collection=schema.collection,
        raw_query={"_id": update_dict["_id"]},
        update={"$set": update_dict},
        reload_model=False,
    )

    return updated_model


def update(updated_model: ModelType) -> Optional[ModelItem]:
    """Update a single document

    Returns:
        None

    """

    schema = get_collection_schema(updated_model)

    update_dict = from_brewtils(updated_model, schema)

    ref_id = update_dict.pop("_id")
    update_one(
        collection=schema.collection,
        raw_query={"_id": ref_id},
        update={"$set": update_dict},
        reload_model=False,
    )

    return updated_model


async def query_async(model: ModelType, **kwargs):

    schema, filter, find_fields, find_kwargs, length = _query_variables(model, **kwargs)
    cursor = get_db_async()[schema.collection].find(filter, find_fields, **find_kwargs)

    docs = await cursor.to_list(length=length)

    return to_brewtils(docs, schema)


def query(model: ModelType, **kwargs):
    schema, filter, find_fields, find_kwargs, length = _query_variables(model, **kwargs)

    cursor = get_db()[schema.collection].find(filter, find_fields, **find_kwargs)

    docs = cursor.to_list(length=length)

    return to_brewtils(docs, schema)


async def query_unique_async(model: ModelType, raise_missing=False, **kwargs):
    """Query a collection for a unique item

    This will search a collection for a single specific item.

    If no item matching the kwarg parameters is found:
    - Will return None if raise_missing=False
    - Will raise a NotFoundException exception if raise_missing=True

    If more than one item matching is found a MultipleObjectsReturned will be raised.

    Args:
        model_class: The Brewtils model class to query for
        raise_missing: If True, raise an exception if an item matching the query is not
            found. If False, will return None in that case.
        **kwargs: Arguments to control the query. Equivalent to 'filter_params' from the
            'query' function.

    Returns:
        A single Brewtils model

    Raises:
        NotFoundException: No matching item exists (only if raise_missing=True)

    """
    schema, filter, find_fields, *_ = _query_variables(model, **kwargs)
    doc = await get_db_async()[schema.collection].find_one(
        filter=filter,
        projection=find_fields,
    )

    if doc is None and raise_missing:
        raise NotFoundException

    return to_brewtils(doc, schema)


def query_unique(model: ModelType, raise_missing=False, **kwargs):
    """Query a collection for a unique item

    This will search a collection for a single specific item.

    If no item matching the kwarg parameters is found:
    - Will return None if raise_missing=False
    - Will raise a NotFoundException exception if raise_missing=True

    If more than one item matching is found a MultipleObjectsReturned will be raised.

    Args:
        model_class: The Brewtils model class to query for
        raise_missing: If True, raise an exception if an item matching the query is not
            found. If False, will return None in that case.
        **kwargs: Arguments to control the query. Equivalent to 'filter_params' from the
            'query' function.

    Returns:
        A single Brewtils model

    Raises:
        NotFoundException: No matching item exists (only if raise_missing=True)
    """
    schema, filter, find_fields, *_ = _query_variables(model, **kwargs)
    if schema.collection is None:
        raise Exception("missing Collection")
    doc = get_db()[schema.collection].find_one(
        filter=filter,
        projection=find_fields,
    )

    if doc is None and raise_missing:
        raise NotFoundException

    return to_brewtils(doc, schema)


async def create_async(obj: ModelItem) -> ModelItem:
    """Save a new item to the database

    Args:
        obj: The Brewtils model to save

    Returns:
        The saved Brewtils model

    """

    schema = get_collection_schema(obj)

    try:
        result = await get_db_async()[schema.collection].insert_one(
            from_brewtils(obj, schema)
        )

        obj.id = str(result.inserted_id)

        return obj
    except DuplicateKeyError as ex:
        raise NotUniqueException from ex


def create(obj: ModelItem) -> ModelItem:
    """Save a new item to the database

    Args:
        obj: The Brewtils model to save

    Returns:
        The saved Brewtils model

    """

    schema = get_collection_schema(obj)

    try:
        result = get_db()[schema.collection].insert_one(from_brewtils(obj, schema))

        obj.id = str(result.inserted_id)

        return obj

    except DuplicateKeyError as ex:
        raise NotUniqueException from ex


def _modify_updates(**kwargs):
    return {
        "$set": from_brewtils(kwargs.get("$set", {})),
        "$push": from_brewtils(kwargs.get("$push", {})),
        "$inc": from_brewtils(kwargs.get("$inc", {})),
        "$pull": from_brewtils(kwargs.get("$pull", {})),
    }


async def modify_async(
    obj: ModelItem, query=None, reload_model=True, **kwargs
) -> ModelItem:
    """Modify an item in the database

    Args:
        obj: The Brewtils model to modify
        query: query argument, passed to Model.modify
        kwargs: Modification parameters

    Returns:
        The modified Brewtils model

    """

    schema = get_collection_schema(obj)

    # If any values are brewtils models those need to be converted
    updates = _modify_updates(**kwargs)

    if query is None:
        source_dict = from_brewtils(obj, schema)
        updated_model = await update_one_async(
            collection=schema.collection,
            raw_query={"_id": source_dict["_id"]},
            update=updates,
            reload_model=reload_model,
        )
    else:
        filter = kwargs_raw_query(**query)
        updated_model = await update_one_async(
            collection=schema.collection,
            raw_query=filter,
            update=updates,
            reload_model=reload_model,
        )

    return updated_model


def modify(obj: ModelItem, query=None, reload_model=True, **kwargs) -> ModelItem:
    """Modify an item in the database

    Args:
        obj: The Brewtils model to modify
        query: query argument, passed to Model.modify
        kwargs: Modification parameters

    Returns:
        The modified Brewtils model

    """

    schema = get_collection_schema(obj)

    # If any values are brewtils models those need to be converted
    updates = _modify_updates(**kwargs)

    if query is None:
        source_dict = from_brewtils(obj, schema)
        updated_model = update_one(
            collection=schema.collection,
            raw_query={"_id": source_dict["_id"]},
            update=updates,
            reload_model=reload_model,
        )
    else:
        filter = kwargs_raw_query(**query)
        updated_model = update_one(
            collection=schema.collection,
            raw_query=filter,
            update=updates,
            reload_model=reload_model,
        )

    return updated_model


async def delete_async(obj: ModelItem) -> None:
    """Delete an item from the database

    Args:
        obj: The Brewtils model to delete

    Returns:
        None

    """
    schema = get_collection_schema(obj)

    await get_db_async()[schema.collection].delete_one({"_id": ObjectId(obj.id)})


def delete(obj: ModelItem) -> None:
    """Delete an item from the database

    Args:
        obj: The Brewtils model to delete

    Returns:
        None

    """
    schema = get_collection_schema(obj)

    get_db()[schema.collection].delete_one({"_id": ObjectId(obj.id)})


async def delete_async_many(obj: ModelItem, **kwargs):
    schema, filter, *_ = _query_variables(obj, **kwargs)
    await get_db_async()[schema.collection].delete_many(filter)


def delete_many(obj: ModelItem, **kwargs):
    schema, filter, *_ = _query_variables(obj, **kwargs)
    get_db()[schema.collection].delete_many(filter)


async def reload_async(obj: ModelItem) -> ModelItem:
    """Reload an item from the database

    Args:
        obj: The Brewtils model to reload

    Returns:
        The updated Brewtils model

    """

    return await query_unique_async(obj, raw_query={"_id": ObjectId(obj.id)})


def reload(obj: ModelItem) -> ModelItem:
    """Reload an item from the database

    Args:
        obj: The Brewtils model to reload

    Returns:
        The updated Brewtils model

    """

    return query_unique(obj, raw_query={"_id": ObjectId(obj.id)})


async def distinct_async(brewtils_clazz: ModelItem, field: str) -> List:

    schema = get_collection_schema(brewtils_clazz)

    distinct = await get_db_async()[schema.collection].distinct(field)
    return distinct


def distinct(brewtils_clazz: ModelItem, field: str) -> List:

    schema = get_collection_schema(brewtils_clazz)

    distinct = get_db()[schema.collection].distinct(field)
    return distinct


def _bulk_operations(objs: List[ModelItem]):
    bulk_operations = {}

    for obj in objs:
        schema = get_collection_schema(obj)

        mongo_obj = from_brewtils(obj, schema)

        if schema.collection not in bulk_operations:
            bulk_operations[schema.collection] = []

        if "_id" in mongo_obj and mongo_obj["_id"] is not None:
            bulk_operations[schema.collection].append(
                UpdateOne({"_id": mongo_obj["_id"]}, {"$set": mongo_obj})
            )
        else:
            bulk_operations[schema.collection].append(InsertOne(mongo_obj))

    return bulk_operations


async def bulk_update_async(objs: List[ModelItem]) -> None:
    """List of objects to bulk update. These do not invoke custom functions
        like save or update in pymongo models

    Args:
        objs (list[ModelItem]): List of objects to bulk update
    """
    bulk_operations = _bulk_operations(objs)

    if bulk_operations:
        for bulk_op in bulk_operations:
            await get_db_async()[bulk_op].bulk_write(
                bulk_operations[bulk_op], ordered=False
            )


def bulk_update(objs: List[ModelItem]) -> None:
    """List of objects to bulk update. These do not invoke custom functions
        like save or update in pymongo models

    Args:
        objs (list[ModelItem]): List of objects to bulk update
    """
    bulk_operations = _bulk_operations(objs)

    if bulk_operations:
        for bulk_op in bulk_operations:
            get_db()[bulk_op].bulk_write(bulk_operations[bulk_op], ordered=False)


async def gridfs_read_async(filter: dict, load_json=True):
    fs = AsyncGridFSBucket(get_db_async())
    file_doc = await anext(fs.fin(filter, limit=1), None)

    if file_doc:
        content = await file_doc.read()
        if load_json:
            return json.loads(content.decode("utf-8"))
        return content

    return None


def gridfs_read(filter: dict, load_json=True):
    fs = GridFSBucket(get_db())
    file_doc = next(fs.find(filter, limit=1), None)

    if file_doc:
        content = file_doc.read()
        if load_json:
            return json.loads(content.decode("utf-8"))
        return content

    return None


async def gridfs_exists_async(filter: dict) -> bool:
    fs = AsyncGridFSBucket(get_db_async())
    cursor = fs.find(filter, limit=1)

    async for _ in cursor:
        return True
    return False


def gridfs_exists(filter: dict) -> bool:
    fs = GridFSBucket(get_db())
    cursor = fs.find(filter, limit=1)

    for _ in cursor:
        return True
    return False


async def gridfs_create_async(model: dict, **kwargs) -> str:

    file_id = await gridfs_put_async(
        json.dumps(model).encode("utf-8"), encoding="utf-8", **kwargs
    )

    return file_id


def gridfs_create(model: dict, **kwargs) -> str:

    file_id = gridfs_put(json.dumps(model).encode("utf-8"), **kwargs)

    return file_id


async def gridfs_put_async(content, **kwargs) -> str:
    fs = AsyncGridFSBucket(get_db_async())

    file_id = await fs.upload_from_stream("", content)

    if kwargs:
        await gridfs_update_metadata_async({"_id": file_id}, kwargs)

    return file_id


def gridfs_put(content, **kwargs) -> str:
    fs = GridFSBucket(get_db())

    file_id = fs.upload_from_stream("", content)

    if kwargs:
        gridfs_update_metadata({"_id": file_id}, kwargs)

    return file_id


async def gridfs_update_metadata_async(filter: dict, metadata_updates: dict):

    await get_db_async()["fs.files"].update_one(
        filter,
        {"$set": metadata_updates},
    )
    await get_db_async()["fs.chunks"].update_many(
        filter,
        {"$set": metadata_updates},
    )


def gridfs_update_metadata(filter: dict, metadata_updates: dict):

    get_db()["fs.files"].update_one(
        filter,
        {"$set": metadata_updates},
    )
    get_db()["fs.chunks"].update_many(
        filter,
        {"$set": metadata_updates},
    )


async def gridfs_delete_async(filter: dict):
    await get_db_async()["fs.files"].delete_many(filter)
    await get_db_async()["fs.chunks"].delete_many(filter)


def gridfs_delete(filter: dict):
    get_db()["fs.files"].delete_many(filter)
    get_db()["fs.chunks"].delete_many(filter)
