# -*- coding: utf-8 -*-
import datetime
import io
from datetime import timedelta, timezone
from unittest.mock import MagicMock, Mock, patch

import pytest
from brewtils.models import (
    DateTrigger,
    File,
    Job,
    Request,
    RequestTemplate,
)

import beer_garden
from beer_garden import config
from beer_garden.db.mongo.api import count, create, delete, get_db, gridfs_create
from beer_garden.db.mongo.legacy_pruner import (
    prune_action_requests,
    prune_admin_requests,
    prune_files,
    prune_grid_fs,
    prune_info_requests,
    prune_missed_temp_command,
    prune_orphan_files,
    prune_temp_requests,
)
from beer_garden.gridfs import create_raw_file, delete_gridfs_raw_file

FAKE_TIME = datetime.datetime.now(timezone.utc) + timedelta(minutes=60)


@pytest.fixture
def collection_mock():
    return MagicMock(__name__="MOCK")


@pytest.fixture
def task(collection_mock):
    return {
        "collection": collection_mock,
        "field": "test",
        "batch_size": -1,
        "delete_after": timedelta(microseconds=1),
        "additional_query": Mock(),
    }


@pytest.fixture
def action_request():
    action_req = Request(
        system="T",
        system_version="T",
        instance_name="T",
        namespace="T",
        command="T",
        created_at=datetime.datetime(2024, 1, 17),
        updated_at=datetime.datetime(2024, 1, 17),
        status="SUCCESS",
        command_type="ACTION",
    )

    yield create(action_req)


@pytest.fixture
def info_request():
    info_req = Request(
        system="T",
        system_version="T",
        instance_name="T",
        namespace="T",
        command="T",
        created_at=datetime.datetime(2024, 1, 17),
        updated_at=datetime.datetime(2024, 1, 17),
        status="SUCCESS",
        command_type="INFO",
    )

    yield create(info_req)


@pytest.fixture
def admin_request():
    admin_req = Request(
        system="T",
        system_version="T",
        instance_name="T",
        namespace="T",
        command="T",
        created_at=datetime.datetime(2024, 1, 17),
        updated_at=datetime.datetime(2024, 1, 17),
        status="SUCCESS",
        command_type="ADMIN",
    )

    yield create(admin_req)


@pytest.fixture
def temp_request():
    temp_req = Request(
        system="T",
        system_version="T",
        instance_name="T",
        namespace="T",
        command="T",
        created_at=datetime.datetime(2024, 1, 17),
        updated_at=datetime.datetime(2024, 1, 17),
        status="SUCCESS",
        command_type="TEMP",
    )

    yield create(temp_req)


@pytest.fixture
def file():
    file_obj = File(
        owner_id="T",
        file_name="T",
        file_size=1,
        chunk_size=1,
        updated_at=datetime.datetime(2024, 1, 17),
    )

    yield create(file_obj)


@pytest.fixture()
def raw_file():
    rawfile = create_raw_file(io.BytesIO("hello".encode("utf-8")))
    yield rawfile
    delete_gridfs_raw_file(rawfile.id)


@pytest.fixture
def in_progress():
    in_progress_obj = Request(
        system="T",
        system_version="T",
        instance_name="T",
        namespace="T",
        command="T",
        created_at=datetime.datetime(2024, 1, 17),
        updated_at=datetime.datetime(2024, 1, 17),
        status="IN_PROGRESS",
    )

    yield create(in_progress_obj)


@pytest.fixture
def created():
    created_obj = Request(
        system="T1",
        system_version="T",
        instance_name="T",
        namespace="T",
        command="T",
        created_at=datetime.datetime(2024, 1, 17),
        updated_at=datetime.datetime(2024, 1, 17),
        status="CREATED",
    )

    yield create(created_obj)


@pytest.fixture
def canceled():
    canceled_obj = Request(
        system="T1",
        system_version="T",
        instance_name="T",
        namespace="T",
        command="T",
        created_at=datetime.datetime(2024, 1, 17),
        updated_at=datetime.datetime(2024, 1, 17),
        status="CANCELED",
    )

    yield create(canceled_obj)


class TestMongoPruner(object):

    @patch("beer_garden.db.mongo.legacy_pruner.datetime")
    def test_prune_info_requests(self, mock_datetime, info_request):
        mock_datetime.now.return_value = FAKE_TIME
        config._CONFIG = {"db": {"prune": {"batch_size": -1, "ttl": {"info": 1}}}}
        prune_info_requests()
        assert count(Request, command_type="INFO") == 0

    @patch("beer_garden.db.mongo.legacy_pruner.datetime")
    def test_prune_info_requests_children(self, mock_datetime):
        mock_datetime.now.return_value = FAKE_TIME
        config._CONFIG = {"db": {"prune": {"batch_size": -1, "ttl": {"info": 1}}}}

        grandparent = create(
            Request(
                system="T",
                system_version="T",
                instance_name="T",
                namespace="T",
                command="G",
                created_at=datetime.datetime.now(timezone.utc) - timedelta(minutes=60),
                updated_at=datetime.datetime.now(timezone.utc) - timedelta(minutes=60),
                status="SUCCESS",
                command_type="INFO",
            )
        )

        parent = create(
            Request(
                system="T",
                system_version="T",
                instance_name="T",
                namespace="T",
                command="P",
                created_at=datetime.datetime.now(timezone.utc) - timedelta(minutes=60),
                updated_at=datetime.datetime.now(timezone.utc) - timedelta(minutes=60),
                status="SUCCESS",
                command_type="INFO",
                has_parent=True,
                parent_id=str(grandparent.id),
            )
        )

        create(
            Request(
                system="T",
                system_version="T",
                instance_name="T",
                namespace="T",
                command="C",
                created_at=datetime.datetime.now(timezone.utc) - timedelta(minutes=60),
                updated_at=datetime.datetime.now(timezone.utc) - timedelta(minutes=60),
                status="SUCCESS",
                command_type="INFO",
                has_parent=True,
                parent_id=str(parent.id),
            )
        )

        prune_info_requests()
        assert count(Request, command_type="INFO") == 0

    @patch("beer_garden.db.mongo.legacy_pruner.datetime")
    def test_prune_action_requests(self, mock_datetime, action_request):
        mock_datetime.now.return_value = FAKE_TIME
        config._CONFIG = {"db": {"prune": {"batch_size": -1, "ttl": {"action": 1}}}}
        prune_action_requests()
        assert count(Request, command_type="ACTION") == 0

    @patch("beer_garden.db.mongo.legacy_pruner.datetime")
    def test_prune_action_request_no_command_type(
        self, mock_datetime, in_progress, created, canceled
    ):
        mock_datetime.now.return_value = FAKE_TIME
        config._CONFIG = {"db": {"prune": {"batch_size": -1, "ttl": {"action": 1}}}}
        prune_action_requests()

        assert count(Request, command_type="ACTION") == 0
        assert count(Request, command_type=None) == 2

    @patch("beer_garden.db.mongo.legacy_pruner.datetime")
    def test_prune_admin_requests(self, mock_datetime, admin_request):
        mock_datetime.now.return_value = FAKE_TIME
        config._CONFIG = {"db": {"prune": {"batch_size": -1, "interval": 15}}}
        prune_admin_requests()
        assert count(Request, command_type="ADMIN") == 0

    @patch("beer_garden.db.mongo.legacy_pruner.datetime")
    def test_prune_temp_requests(self, mock_datetime, temp_request):
        mock_datetime.now.return_value = FAKE_TIME
        config._CONFIG = {"db": {"prune": {"batch_size": -1, "interval": 15}}}
        prune_temp_requests()
        assert count(Request, command_type="TEMP") == 0

    def test_prune_files(self, file, raw_file):
        config._CONFIG = {"db": {"prune": {"batch_size": -1, "ttl": {"file": 1}}}}
        prune_files()
        assert count(File) == 0

    def test_skip_prune_request_gridfs_files(self, monkeypatch):
        db = get_db()

        db["request"].delete_many({})
        db["fs.files"].delete_many({})
        db["fs.chunks"].delete_many({})

        config._CONFIG = {
            "db": {
                "prune": {
                    "batch_size": -1,
                    "ttl": {"file": 1, "info": -1, "action": -1},
                }
            }
        }

        FAKE_TIME = datetime.datetime.now(timezone.utc) + timedelta(minutes=60)

        class mydatetime(datetime.datetime):
            @classmethod
            def now(cls, *arg, **kwargs):
                return FAKE_TIME

        monkeypatch.setattr(beer_garden.db.mongo.legacy_pruner, "datetime", mydatetime)

        request = create(
            Request(
                system="T",
                system_version="T",
                instance_name="T",
                namespace="T",
                command="T",
                # created_at=datetime.datetime(2024, 1, 17),
                updated_at=datetime.datetime(2024, 1, 17),
                status="SUCCESS",
                command_type="ACTION",
            )
        )
        gridfs_create(model="test", request_id=request.id, output=True)
        gridfs_create(model="test", request_id=request.id, parameters=True)

        # Orphaned Gridfs files
        assert db["fs.files"].count_documents({}) == 2
        assert db["fs.chunks"].count_documents({}) == 2

        prune_grid_fs()
        assert db["fs.files"].count_documents({}) == 2
        assert db["fs.chunks"].count_documents({}) == 2
        db["request"].delete_many({})
        db["fs.files"].delete_many({})
        db["fs.chunks"].delete_many({})

    def test_prune_request_gridfs_files(self, monkeypatch):
        db = get_db()

        db["request"].delete_many({})
        db["fs.files"].delete_many({})
        db["fs.chunks"].delete_many({})

        config._CONFIG = {
            "db": {
                "prune": {
                    "batch_size": -1,
                    "ttl": {"file": 1, "info": -1, "action": -1},
                }
            }
        }

        FAKE_TIME = datetime.datetime.now(timezone.utc) + timedelta(minutes=60)

        class mydatetime(datetime.datetime):
            @classmethod
            def now(cls, *arg, **kwargs):
                return FAKE_TIME

        monkeypatch.setattr(beer_garden.db.mongo.legacy_pruner, "datetime", mydatetime)

        request = create(
            Request(
                system="T",
                system_version="T",
                instance_name="T",
                namespace="T",
                command="T",
                # created_at=datetime.datetime(2024, 1, 17),
                updated_at=datetime.datetime(2024, 1, 17),
                status="SUCCESS",
                command_type="ACTION",
            )
        )

        gridfs_create(model="test", request_id=request.id, output=True)
        gridfs_create(model="test", request_id=request.id, parameters=True)

        db["request"].delete_one({})
        # Orphaned Gridfs files
        assert db["fs.files"].count_documents({}) == 2
        assert db["fs.chunks"].count_documents({}) == 2

        prune_grid_fs()
        assert db["fs.files"].count_documents({}) == 0
        assert db["fs.chunks"].count_documents({}) == 0

    def test_prune_raw_file_gridfs_files(self, monkeypatch):
        db = get_db()

        db["raw_file"].delete_many({})
        db["fs.files"].delete_many({})
        db["fs.chunks"].delete_many({})

        config._CONFIG = {
            "db": {
                "prune": {
                    "batch_size": -1,
                    "ttl": {"file": 1, "info": -1, "action": -1},
                }
            }
        }

        FAKE_TIME = datetime.datetime.now(timezone.utc) + timedelta(minutes=60)

        class mydatetime(datetime.datetime):
            @classmethod
            def now(cls, *arg, **kwargs):
                return FAKE_TIME

        monkeypatch.setattr(beer_garden.db.mongo.legacy_pruner, "datetime", mydatetime)

        create_raw_file(io.BytesIO("hello".encode("utf-8")))

        # Orphaned Gridfs files
        assert db["fs.files"].count_documents({}) == 1
        assert db["fs.chunks"].count_documents({}) == 1

        prune_grid_fs()
        assert db["fs.files"].count_documents({}) == 0
        assert db["fs.chunks"].count_documents({}) == 0


class TestMissedTempPruner(object):
    @pytest.fixture
    def missed_child_request(self):
        parent = create(
            Request(
                system="T",
                system_version="T",
                instance_name="T",
                namespace="T",
                command="T",
                created_at=datetime.datetime(2024, 1, 17),
                updated_at=datetime.datetime(2024, 1, 17),
                status="SUCCESS",
                command_type="ACTION",
            )
        )

        child = create(
            Request(
                system="T",
                system_version="T",
                instance_name="T",
                namespace="T",
                command="T",
                created_at=datetime.datetime(2024, 1, 17),
                updated_at=datetime.datetime(2024, 1, 17),
                status="SUCCESS",
                command_type="TEMP",
                has_parent=True,
                parent_id=str(parent.id),
            )
        )

        yield child

    @pytest.fixture
    def valid_child_request(self):
        parent = create(
            Request(
                system="T",
                system_version="T",
                instance_name="T",
                namespace="T",
                command="T",
                created_at=datetime.datetime(2024, 1, 17),
                updated_at=datetime.datetime(2024, 1, 17),
                status="IN_PROGRESS",
                command_type="ACTION",
            )
        )

        child = create(
            Request(
                system="T",
                system_version="T",
                instance_name="T",
                namespace="T",
                command="T",
                created_at=datetime.datetime(2024, 1, 17),
                updated_at=datetime.datetime(2024, 1, 17),
                status="SUCCESS",
                command_type="TEMP",
                has_parent=True,
                parent_id=str(parent.id),
            )
        )

        yield child

    @patch("beer_garden.db.mongo.legacy_pruner.datetime")
    def test_missed_temp_pruner(self, mock_datetime, missed_child_request):
        mock_datetime.now.return_value = FAKE_TIME
        config._CONFIG = {"db": {"prune": {"batch_size": -1, "interval": 1}}}
        assert count(Request, command_type="TEMP") == 1

        prune_missed_temp_command()
        assert count(Request, command_type="TEMP") == 0

    def test_valid_temp_pruner(self, valid_child_request):
        config._CONFIG = {"db": {"prune": {"batch_size": -1, "interval": 1}}}
        assert count(Request, command_type="TEMP") == 1
        prune_missed_temp_command()
        assert count(Request, command_type="TEMP") == 1


class TestOrphanFile(object):

    @pytest.fixture
    def orphan_request_file(self):

        owner = create(
            Request(
                system="T",
                system_version="T",
                instance_name="T",
                namespace="T",
                command="T",
                created_at=datetime.datetime(2024, 1, 17),
                updated_at=datetime.datetime(2024, 1, 17),
                status="SUCCESS",
                command_type="ACTION",
            )
        )

        file = create(
            File(
                owner_id=str(owner.id),
                file_name="T",
                file_size=1,
                chunk_size=1,
                updated_at=datetime.datetime(2024, 1, 17),
                owner_type="REQUEST",
            )
        )

        delete(owner)

        yield file

    @pytest.fixture
    def orphan_job_file(self, ts_dt, request_template_dict):

        owner = create(
            Job(
                name="T",
                trigger_type="date",
                trigger=DateTrigger(run_date=ts_dt),
                request_template=RequestTemplate(**request_template_dict),
            )
        )

        file = create(
            File(
                owner_id=str(owner.id),
                file_name="T",
                file_size=1,
                chunk_size=1,
                updated_at=datetime.datetime(2024, 1, 17),
                owner_type="JOB",
            )
        )

        delete(owner)

        yield file

    @pytest.fixture
    def deleted_request_file(self):

        owner = create(
            Request(
                system="T",
                system_version="T",
                instance_name="T",
                namespace="T",
                command="T",
                created_at=datetime.datetime(2024, 1, 17),
                updated_at=datetime.datetime(2024, 1, 17),
                status="SUCCESS",
                command_type="ACTION",
            )
        )

        file = create(
            File(
                owner_id=str(owner.id),
                file_name="T",
                file_size=1,
                chunk_size=1,
                updated_at=datetime.datetime(2024, 1, 17),
                owner_type="REQUEST",
            )
        )

        delete(owner)

        yield file

    @pytest.fixture
    def deleted_job_file(self, ts_dt, request_template_dict):

        owner = create(
            Job(
                name="T",
                trigger_type="date",
                trigger=DateTrigger(run_date=ts_dt),
                request_template=RequestTemplate(**request_template_dict),
            )
        )

        file = create(
            File(
                owner_id=str(owner.id),
                file_name="T",
                file_size=1,
                chunk_size=1,
                updated_at=datetime.datetime(2024, 1, 17),
                owner_type="JOB",
            )
        )

        delete(owner)

        yield file

    def test_orphan_file(self, orphan_request_file, deleted_request_file):
        config._CONFIG = {"db": {"prune": {"batch_size": -1, "interval": 1}}}
        assert count(File) == 2

        prune_orphan_files()

        assert count(File) == 0

    def test_orphan_job(self, orphan_job_file, deleted_job_file):
        config._CONFIG = {"db": {"prune": {"batch_size": -1, "interval": 1}}}
        assert count(File) == 2

        prune_orphan_files()
        assert count(File) == 0
