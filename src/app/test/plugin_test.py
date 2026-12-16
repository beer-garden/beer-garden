# -*- coding: utf-8 -*-
import pytest
from brewtils.models import Command, Instance, System
from mock import MagicMock, Mock, patch

import beer_garden.monitor
from beer_garden.plugin import StatusMonitor, initialize, update
from beer_garden.systems import create_system, get_system


@pytest.fixture
def queue_mock(monkeypatch):

    def create(*_):
        return {
            "queue_type": "rabbitmq",
            "queue_info": {
                "admin": {"name": "admin.topic"},
                "request": {"name": "default.topic"},
            },
        }

    queue = MagicMock(create=create)
    monkeypatch.setattr(beer_garden.plugin, "queue", queue)
    return queue


@pytest.fixture
def lmp_mock(monkeypatch):
    lpm = Mock()
    monkeypatch.setattr(beer_garden.plugin, "lpm", lpm)
    return lpm


@pytest.fixture
def monitor():
    return StatusMonitor()


@pytest.fixture
def system():
    yield create_system(
        System(
            name="original",
            version="v0.0.0.dev1",
            namespace="beer_garden",
            garden_name="default",
            local=True,
            commands=[Command(name="original")],
            instances=[
                Instance(
                    name="instance1", status="INITIALIZING", metadata={"runner_id": "1"}
                )
            ],
        )
    )


@pytest.fixture
def system2():
    yield create_system(
        System(
            name="original2",
            version="v0.0.0.dev1",
            namespace="beer_garden",
            garden_name="default",
            local=True,
            commands=[Command(name="original")],
            instances=[
                Instance(
                    name="instance1", status="INITIALIZING", metadata={"runner_id": "1"}
                ),
                Instance(
                    name="instance2", status="INITIALIZING", metadata={"runner_id": "2"}
                ),
            ],
        )
    )


class TestPlugin(object):

    def test_update_status_single_instance(self, system):
        target_instance_id = system.instances[0].id

        update(instance_id=target_instance_id, new_status="RUNNING")

        updated_system = get_system(system.id)

        for instance in updated_system.instances:
            if instance.id == target_instance_id:
                assert instance.status == "RUNNING"
            else:
                assert instance.status != "RUNNING"

    def test_update_status_double_instance(self, system2):
        target_instance_id = system2.instances[0].id

        update(instance_id=target_instance_id, new_status="RUNNING")

        updated_system = get_system(system2.id)

        for instance in updated_system.instances:
            if instance.id == target_instance_id:
                assert instance.status == "RUNNING"
            else:
                assert instance.status != "RUNNING"

    def test_plugin_lifecycle_single_instance(self, queue_mock, lmp_mock, system):

        # Init Plugin
        target_instance_id = system.instances[0].id
        initialize(instance_id=target_instance_id, runner_id="3")

        updated_system = get_system(system.id)

        assert len(updated_system.instances) == 1

        for instance in updated_system.instances:
            if instance.id == target_instance_id:
                assert instance.metadata["runner_id"] == "3"
            else:
                assert instance.metadata["runner_id"] != "3"

        # Start Plugin
        update(instance_id=target_instance_id, new_status="RUNNING")

        updated_system = get_system(system.id)

        assert len(updated_system.instances) == 1

        for instance in updated_system.instances:
            if instance.id == target_instance_id:
                assert instance.status == "RUNNING"
            else:
                assert instance.status != "RUNNING"

    def test_plugin_lifecycle_multi_instance(self, queue_mock, lmp_mock, system2):

        # Init Plugin 1
        target_instance_id = system2.instances[0].id
        initialize(instance_id=target_instance_id, runner_id="3")

        updated_system = get_system(system2.id)

        assert len(updated_system.instances) == 2

        for instance in updated_system.instances:
            if instance.id == target_instance_id:
                assert instance.metadata["runner_id"] == "3"
            else:
                assert instance.metadata["runner_id"] != "3"

        # Start Plugin 1
        update(instance_id=target_instance_id, new_status="RUNNING")

        updated_system = get_system(system2.id)

        assert len(updated_system.instances) == 2

        for instance in updated_system.instances:
            if instance.id == target_instance_id:
                assert instance.status == "RUNNING"
            else:
                assert instance.status != "RUNNING"

        # Init Plugin 2
        target_instance_id = system2.instances[1].id
        initialize(instance_id=target_instance_id, runner_id="4")

        updated_system = get_system(system2.id)

        assert len(updated_system.instances) == 2

        for instance in updated_system.instances:
            if instance.id == target_instance_id:
                assert instance.metadata["runner_id"] == "4"
            else:
                assert instance.metadata["runner_id"] == "3"

        # Start Plugin 2
        update(instance_id=target_instance_id, new_status="RUNNING")

        updated_system = get_system(system2.id)

        assert len(updated_system.instances) == 2

        for instance in updated_system.instances:
            assert instance.status == "RUNNING"


@patch("time.sleep", Mock())
class TestStatusMonitor(object):
    def test_run_stopped(self, monkeypatch, monitor):
        check_mock = Mock()
        request_mock = Mock()
        monkeypatch.setattr(monitor, "check_status", check_mock)
        monkeypatch.setattr(monitor, "request_status", request_mock)

        stop_mock = Mock(wait=Mock(return_value=True))
        monkeypatch.setattr(monitor, "_stop_event", stop_mock)

        monitor.run()

        assert check_mock.called is False
        assert request_mock.called is False

    def test_run(self, monkeypatch, monitor):
        check_mock = Mock()
        request_mock = Mock()
        monkeypatch.setattr(monitor, "check_status", check_mock)
        monkeypatch.setattr(monitor, "request_status", request_mock)

        stop_mock = Mock(wait=Mock(side_effect=[False, True]))
        monkeypatch.setattr(monitor, "_stop_event", stop_mock)

        monitor.run()

        assert check_mock.called is True
        assert request_mock.called is True

    def test_request_status(self, monitor, queue_mock):
        monitor.request_status()
        expiration = str(monitor.heartbeat_interval * 1000)

        queue_mock.put.assert_called_once_with(
            monitor.status_request, routing_key="admin", expiration=expiration
        )

    def test_request_status_exception(self, monitor, queue_mock):
        queue_mock.put.side_effect = IOError

        monitor.request_status()
        expiration = str(monitor.heartbeat_interval * 1000)
        queue_mock.put.assert_called_once_with(
            monitor.status_request, routing_key="admin", expiration=expiration
        )

    def test_break_on_stop(self, monkeypatch, monitor, bg_system):
        stopped_mock = Mock(return_value=True)
        monkeypatch.setattr(monitor, "stopped", stopped_mock)

        monkeypatch.setattr(
            beer_garden.plugin.db, "query", Mock(return_value=[bg_system])
        )

        monitor.check_status()
        assert stopped_mock.called is True

    def test_mark_as_unresponsive(self, monkeypatch, monitor, bg_system, bg_instance):
        stopped_mock = Mock(side_effect=[False, True])
        monkeypatch.setattr(monitor, "stopped", stopped_mock)

        update_mock = Mock()
        monkeypatch.setattr(beer_garden.plugin, "update", update_mock)

        monkeypatch.setattr(
            beer_garden.plugin.db, "query", Mock(return_value=[bg_system])
        )

        monitor.check_status()
        assert update_mock.called is True

    def test_mark_as_running(self, monkeypatch, monitor, bg_system, bg_instance, ts_dt):
        stopped_mock = Mock(side_effect=[False, True])
        monkeypatch.setattr(monitor, "stopped", stopped_mock)

        update_mock = Mock()
        monkeypatch.setattr(beer_garden.plugin, "update", update_mock)

        bg_instance.status = "UNRESPONSIVE"
        monkeypatch.setattr(
            beer_garden.plugin.db, "query", Mock(return_value=[bg_system])
        )

        monkeypatch.setattr(
            beer_garden.plugin, "datetime", Mock(now=Mock(return_value=ts_dt))
        )

        monitor.check_status()
        assert update_mock.called is True
