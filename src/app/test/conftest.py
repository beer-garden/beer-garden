# -*- coding: utf-8 -*-
import os

import brewtils.test
import pytest
from box import Box
from pymongo import MongoClient
from testcontainers.mongodb import MongoDbContainer

import beer_garden
import beer_garden.config as config
import beer_garden.db.mongo.schema
import beer_garden.events
import beer_garden.router

pytest_plugins = ["brewtils.test.fixtures"]


@pytest.fixture(scope="session")
def mongo_server():
    mongo_version = os.getenv("MONGODB_VERSION", "6.0")

    # TTL cleanup now runs every 1 second instead of 60
    with MongoDbContainer(f"mongo:{mongo_version}").with_command(
        "--setParameter ttlMonitorSleepSecs=1"
    ) as server:
        yield server


@pytest.fixture(scope="session", autouse=True)
def mongo_conn(mongo_server):
    """A MongoDB connection for the duration of the test session."""
    conn = MongoClient(mongo_server.get_connection_url())
    beer_garden.db.mongo.api.sync_db = conn["beer_garden"]

    yield
    beer_garden.db.mongo.api.sync_db = None
    conn.close()


@pytest.fixture(scope="session", autouse=True)
def disable_router_async():
    """Disables async router function"""
    beer_garden.router.async_functions = {}


@pytest.fixture(scope="function", autouse=True)
def data_cleanup():
    """Cleanup all data between test modules to ensure each one is independent"""
    db = beer_garden.db.mongo.api.get_db()
    for schema in beer_garden.db.mongo.schema.__all__:
        schema_class = getattr(beer_garden.db.mongo.schema, schema)
        if isinstance(schema_class, beer_garden.db.mongo.schema.MongoSchema):
            if schema_class.collection is not None:
                db.create_collection(schema_class.collection)
    yield
    db["fs.files"].drop()
    db["fs.chunks"].drop()
    for schema in beer_garden.db.mongo.schema.__all__:
        schema_class = getattr(beer_garden.db.mongo.schema, schema)
        if schema_class.collection is not None:
            db.drop_collection(schema_class.collection)


# @pytest.fixture
# def clear_collections():
#     yield
#     for schema in beer_garden.db.mongo.schema.__all__:
#         schema_class = getattr(beer_garden.db.mongo.schema, schema)
#         if isinstance(schema_class, beer_garden.db.mongo.schema.MongoSchema):
#             if schema_class.collection is not None:
#                 beer_garden.db.mongo.api.get_db()[schema_class.collection].delete_many({})

#     beer_garden.db.mongo.api.get_db()["fs.files"].delete_many({})
#     beer_garden.db.mongo.api.get_db()["fs.chunks"].delete_many({})


@pytest.fixture(scope="module")
def local_garden_name():
    return "somegarden"


@pytest.fixture(scope="module", autouse=True)
def app_config_auth_disabled(local_garden_name):
    app_config = Box(
        {
            "auth": {
                "enabled": False,
                "token_secret": "notsosecret",
                "token_access_ttl": {
                    "garden_admin": 15,
                    "operator": 15,
                    "plugin_admin": 15,
                    "read_only": 15,
                },
                "token_refresh_ttl": {
                    "garden_admin": 720,
                    "operator": 720,
                    "plugin_admin": 720,
                    "read_only": 720,
                },
            },
            "garden": {"name": local_garden_name},
        }
    )
    config.assign(app_config, force=True)
    yield app_config


@pytest.fixture
def app_config_auth_enabled(monkeypatch, local_garden_name):
    app_config = Box(
        {
            "auth": {
                "enabled": True,
                "token_secret": "notsosecret",
                "authentication_handlers": {
                    "basic": {"enabled": True},
                },
                "token_access_ttl": {
                    "garden_admin": 15,
                    "operator": 15,
                    "plugin_admin": 15,
                    "read_only": 15,
                },
                "token_refresh_ttl": {
                    "garden_admin": 720,
                    "operator": 720,
                    "plugin_admin": 720,
                    "read_only": 720,
                },
            },
            "garden": {"name": local_garden_name},
        }
    )
    monkeypatch.setattr(config, "_CONFIG", app_config)
    yield app_config


def pytest_configure():
    # This is so the comparison helpers in brewtils.text.comparison to work correctly
    brewtils.test._running_tests = True
    beer_garden._running_tests = True


def pytest_unconfigure():
    del brewtils.test._running_tests
    del beer_garden._running_tests


@pytest.fixture(autouse=True)
def noop_event_manager():
    """Set a noop event manager so the tests don't try to publish things"""

    class NoopManager:
        def put(self, *args, **kwargs):
            pass

    beer_garden.events.manager = NoopManager()


@pytest.fixture
def bad_id():
    """A bad mongo ID"""
    return "".join(["1" for _ in range(24)])


@pytest.fixture
def jobstore(mongo_conn):
    """A Beer Garden Job Store."""
    from beer_garden.db.mongo.jobstore import MongoJobStore

    js = MongoJobStore()
    yield js
    js.remove_all_jobs()
