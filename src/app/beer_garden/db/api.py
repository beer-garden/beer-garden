# -*- coding: utf-8 -*-
import beer_garden.db.mongo.api
import beer_garden.db.mongo.jobstore
import beer_garden.db.mongo.schema
import beer_garden.db.mongo.util

from_brewtils = beer_garden.db.mongo.schema.from_brewtils
to_brewtils = beer_garden.db.mongo.schema.to_brewtils
combine_raw_query = beer_garden.db.mongo.api.combine_raw_query

get_db = beer_garden.db.mongo.api.get_db
get_db_async = beer_garden.db.mongo.api.get_db_async

check_connection = beer_garden.db.mongo.api.check_connection
check_connection_async = beer_garden.db.mongo.api.check_connection_async

create_connection = beer_garden.db.mongo.api.create_connection
create_connection_async = beer_garden.db.mongo.api.create_connection_async

initial_setup = beer_garden.db.mongo.util.initial_setup

get_job_store = beer_garden.db.mongo.jobstore.get_job_store

count = beer_garden.db.mongo.api.count
count_async = beer_garden.db.mongo.api.count_async

query_unique = beer_garden.db.mongo.api.query_unique
query_unique_async = beer_garden.db.mongo.api.query_unique_async

query = beer_garden.db.mongo.api.query
query_async = beer_garden.db.mongo.api.query_async

reload = beer_garden.db.mongo.api.reload
reload_async = beer_garden.db.mongo.api.reload_async

distinct = beer_garden.db.mongo.api.distinct
distinct_async = beer_garden.db.mongo.api.distinct_async

create_connection = beer_garden.db.mongo.api.create_connection
create_connection_async = beer_garden.db.mongo.api.create_connection_async

gridfs_read = beer_garden.db.mongo.api.gridfs_read
gridfs_read_async = beer_garden.db.mongo.api.gridfs_read_async

update_one = beer_garden.db.mongo.api.update_one
update_one_async = beer_garden.db.mongo.api.update_one_async

create = beer_garden.db.mongo.api.create
create_async = beer_garden.db.mongo.api.create_async

update = beer_garden.db.mongo.api.update
update_async = beer_garden.db.mongo.api.update_async

bulk_update = beer_garden.db.mongo.api.bulk_update
bulk_update_async = beer_garden.db.mongo.api.bulk_update_async

modify = beer_garden.db.mongo.api.modify
modify_async = beer_garden.db.mongo.api.modify_async

delete = beer_garden.db.mongo.api.delete
delete_async = beer_garden.db.mongo.api.delete_async

prune_topics = beer_garden.db.mongo.util.prune_topics

gridfs_create = beer_garden.db.mongo.api.gridfs_create
gridfs_create_async = beer_garden.db.mongo.api.gridfs_create_async

gridfs_put = beer_garden.db.mongo.api.gridfs_put
gridfs_put_async = beer_garden.db.mongo.api.gridfs_put_async

gridfs_update_metadata = beer_garden.db.mongo.api.gridfs_update_metadata
gridfs_update_metadata_async = beer_garden.db.mongo.api.gridfs_update_metadata_async

gridfs_delete = beer_garden.db.mongo.api.gridfs_delete
gridfs_delete_async = beer_garden.db.mongo.api.gridfs_delete_async

gridfs_read = beer_garden.db.mongo.api.gridfs_read
gridfs_read_async = beer_garden.db.mongo.api.gridfs_read_async

gridfs_exists = beer_garden.db.mongo.api.gridfs_exists
gridfs_exists_async = beer_garden.db.mongo.api.gridfs_exists_async
