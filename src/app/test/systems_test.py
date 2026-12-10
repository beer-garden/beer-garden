# -*- coding: utf-8 -*-
import pytest
from brewtils.errors import ModelValidationError
from brewtils.models import Choices, Command, Garden, Instance, System
from bson import ObjectId

from beer_garden import config
from beer_garden.db.mongo.api import create
from beer_garden.systems import (
    clean_command,
    clean_parameter,
    clean_system,
    create_system,
    determine_latest,
    get_system,
    get_systems,
    update_system,
)


@pytest.fixture(autouse=True)
def setup_teardown():
    """Setup and teardown for each test to ensure a clean state."""
    yield create(Garden(name="default", connection_type="LOCAL"))


@pytest.fixture
def system():
    yield create_system(
        System(
            name="original",
            version="v0.0.1",
            namespace="beer_garden",
            garden_name="default",
            local=True,
            commands=[Command(name="original")],
        )
    )


@pytest.fixture
def system2():
    yield create_system(
        System(
            name="original",
            version="v0.0.2",
            namespace="beer_garden",
            garden_name="default",
            local=True,
            commands=[Command(name="original")],
        )
    )


@pytest.fixture
def system3():
    yield create_system(
        System(
            name="original",
            version="v0.0.0.dev0",
            namespace="beer_garden",
            garden_name="default",
            local=True,
            commands=[Command(name="original")],
            instances=[
                Instance(
                    name="instance1",
                    status="RUNNING",
                )
            ],
        )
    )


@pytest.fixture
def system4():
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
                    name="instance2",
                    status="RUNNING",
                )
            ],
        )
    )


@pytest.fixture
def system5():
    yield create_system(
        System(
            name="default",
            version="v0.0.1",
            namespace="beer_garden",
            garden_name="default",
            local=True,
            commands=[Command(name="default")],
            instances=[
                Instance(
                    name="instance1",
                    status="STOPPED",
                )
            ],
        )
    )


@pytest.fixture
def system6():
    yield create_system(
        System(
            name="default",
            version="2.0.1rc2-git",
            namespace="beer_garden",
            garden_name="default",
            local=True,
            commands=[Command(name="default")],
            instances=[
                Instance(
                    name="instance1",
                    status="STOPPED",
                )
            ],
        )
    )


class TestSystem:

    def test_disallow_command_updates(self, system):
        """System commands should not be allowed to update if the
        allow_command_updates config is set to False
        """
        config._CONFIG = {"plugin": {"allow_command_updates": False}}

        with pytest.raises(ModelValidationError):
            update_system(system=system, new_commands=[Command(name="changed_command")])

    def test_allow_command_updates(self, system):
        """System commands should be allowed to update if the
        allow_command_updates config is set to True
        """
        config._CONFIG = {"plugin": {"allow_command_updates": True}}
        updated_system = update_system(
            system=system, new_commands=[Command(name="changed_command")]
        )
        assert (
            updated_system.commands[0].name == "changed_command"
        ), "System command should be updated with the new command name"

    def test_get_systems(self, system, system2):
        systems = get_systems()

        assert len(systems) == 2

        system_1_found = False
        system_2_found = False
        for db_system in systems:
            if db_system.version == system.version:
                system_1_found = True
            elif db_system.version == system2.version:
                system_2_found = True

        assert system_1_found
        assert system_2_found

    def test_get_systems_filtered(self, system, system2):
        systems = get_systems(filter_latest=True)

        assert len(systems) == 1

        system_1_found = False
        system_2_found = False
        for db_system in systems:
            if db_system.version == system.version:
                system_1_found = True
            elif db_system.version == system2.version:
                system_2_found = True

        assert not system_1_found
        assert system_2_found

    def test_get_systems_running(self, system, system2, system3, system4):
        systems = get_systems(filter_running=True)

        assert len(systems) == 2
        system_1_found = False
        system_2_found = False
        system_3_found = False
        system_4_found = False
        for db_system in systems:
            if db_system.version == system.version:
                system_1_found = True
            elif db_system.version == system2.version:
                system_2_found = True
            elif db_system.version == system3.version:
                system_3_found = True
            elif db_system.version == system4.version:
                system_4_found = True

        assert not system_1_found
        assert not system_2_found
        assert system_3_found
        assert system_4_found

    def test_get_systems_running_and_filtered(
        self, system, system2, system3, system4, system5
    ):
        systems = get_systems(filter_latest=True, filter_running=True)

        assert len(systems) == 2
        system_1_found = False
        system_2_found = False
        system_3_found = False
        system_4_found = False
        system_5_found = False
        for db_system in systems:
            if db_system.name == system.name and db_system.version == system.version:
                system_1_found = True
            elif (
                db_system.name == system2.name and db_system.version == system2.version
            ):
                system_2_found = True
            elif (
                db_system.name == system3.name and db_system.version == system3.version
            ):
                system_3_found = True
            elif (
                db_system.name == system4.name and db_system.version == system4.version
            ):
                system_4_found = True
            elif (
                db_system.name == system5.name and db_system.version == system5.version
            ):
                system_5_found = True

        assert not system_1_found
        assert not system_2_found
        assert not system_3_found
        assert system_4_found
        assert system_5_found

    def test_get_systems_filtered_including_not_running(
        self, system, system2, system3, system4, system5
    ):
        systems = get_systems(filter_latest=True, filter_running=False)

        assert len(systems) == 2
        system_1_found = False
        system_2_found = False
        system_3_found = False
        system_4_found = False
        system_5_found = False
        for db_system in systems:
            if db_system.name == system.name and db_system.version == system.version:
                system_1_found = True
            elif (
                db_system.name == system2.name and db_system.version == system2.version
            ):
                system_2_found = True
            elif (
                db_system.name == system3.name and db_system.version == system3.version
            ):
                system_3_found = True
            elif (
                db_system.name == system4.name and db_system.version == system4.version
            ):
                system_4_found = True
            elif (
                db_system.name == system5.name and db_system.version == system5.version
            ):
                system_5_found = True

        assert not system_1_found
        assert system_2_found
        assert not system_3_found
        assert not system_4_found
        assert system_5_found

    def test_update_system_add_instances(self, system):

        assert len(get_system(system.id).instances) == 0

        instance_id_1 = str(ObjectId())
        instance_id_2 = str(ObjectId())
        update_system(
            system=system,
            add_instances=[
                Instance(id=instance_id_1, name="first_instance", status="INITIALIZING")
            ],
        )

        update_system(
            system=system,
            add_instances=[
                Instance(
                    id=instance_id_2, name="second_instance", status="INITIALIZING"
                )
            ],
        )

        updated_system = get_system(system.id)
        assert len(updated_system.instances) == 2

        for instance in updated_system.instances:
            if instance.name == "first_instance":
                assert instance.id == instance_id_1
            elif instance.name == "second_instance":
                assert instance.id == instance_id_2

    def test_determine_latest(self, system, system2, system3, system4, system5):
        """Choose latest from multiple versions"""
        assert (
            determine_latest([system, system2, system3, system4, system5]).version
            == system2.version
        )

    def test_determine_latest_mixed(self, system, system6):
        """Choose parseable version over invalid version"""
        assert determine_latest([system, system6]).version == system.version

    def test_determine_latest_legacy(self, system6):
        """Choose invalid version if no other options"""
        assert determine_latest([system6]).version == system6.version

    def test_determine_latest_no_systems(self):
        """Return none if no matching systems"""
        assert determine_latest([]) is None

    def test_clean_system_fail_max_instances(self, system):
        system.max_instances = 1
        system.instances.append(Instance(name="default1", status="RUNNING"))
        system.instances.append(Instance(name="default2", status="RUNNING"))
        with pytest.raises(ModelValidationError):
            clean_system(system)

    def test_clean_system_fail_duplicate_instance_names(self, system):
        system.max_instances = 2
        system.instances.append(Instance(name="default", status="RUNNING"))
        system.instances.append(Instance(name="default", status="RUNNING"))
        with pytest.raises(ModelValidationError):
            clean_system(system)

    def test_clean_system_fail_invalid_instance_name(self, system):
        system.max_instances = 2
        system.instances.append(Instance(name="default", status="BAD"))
        with pytest.raises(ModelValidationError):
            clean_system(system)

    def test_clean_system_set_max_instances(self, system):
        system.max_instances = None
        system.instances.append(Instance(name="default", status="RUNNING"))
        clean_system(system)

        assert system.max_instances == -1

    def test_clean_system_set_garden_name(self, system):
        config._CONFIG = {"garden": {"name": "somegarden"}}
        system.garden_name = None
        system.instances.append(Instance(name="default", status="RUNNING"))
        clean_system(system)

        assert system.garden_name == "somegarden"

    def test_clean_system_set_local(self, system):
        config._CONFIG = {"garden": {"name": "somegarden"}}
        system.garden_name = "somegarden"
        system.local = False
        system.instances.append(Instance(name="default", status="RUNNING"))
        clean_system(system)

        assert system.local is True

    def test_clean_command_fail_name(self, bg_command):
        bg_command.name = None

        with pytest.raises(ModelValidationError):
            clean_command(bg_command)

    def test_clean_command_fail_name_empty(self, bg_command):
        bg_command.name = ""

        with pytest.raises(ModelValidationError):
            clean_command(bg_command)

    def test_clean_command_set_command_type(self, bg_command):
        bg_command.command_type = None
        clean_command(bg_command)

        assert bg_command.command_type == "ACTION"

    def test_clean_command_fail_command_type(self, bg_command):
        bg_command.command_type = "INVALID"

        with pytest.raises(ModelValidationError):
            clean_command(bg_command)

    def test_clean_command_set_output_type(self, bg_command):
        bg_command.output_type = None
        clean_command(bg_command)

        assert bg_command.output_type == "STRING"

    def test_clean_command_fail_output_type(self, bg_command):
        bg_command.output_type = "INVALID"

        with pytest.raises(ModelValidationError):
            clean_command(bg_command)

    def test_clean_command_fail_duplicate_parameters(self, bg_command):
        bg_command.parameters.append(bg_command.parameters[0])

        with pytest.raises(ModelValidationError):
            clean_command(bg_command)

    def test_clean_parameter_set_type(self, bg_parameter):
        bg_parameter.type = None
        clean_parameter(bg_parameter)

        assert bg_parameter.type == "Any"

    def test_clean_parameter_fail_non_nullable_optional(self, bg_parameter):
        bg_parameter.nullable = False
        bg_parameter.optional = True
        bg_parameter.default = None

        with pytest.raises(ModelValidationError):
            clean_parameter(bg_parameter)

    def test_clean_parameter_fail_form_input_type(self, bg_parameter):
        bg_parameter.form_input_type = "INVALID"

        with pytest.raises(ModelValidationError):
            clean_parameter(bg_parameter)

    def test_clean_parameter_set_display_name(self, bg_parameter):
        bg_parameter.display_name = None
        clean_parameter(bg_parameter)

        assert bg_parameter.display_name == bg_parameter.key

    def test_clean_parameter_choices_fail_static(self, bg_parameter, bg_choices):
        bg_choices.type = "static"
        bg_choices.value = "str"
        bg_parameter.choices = bg_choices

        with pytest.raises(ModelValidationError):
            clean_parameter(bg_parameter)

    def test_clean_parameter_choices_fail_url(self, bg_parameter, bg_choices):
        bg_choices.type = "url"
        bg_choices.value = {"key": "value"}
        bg_parameter.choices = bg_choices

        with pytest.raises(ModelValidationError):
            clean_parameter(bg_parameter)

    def test_clean_parameter_choices_fail_command(self, bg_parameter, bg_choices):
        bg_choices.type = "command"
        bg_choices.value = ["list"]
        bg_parameter.choices = bg_choices

        with pytest.raises(ModelValidationError):
            clean_parameter(bg_parameter)

    def test_clean_parameter_choices_fail_command_missing_field(
        self, bg_parameter, bg_choices
    ):
        bg_choices.type = "command"
        bg_choices.value = {
            "command": "command",
            "system": "system",
            "missing_version": "version",
        }
        bg_parameter.choices = bg_choices

        with pytest.raises(ModelValidationError):
            clean_parameter(bg_parameter)

    def test_clean_parameter_choices_command_dict_details(
        self, bg_parameter, bg_choices
    ):
        bg_choices.type = "command"
        bg_choices.value = {
            "command": "get_choices",
            "system": "system",
            "version": "version",
        }
        bg_parameter.choices = bg_choices

        clean_parameter(bg_parameter)

        assert bg_parameter.choices.details["name"] == "get_choices"
        assert bg_parameter.choices.details["args"] == []

    def test_clean_parameter_choices_command_func_details(
        self, bg_parameter, bg_choices
    ):
        bg_choices.type = "command"
        bg_choices.value = "get_choices()"
        bg_parameter.choices = bg_choices

        clean_parameter(bg_parameter)

        assert bg_parameter.choices.details["name"] == "get_choices"
        assert bg_parameter.choices.details["args"] == []

    def test_clean_parameter_choices_fail_command_func_details(
        self, bg_parameter, bg_choices
    ):
        bg_choices.type = "command"
        bg_choices.value = "get_choices("
        bg_parameter.choices = bg_choices

        with pytest.raises(ModelValidationError):
            clean_parameter(bg_parameter)

    def test_clean_parameter_choices_command_url_details(
        self, bg_parameter, bg_choices
    ):
        bg_choices.type = "url"
        bg_choices.value = "https://test.com/p1.json"
        bg_parameter.choices = bg_choices

        clean_parameter(bg_parameter)

        assert bg_parameter.choices.details["address"] == "https://test.com/p1.json"
        assert bg_parameter.choices.details["args"] == []

    def test_clean_parameter_choices_fail_command_url_details(
        self, bg_parameter, bg_choices
    ):
        bg_choices.type = "url"
        bg_choices.value = ""
        bg_parameter.choices = bg_choices

        with pytest.raises(ModelValidationError):
            clean_parameter(bg_parameter)

    # @pytest.mark.parametrize(
    #     "value",
    #     [
    #         "foo${arg",
    #         "http://foo?arg=${val",
    #         {
    #             "command": "foo${arg",
    #             "system": "foo",
    #             "version": "1.0.0",
    #             "instance_name": "default",
    #         },
    #     ],
    # )
    # def test_clean_parameter_choices_clean_bad_parse(
    #     self, bg_parameter, bg_choices, value
    # ):
    #     bg_choices.value = value
    #     bg_parameter.choices = bg_choices

    #     with pytest.raises(ModelValidationError):
    #         clean_parameter(bg_parameter)

    # @pytest.mark.parametrize(
    #     "choice_obj",
    #     [
    #         Choices(type="static", value="SHOULD_BE_A_LIST"),
    #         Choices(type="url", value=[1, 2]),
    #         Choices(type="command", value=[1, 2]),
    #         Choices(type="command", value={"command": "foo"}),
    #     ],
    # )
    # def test_clean_parameter_choices_clean_value_types(self, bg_parameter, choice_obj):
    #     bg_parameter.choices = choice_obj

    #     with pytest.raises(ModelValidationError):
    #         clean_parameter(bg_parameter)

    def test_clean_parameter_choices_clean_with_details(self, bg_parameter):
        bg_parameter.choices = Choices(
            type="command", value="foo", details={"non": "empty"}
        )

        clean_parameter(bg_parameter)

        assert bg_parameter.choices.details == {"non": "empty"}
