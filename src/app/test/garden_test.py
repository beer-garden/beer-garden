# -*- coding: utf-8 -*-
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from brewtils.models import Connection as BrewtilsConnection
from brewtils.models import Event, Events
from brewtils.models import Garden as BrewtilsGarden
from brewtils.models import StatusHistory
from brewtils.models import System as BrewtilsSystem
from mock import Mock
from mongoengine import DoesNotExist

import beer_garden
from beer_garden import config
from beer_garden.db.mongo.models import Garden, System
from beer_garden.garden import (
    check_garden_receiving_heartbeat,
    create_garden,
    garden_unresponsive_trigger,
    get_garden,
    get_gardens,
    handle_event,
    load_garden_file,
    local_garden,
    remove_garden,
    update_garden_status,
    upsert_garden,
)
from beer_garden.systems import create_system


@pytest.fixture(autouse=True)
def drop():
    yield
    Garden.drop_collection()
    System.drop_collection()


@pytest.fixture
def localgarden():
    garden = create_garden(
        BrewtilsGarden(
            name="localgarden",
            connection_type="LOCAL",
            version=beer_garden.__version__,
        )
    )
    create_system(
        BrewtilsSystem(
            name="localsystem",
            version="1.2.3",
            namespace="localgarden",
            local=True,
            garden_name=garden.name,
        )
    )
    yield garden


@pytest.fixture
def remotegarden():
    yield create_garden(
        BrewtilsGarden(
            name="remotegarden",
            connection_type="REMOTE",
            systems=[
                BrewtilsSystem(
                    name="remotesystem",
                    version="1.2.3",
                    namespace="remotegarden",
                    local=False,
                    garden_name="remotegarden",
                )
            ],
            version="1.0.0",
        )
    )


class TestGarden:
    @classmethod
    def setup_class(cls):
        config._CONFIG = {"garden": {"name": "localgarden"}}

    def test_get_garden(self, localgarden):
        """get_garden should allow for retrieval by name"""
        garden = get_garden(localgarden.name)

        assert type(garden) is BrewtilsGarden
        assert garden.name == localgarden.name

    def test_get_garden_raises_exception_when_not_found(self):
        """get_garden should raise DoesNotExist if no garden is found"""
        with pytest.raises(DoesNotExist):
            get_garden("notagarden")

    def test_get_gardens_includes_localgarden(self, localgarden, remotegarden):
        """get_gardens should include local gardens when requested"""
        gardens = get_gardens(include_local=True)

        assert len(gardens) == 2
        assert localgarden.name in [garden.name for garden in gardens]

    def test_get_gardens_excludes_localgarden(self, localgarden, remotegarden):
        """get_gardens should exclude local gardens when requested"""
        gardens = get_gardens(include_local=False)

        assert len(gardens) == 1
        assert localgarden.name != gardens[0].name

    def test_local_garden_returns_brewtils_model(self, localgarden):
        """local_garden returns a brewtils Garden"""
        garden = local_garden()

        assert type(garden) is BrewtilsGarden

    def test_local_garden_returns_all_systems(self, localgarden, remotegarden):
        """local_garden returns all systems (those of the local garden and its
        downstream gardens) when requested"""
        garden = local_garden(all_systems=True)

        assert len(garden.systems) == 2

    def test_local_garden_returns_local_systems(self, localgarden, remotegarden):
        """local_garden returns local systems (those of the local garden only)
        when requested"""
        garden = local_garden(all_systems=False)

        assert len(garden.systems) == 1

    def test_remove_garden_removes_related_systems(self, localgarden, remotegarden):
        """remove_garden should also remove any systems of the garden"""
        remove_garden(remotegarden.name)

        # using len() instead of the QuerySet count() to silence pymongo warnings
        assert len(Garden.objects.filter(name=remotegarden.name)) == 0
        assert len(System.objects.filter(namespace=remotegarden.name)) == 0

        # confirm that systems of other gardens remain intact
        assert len(System.objects.filter(namespace=localgarden.name)) == 1

    def test_create_garden_default_config(self, bg_garden):
        """create_garden set publishing connections to Missing Configuration when missing"""

        bg_garden.publishing_connections = []
        garden = create_garden(bg_garden)
        for connection in garden.publishing_connections:
            assert connection.status == "MISSING_CONFIGURATION"

    def test_load_configuration_file(self, bg_garden, tmpdir):
        """Loads a yaml file containing configuration details"""

        contents = """publishing: true
receiving: true
http:
  access_token: null
  api_version: 1
  client_timeout: -1
  enabled: true
  host: localhost
  password: null
  port: 2337
  refresh_token: null
  ssl:
    ca_cert: null
    ca_path: null
    ca_verify: true
    client_cert: null
    client_cert_verify: NONE
    client_key: null
    enabled: false
    private_key: null
    public_key: null
  url_prefix: /
  username: null
skip_events: []
stomp:
  enabled: false
  headers: [{"key":"foo", "value":"bar"},{"key":"alpha", "value":"beta"}]
  host: localhost
  password: password
  port: 61613
  send_destination: Beer_Garden_Operations_Parent
  ssl:
    ca_cert: null
    client_cert: null
    client_key: null
    use_ssl: false
  subscribe_destination: Beer_Garden_Forward_Parent
  username: beer_garden"""
        config_file = Path(tmpdir, "garden.yaml")
        with open(config_file, "w") as f:
            f.write(contents)

        config._CONFIG = {"downstream": {"directory": tmpdir}}

        garden = load_garden_file(bg_garden)
        for connection in garden.publishing_connections:
            if connection.api == "HTTP":
                assert connection.status == "PUBLISHING"
            else:
                assert connection.status == "NOT_CONFIGURED"

        os.remove(config_file)

    def test_load_configuration_file_stomp(self, bg_garden, tmpdir):
        """Loads a yaml file containing configuration details"""

        contents = """publishing: true
receiving: true
http:
  access_token: null
  api_version: 1
  client_timeout: -1
  enabled: false
  host: localhost
  password: null
  port: 2337
  refresh_token: null
  ssl:
    ca_cert: null
    ca_path: null
    ca_verify: true
    client_cert: null
    client_cert_verify: NONE
    client_key: null
    enabled: false
    private_key: null
    public_key: null
  url_prefix: /
  username: null
skip_events: []
stomp:
  enabled: true
  headers: [{"key":"foo", "value":"bar"},{"key":"alpha", "value":"beta"}]
  host: localhost
  password: password
  port: 61613
  send_destination: Beer_Garden_Operations_Parent
  ssl:
    ca_cert: null
    client_cert: null
    client_key: null
    use_ssl: false
  subscribe_destination: Beer_Garden_Forward_Parent
  username: beer_garden"""
        config_file = Path(tmpdir, "garden.yaml")
        with open(config_file, "w") as f:
            f.write(contents)

        config._CONFIG = {"downstream": {"directory": tmpdir}}

        garden = load_garden_file(bg_garden)
        for connection in garden.publishing_connections:
            if connection.api == "STOMP":
                assert connection.status == "PUBLISHING"
                assert {"key": "foo", "value": "bar"} in connection.config.get(
                    "headers"
                )
                assert {"key": "alpha", "value": "beta"} in connection.config.get(
                    "headers"
                )
            else:
                assert connection.status == "NOT_CONFIGURED"

        for connection in garden.receiving_connections:
            if connection.api == "STOMP":
                assert connection.status == "RECEIVING"

        os.remove(config_file)

    def test_load_configuration_file_disabled_publishing(self, bg_garden, tmpdir):
        """Loads a yaml file containing configuration details"""

        contents = """publishing: false
receiving: true
http:
  access_token: null
  api_version: 1
  client_timeout: -1
  enabled: true
  host: localhost
  password: null
  port: 2337
  refresh_token: null
  ssl:
    ca_cert: null
    ca_path: null
    ca_verify: true
    client_cert: null
    client_cert_verify: NONE
    client_key: null
    enabled: false
    private_key: null
    public_key: null
  url_prefix: /
  username: null
skip_events: []
stomp:
  enabled: false
  headers: []
  host: localhost
  password: password
  port: 61613
  send_destination: Beer_Garden_Operations_Parent
  ssl:
    ca_cert: null
    client_cert: null
    client_key: null
    use_ssl: false
  subscribe_destination: Beer_Garden_Forward_Parent
  username: beer_garden"""
        config_file = Path(tmpdir, "garden.yaml")

        with open(config_file, "w") as f:
            f.write(contents)

        config._CONFIG = {"downstream": {"directory": tmpdir}}

        garden = load_garden_file(bg_garden)
        for connection in garden.publishing_connections:
            assert connection.status == "DISABLED"

        os.remove(config_file)

    def test_load_configuration_file_disable_receiving(self, bg_garden, tmpdir):
        """Loads a yaml file containing configuration details"""

        contents = """publishing: true
receiving: false
http:
  access_token: null
  api_version: 1
  client_timeout: -1
  enabled: true
  host: localhost
  password: null
  port: 2337
  refresh_token: null
  ssl:
    ca_cert: null
    ca_path: null
    ca_verify: true
    client_cert: null
    client_cert_verify: NONE
    client_key: null
    enabled: false
    private_key: null
    public_key: null
  url_prefix: /
  username: null
skip_events: []
stomp:
  enabled: false
  headers: []
  host: localhost
  password: password
  port: 61613
  send_destination: Beer_Garden_Operations_Parent
  ssl:
    ca_cert: null
    client_cert: null
    client_key: null
    use_ssl: false
  subscribe_destination: Beer_Garden_Forward_Parent
  username: beer_garden"""
        config_file = Path(tmpdir, "garden.yaml")
        with open(config_file, "w") as f:
            f.write(contents)

        config._CONFIG = {"downstream": {"directory": tmpdir}}

        bg_garden.receiving_connections = [
            BrewtilsConnection(api="http", status="RECEIVING")
        ]

        garden = load_garden_file(bg_garden)
        for connection in garden.receiving_connections:
            assert connection.status == "DISABLED"

        os.remove(config_file)

    # def test_remove_garden_cleans_up_remote_user_entries(self, bg_garden):
    #     """remove_garden should remove any RemoteUser entries for that garden"""
    #     garden = create_garden(bg_garden)
    #     remote_user = RemoteUser(username="remoteuser", garden=garden.name).save()

    #     remove_garden(garden.name)

    #     remote_user_count = len(
    #         RemoteUser.objects.filter(username=remote_user.username, garden=garden.name)
    #     )

    #     assert remote_user_count == 0

    def test_check_garden_receiving_heartbeat_update_heartbeat(self):
        garden = check_garden_receiving_heartbeat("http", garden_name="new_garden")

        assert len(garden.receiving_connections) == 1
        assert garden.receiving_connections[0].status == "DISABLED"

    def test_check_garden_receiving_heartbeat_existing_garden_new_api_with_config(
        self, tmpdir, bg_garden
    ):
        bg_garden.systems = []

        garden = create_garden(bg_garden)
        assert len(garden.receiving_connections) == 1

        contents = """publishing: true
receiving: true
http:
  access_token: null
  api_version: 1
  client_timeout: -1
  enabled: true
  host: localhost
  password: null
  port: 2337
  refresh_token: null
  ssl:
    ca_cert: null
    ca_path: null
    ca_verify: true
    client_cert: null
    client_cert_verify: NONE
    client_key: null
    enabled: false
    private_key: null
    public_key: null
  url_prefix: /
  username: null
skip_events: []
stomp:
  enabled: false
  headers: []
  host: localhost
  password: password
  port: 61613
  send_destination: Beer_Garden_Operations_Parent
  ssl:
    ca_cert: null
    client_cert: null
    client_key: null
    use_ssl: false
  subscribe_destination: Beer_Garden_Forward_Parent
  username: beer_garden"""
        config_file = Path(tmpdir, f"{garden.name}.yaml")
        with open(config_file, "w") as f:
            f.write(contents)

        config._CONFIG = {"downstream": {"directory": tmpdir}}

        garden = check_garden_receiving_heartbeat("STOMP", garden_name=garden.name)

        assert len(garden.receiving_connections) == 2

        for connection in garden.receiving_connections:
            if connection.api == "STOMP":
                assert connection.status == "DISABLED"
            else:
                assert connection.status == "RECEIVING"

        os.remove(config_file)

    def test_check_garden_receiving_heartbeat_existing_garden_new_api(self, bg_garden):
        bg_garden.systems = []

        garden = create_garden(bg_garden)
        assert len(garden.receiving_connections) == 1

        garden = check_garden_receiving_heartbeat("STOMP", garden_name=garden.name)

        assert len(garden.receiving_connections) == 2

        for connection in garden.receiving_connections:
            if connection.api == "STOMP":
                assert connection.status == "DISABLED"
            else:
                assert connection.status == "RECEIVING"

    def test_update_garden_status_stopped(self, bg_garden):
        bg_garden.systems = []
        create_garden(bg_garden)
        garden = update_garden_status(bg_garden.name, "STOPPED")

        assert len(garden.receiving_connections) > 0
        assert len(garden.publishing_connections) > 0

        for connection in garden.receiving_connections:
            assert connection.status == "DISABLED"
        for connection in garden.publishing_connections:
            assert connection.status == "DISABLED"

    def test_update_garden_status_start(self, bg_garden):
        for connection in bg_garden.receiving_connections:
            connection.status = "DISABLED"
        for connection in bg_garden.publishing_connections:
            connection.status = "DISABLED"
        bg_garden.systems = []

        create_garden(bg_garden)
        garden = update_garden_status(bg_garden.name, "RUNNING")

        for connection in garden.receiving_connections:
            assert connection.status == "RECEIVING"
        for connection in garden.publishing_connections:
            assert connection.status == "PUBLISHING"

    def test_upsert_garden_add_downstream(self, bg_garden):
        bg_garden.systems = []

        bg_garden.downstream = [
            BrewtilsGarden(
                name="child",
                connection_type="REMOTE",
                has_upstream=True,
                upstream="garden",
            )
        ]

        upsert_garden(bg_garden)

        downstream_garden = get_garden("child")
        upstream = get_garden("garden")

        assert downstream_garden.name == "child"
        assert len(upstream.downstream) == 1

    def test_upsert_garden_update_values(self, bg_garden):
        bg_garden.systems = []
        bg_garden.has_upstream = False
        bg_garden.metadata = {"test": "test"}
        bg_garden.connection_type = "REMOTE"
        bg_garden.version = "1.0.0"

        garden = create_garden(bg_garden)
        assert garden.version == "1.0.0"

        garden.has_upstream = True
        garden.metadata = {"alt": "alt"}
        garden.connection_type = "LOCAL"
        garden.version = "2.0.0"

        updated_garden = upsert_garden(garden)

        # Not changed
        assert not updated_garden.has_upstream
        assert updated_garden.connection_type == "REMOTE"

        # Changed
        assert updated_garden.metadata == {"alt": "alt"}
        assert updated_garden.version == "2.0.0"

    def test_upsert_garden_update_system_values(self, bg_garden):
        """If the systems of a downstream garden are updated such that their names,
        namespaces, or versions are changed, the original systems are removed and
        replaced with the new systems when the garden is saved."""

        garden = create_garden(bg_garden)

        assert len(garden.systems) == 1

        garden.systems[0].version = "v2"

        updated_garden = upsert_garden(garden)

        # Not changed
        assert len(updated_garden.systems) == 1

        # Changed
        assert garden.systems[0].version == "v2"

    def test_downstream_garden_system_id_update(self, bg_garden, bg_system):
        """If the systems of a downstream garden are updated such that the names, namespaces
        and versions remain constant, but the IDs are different, the original systms
        are removed and replaced with the new systems when the garden is saved."""

        garden = create_garden(bg_garden)

        old_system_id = garden.systems[0].id

        bg_system.id = "111111111111111111111111"

        assert old_system_id is not bg_system.id

        garden.systems = [bg_system]

        updated_garden = upsert_garden(garden)

        assert len(updated_garden.systems) == 1
        assert updated_garden.systems[0].id is not old_system_id

    def test_downstream_garden_save_history(self, bg_garden):
        """Verifies that instance.status_info.history is updated to local
        plugin.status_history length and extra history removed"""

        config._CONFIG = {"garden": {"status_history": 3}}

        for _ in range(6):
            for connection in bg_garden.publishing_connections:
                if connection.api == "HTTP":
                    connection.status_info.history.append(
                        StatusHistory(
                            heartbeat=datetime(2025, 7, 1, 12, 30), status="PUBLISHING"
                        )
                    )
            for connection in bg_garden.receiving_connections:
                if connection.api == "HTTP":
                    connection.status_info.history.append(
                        StatusHistory(
                            heartbeat=datetime(2025, 7, 1, 12, 30), status="RECEIVING"
                        )
                    )

        for connection in bg_garden.publishing_connections:
            if connection.api == "HTTP":
                assert len(connection.status_info.history) > 3
        for connection in bg_garden.receiving_connections:
            if connection.api == "HTTP":
                assert len(connection.status_info.history) > 3

        garden = create_garden(bg_garden)

        for connection in garden.publishing_connections:
            if connection.api == "HTTP":
                assert len(connection.status_info.history) == 3
        for connection in garden.receiving_connections:
            if connection.api == "HTTP":
                assert len(connection.status_info.history) == 3

    def test_downstream_garden_system_save_history(self, bg_garden):
        """Verifies that instance.status_info.history is updated to local
        plugin.status_history length and extra history removed"""

        config._CONFIG = {"plugin": {"status_history": 3}}

        for system in bg_garden.systems:
            for instance in system.instances:
                for _ in range(6):
                    instance.status_info.history.append(
                        StatusHistory(
                            status="RUNNING", heartbeat=datetime(2025, 7, 1, 12, 30)
                        )
                    )

        for system in bg_garden.systems:
            for instance in system.instances:
                assert len(instance.status_info.history) > 3

        garden = create_garden(bg_garden)

        for system in garden.systems:
            for instance in system.instances:
                assert len(instance.status_info.history) == 3

    def test_garden_unresponsive_trigger_send_sync(self, monkeypatch, bg_garden):
        bg_garden.systems = []
        for connection in bg_garden.receiving_connections:
            connection.status = "UNRESPONSIVE"
        bg_garden.metadata = {"_unresponsive_timeout": 15}

        create_garden(bg_garden)

        sync_mock = Mock()
        monkeypatch.setattr(beer_garden.garden, "garden_sync", sync_mock)
        garden_unresponsive_trigger()

        assert sync_mock.assert_called_once

    def test_garden_unresponsive_trigger(self, bg_garden):
        bg_garden.systems = []
        for connection in bg_garden.receiving_connections:
            connection.status_info.heartbeat = datetime.now(timezone.utc) - timedelta(
                minutes=60
            )
        bg_garden.metadata = {"_unresponsive_timeout": 15}

        create_garden(bg_garden)

        garden_unresponsive_trigger()

        garden = get_garden(bg_garden.name)

        assert len(garden.receiving_connections) > 0
        for connection in garden.receiving_connections:
            assert connection.status == "UNRESPONSIVE"

    def test_garden_unresponsive_trigger_in_window(self, bg_garden):
        bg_garden.systems = []
        for connection in bg_garden.receiving_connections:
            connection.status_info.heartbeat = datetime.now(timezone.utc) - timedelta(
                minutes=10
            )

        bg_garden.metadata = {"_unresponsive_timeout": 15}

        create_garden(bg_garden)

        garden_unresponsive_trigger()

        garden = get_garden(bg_garden.name)

        assert len(garden.receiving_connections) > 0
        for connection in garden.receiving_connections:
            assert connection.status == "RECEIVING"

    def test_garden_unresponsive_trigger_downstream_metadata(self, bg_garden):
        bg_garden.systems = []
        for connection in bg_garden.receiving_connections:
            connection.status_info.heartbeat = datetime.now(timezone.utc) - timedelta(
                minutes=10
            )

        bg_garden.metadata["_unresponsive_timeout"] = 5

        create_garden(bg_garden)

        garden_unresponsive_trigger()

        garden = get_garden(bg_garden.name)

        assert len(garden.receiving_connections) > 0
        for connection in garden.receiving_connections:
            assert connection.status == "UNRESPONSIVE"

    def test_garden_unresponsive_trigger_missing_window(self, bg_garden):
        bg_garden.systems = []
        for connection in bg_garden.receiving_connections:
            connection.status_info.heartbeat = datetime.now(timezone.utc) - timedelta(
                minutes=10
            )

        bg_garden.metadata = {"_unresponsive_timeout": 15}

        create_garden(bg_garden)

        garden_unresponsive_trigger()

        garden = get_garden(bg_garden.name)

        assert len(garden.receiving_connections) > 0
        for connection in garden.receiving_connections:
            assert connection.status == "RECEIVING"

    def test_handle_event_downstream_delete_garden(self):
        grand_parent = create_garden(
            BrewtilsGarden(
                name="grand",
                connection_type="LOCAL",
            )
        )

        parent = create_garden(
            BrewtilsGarden(
                name="parent",
                connection_type="REMOTE",
                has_upstream=True,
                upstream=grand_parent.name,
            )
        )

        downstream = create_garden(
            BrewtilsGarden(
                name="child",
                connection_type="REMOTE",
                has_upstream=True,
                upstream=parent.name,
            )
        )

        event = Event(name=Events.GARDEN_SYNC.name, payload=parent, garden=parent.name)

        handle_event(event)

        with pytest.raises(DoesNotExist):
            get_garden(downstream.name)

    def test_get_local_garden(self, localgarden):
        """get_garden should return the correct garden when multiple gardens exist"""

        two_hop_1 = BrewtilsGarden(
            name="two_hop_1",
            connection_type="REMOTE",
            has_upstream=True,
            upstream="one_hop_1",
            systems=[
                BrewtilsSystem(
                    name="remotesystem",
                    version="1.2.3",
                    namespace="two_hop_1",
                    local=False,
                )
            ],
        )

        one_hop_1 = BrewtilsGarden(
            name="one_hop_1",
            connection_type="REMOTE",
            systems=[
                BrewtilsSystem(
                    name="remotesystem",
                    version="1.2.3",
                    namespace="one_hop_1",
                    local=False,
                )
            ],
            downstream=[two_hop_1],
        )

        two_hop_2 = BrewtilsGarden(
            name="two_hop_2",
            connection_type="REMOTE",
            has_upstream=True,
            upstream="one_hop_2",
            systems=[
                BrewtilsSystem(
                    name="remotesystem",
                    version="1.2.3",
                    namespace="two_hop_2",
                    local=False,
                )
            ],
        )

        one_hop_2 = BrewtilsGarden(
            name="one_hop_2",
            connection_type="REMOTE",
            systems=[
                BrewtilsSystem(
                    name="remotesystem",
                    version="1.2.3",
                    namespace="one_hop_2",
                    local=False,
                )
            ],
            downstream=[two_hop_2],
        )

        two_hop_3 = BrewtilsGarden(
            name="two_hop_3",
            connection_type="REMOTE",
            has_upstream=True,
            upstream="one_hop_3",
            systems=[
                BrewtilsSystem(
                    name="remotesystem",
                    version="1.2.3",
                    namespace="two_hop_3",
                    local=False,
                )
            ],
        )

        one_hop_3 = BrewtilsGarden(
            name="one_hop_3",
            connection_type="REMOTE",
            systems=[
                BrewtilsSystem(
                    name="remotesystem",
                    version="1.2.3",
                    namespace="one_hop_3",
                    local=False,
                )
            ],
            downstream=[two_hop_3],
        )

        upsert_garden(one_hop_1)
        upsert_garden(one_hop_2)
        upsert_garden(one_hop_3)

        local_garden_model = get_garden(localgarden.name)

        assert len(local_garden_model.downstream) == 3

        for downstream_garden in local_garden_model.downstream:
            if downstream_garden.name == "one_hop_1":
                assert len(downstream_garden.downstream) == 1
                assert downstream_garden.downstream[0].name == "two_hop_1"
            elif downstream_garden.name == "one_hop_2":
                assert len(downstream_garden.downstream) == 1
                assert downstream_garden.downstream[0].name == "two_hop_2"
            elif downstream_garden.name == "one_hop_3":
                assert len(downstream_garden.downstream) == 1
                assert downstream_garden.downstream[0].name == "two_hop_3"
