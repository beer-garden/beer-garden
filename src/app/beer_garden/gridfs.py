import io

from brewtils.models import Request, Resolvable
from bson import ObjectId

import beer_garden.db.api as db


def create_gridfs(contents, **kwargs):
    db.gridfs_create(model=contents, **kwargs)


async def create_gridfs_async(contents, **kwargs):
    await db.gridfs_create_async(model=contents, **kwargs)


def create_raw_file(contents: io.BytesIO):
    file_id = db.gridfs_put(contents)

    return Resolvable(id=str(file_id), type="bytes", storage="gridfs")


async def create_raw_file_async(contents: io.BytesIO):
    file_id = await db.gridfs_put_async(contents)

    return Resolvable(id=str(file_id), type="bytes", storage="gridfs")


def read_raw_file(file_id: str):
    return read_gridfs({"_id": ObjectId(file_id)}, load_json=False)


async def read_raw_file_async(file_id: str):
    return await read_gridfs_async({"_id": ObjectId(file_id)}, load_json=False)


def read_gridfs(filter, **kwargs):
    return db.gridfs_read(filter, **kwargs)


async def read_gridfs_async(filter, **kwargs):
    return await db.gridfs_read_async(filter, **kwargs)


def delete_gridfs_raw_file(file_id: str):
    db.gridfs_delete({"_id": ObjectId(file_id)})


async def delete_gridfs_raw_file_async(file_id: str):
    await db.gridfs_delete_async({"_id": ObjectId(file_id)})


def delete_gridfs_request(request: Request):
    delete_gridfs({"request_id": request.id})


async def delete_gridfs_request_async(request: Request):
    await delete_gridfs_async({"request_id": request.id})


def delete_gridfs(filter):
    db.gridfs_delete(filter=filter)


async def delete_gridfs_async(filter):
    await db.gridfs_delete_async(filter=filter)


def update_associated_raw_file(file_id: str, request: Request):
    db.gridfs_update_metadata(
        {"_id": ObjectId(file_id)},
        {
            "status": request.status,
            "updated_at": request.updated_at,
            "root_command_type": request.root_command_type,
            "file_type": "parameter",
            "request_id": request.id,
        },
    )
    return request


async def update_associated_raw_file_async(file_id: str, request: Request):
    await db.gridfs_update_metadata_async(
        {"_id": ObjectId(file_id)},
        {
            "status": request.status,
            "updated_at": request.updated_at,
            "root_command_type": request.root_command_type,
            "file_type": "parameter",
            "request_id": request.id,
        },
    )
    return request


def update_associated_gridfs(request: Request):
    db.gridfs_update_metadata(
        {"request_id": request.id},
        {
            "status": request.status,
            "updated_at": request.updated_at,
            "root_command_type": request.root_command_type,
        },
    )
    return request


async def update_associated_gridfs_async(request: Request):
    await db.gridfs_update_metadata_async(
        {"request_id": request.id},
        {
            "status": request.status,
            "updated_at": request.updated_at,
            "root_command_type": request.root_command_type,
        },
    )
    return request


def exists_gridfs(filter):
    return db.gridfs_exists(filter)


async def exists_gridfs_async(filter):
    return await db.gridfs_exists_async(filter)
