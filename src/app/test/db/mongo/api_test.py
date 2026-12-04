# -*- coding: utf-8 -*-
import pytest
from box import Box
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
