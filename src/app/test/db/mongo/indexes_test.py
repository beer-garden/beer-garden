# -*- coding: utf-8 -*-

import pytest

from beer_garden.db.mongo.api import get_db
from beer_garden.db.mongo.indexes import check_indexes, ensure_indexes
from beer_garden.db.mongo.schema import MongoSchema
from beer_garden.errors import IndexOperationError


class InvalidSchema(MongoSchema):
    collection = "invalid"
    indexes = [
        {
            "name": "expires_at_index",
            "fields": ["expires_at", "expires_at_2"],
            "expireAfterSeconds": 0,
        },
    ]


class ValidSchema(MongoSchema):
    collection = "valid"
    indexes = [
        {
            "name": "timestamps_index",
            "fields": ["created", "-completed"],
        },
    ]


class TestCheckIndexes(object):

    @pytest.fixture
    def invalid_schema(self):
        get_db().create_collection(InvalidSchema.collection)
        yield InvalidSchema
        get_db()[InvalidSchema.collection].drop()

    @pytest.fixture
    def valid_schema(self):
        get_db().create_collection(ValidSchema.collection)
        yield ValidSchema
        get_db()[ValidSchema.collection].drop()

    def test_invalid_expires_index(self, invalid_schema):
        with pytest.raises(IndexOperationError):
            ensure_indexes(invalid_schema)

    def test_add_index(self, valid_schema):
        count = len(get_db()[valid_schema.collection].index_information())

        ensure_indexes(valid_schema)

        assert count + 1 == len(get_db()[valid_schema.collection].index_information())

    def test_drop_index(self, valid_schema):
        get_db()[valid_schema.collection].create_index(["field"], name="bad_index")

        assert "bad_index" in get_db()[valid_schema.collection].index_information()

        check_indexes(valid_schema)

        assert "bad_index" not in get_db()[valid_schema.collection].index_information()

    def test_ensure_order(self, valid_schema):
        ensure_indexes(valid_schema)

        index = get_db()[valid_schema.collection].index_information()[
            "timestamps_index"
        ]

        for field, order in index["key"]:
            if field == "created":
                assert order == 1
            elif field == "completed":
                assert order == -1
