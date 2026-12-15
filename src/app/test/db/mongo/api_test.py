# -*- coding: utf-8 -*-
import pytest
from box import Box
from brewtils.models import Topic
from mock import Mock
from pymongo.errors import ConnectionFailure

import beer_garden.db.mongo.api


class TestCheckConnection(object):
    @pytest.fixture
    def db_config(self):
        return Box(
            {
                "name": "db_name",
                "connection": {
                    "username": "db_username",
                    "password": "db_password",
                    "host": "db_host",
                    "port": "db_port",
                },
            }
        )

    def test_setup_database_connect(self, monkeypatch, db_config):
        connect_mock = Mock()
        monkeypatch.setattr(beer_garden.db.mongo.api, "MongoClient", connect_mock)

        assert beer_garden.db.mongo.api.check_connection(db_config) is True
        connect_mock.assert_called_with(
            host="db_host",
            port="db_port",
            username="db_username",
            password="db_password",
            authSource=None,
            tz_aware=True,
        )

    def test_setup_database_connect_error(self, monkeypatch, db_config):
        connect_mock = Mock(side_effect=ConnectionFailure())
        monkeypatch.setattr(beer_garden.db.mongo.api, "MongoClient", connect_mock)

        assert beer_garden.db.mongo.api.check_connection(db_config) is False


class TestApiCalls(object):

    def test_create(self):

        assert beer_garden.db.mongo.api.count(Topic) == 0

        topic = Topic(name="foo")
        beer_garden.db.mongo.api.create(topic)

        assert beer_garden.db.mongo.api.count(Topic) == 1

        assert beer_garden.db.mongo.api.query(Topic)[0].id is not None

        raw_topic = beer_garden.db.mongo.api.get_db()["topic"].find({}).to_list()[0]

        assert "_id" in raw_topic
        assert "id" not in raw_topic
