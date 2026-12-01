# -*- coding: utf-8 -*-
import beer_garden.db.mongo.api
import beer_garden.db.mongo.async_api
import beer_garden.db.mongo.schema
import beer_garden.db.mongo.util

from_brewtils = beer_garden.db.mongo.schema.from_brewtils
to_brewtils = beer_garden.db.mongo.schema.to_brewtils

get_db = beer_garden.db.mongo.async_api.get_db
async_get_db = beer_garden.db.mongo.async_api.async_get_db

check_connection = beer_garden.db.mongo.async_api.check_connection
async_check_connection = beer_garden.db.mongo.async_api.async_check_connection

create_connection = beer_garden.db.mongo.async_api.create_connection
async_create_connection = beer_garden.db.mongo.async_api.async_create_connection

initial_setup = beer_garden.db.mongo.async_api.initial_setup

get_job_store = beer_garden.db.mongo.api.get_job_store

count = beer_garden.db.mongo.async_api.count
count = beer_garden.db.mongo.async_api.async_count

query_unique = beer_garden.db.mongo.async_api.query_unique
async_query_unique = beer_garden.db.mongo.async_api.async_query_unique

query = beer_garden.db.mongo.async_api.query
async_query = beer_garden.db.mongo.async_api.async_query

reload = beer_garden.db.mongo.async_api.reload
async_reload = beer_garden.db.mongo.async_api.async_reload

distinct = beer_garden.db.mongo.async_api.distinct
async_distinct = beer_garden.db.mongo.async_api.async_distinct

async_create_connection = beer_garden.db.mongo.async_api.async_create_connection
async_query = beer_garden.db.mongo.async_api.async_query

async_gridfs_read = beer_garden.db.mongo.async_api.async_gridfs_read
async_update_one = beer_garden.db.mongo.async_api.async_update_one

create = beer_garden.db.mongo.async_api.create
async_create = beer_garden.db.mongo.async_api.async_create

update = beer_garden.db.mongo.async_api.update
async_update = beer_garden.db.mongo.async_api.async_update

bulk_update = beer_garden.db.mongo.async_api.bulk_update
async_bulk_update = beer_garden.db.mongo.async_api.async_bulk_update

modify = beer_garden.db.mongo.async_api.modify
async_modify = beer_garden.db.mongo.async_api.async_modify

delete = beer_garden.db.mongo.async_api.delete
async_delete = beer_garden.db.mongo.async_api.async_delete

combine_raw_query = beer_garden.db.mongo.api.combine_raw_query

prune_topics = beer_garden.db.mongo.util.prune_topics

gridfs_create = beer_garden.db.mongo.async_api.gridfs_create
async_gridfs_create = beer_garden.db.mongo.async_api.async_gridfs_create

gridfs_put = beer_garden.db.mongo.async_api.gridfs_put
async_gridfs_put = beer_garden.db.mongo.async_api.async_gridfs_put

gridfs_update_metadata = beer_garden.db.mongo.async_api.gridfs_update_metadata
async_gridfs_update_metadata = (
    beer_garden.db.mongo.async_api.async_gridfs_update_metadata
)

gridfs_delete = beer_garden.db.mongo.async_api.gridfs_delete
async_gridfs_delete = beer_garden.db.mongo.async_api.async_gridfs_delete

gridfs_read = beer_garden.db.mongo.async_api.gridfs_read
async_gridfs_read = beer_garden.db.mongo.async_api.async_gridfs_read

gridfs_exists = beer_garden.db.mongo.async_api.gridfs_exists
async_gridfs_exists = beer_garden.db.mongo.async_api.async_gridfs_exists
