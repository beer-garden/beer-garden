# -*- coding: utf-8 -*-
"""System Service

The system service is responible for:
* CRUD operations of `System` records
* Rescanning directory for Local Plugins
* Reloading Local Plugins
* Handling System Events
"""

import copy
import logging
from typing import List, Sequence

from brewtils.choices import parse as BrewtilsChoiceParse
from brewtils.errors import (
    BrewtilsException,
    ModelValidationError,
    PluginError,
    RequestPublishException,
)
from brewtils.models import (
    Command,
    Event,
    Events,
    Instance,
    Parameter,
    Subscriber,
    System,
)
from brewtils.schema_parser import SchemaParser
from brewtils.schemas import SystemSchema
from bson import ObjectId
from lark import ParseError
from lark.exceptions import LarkError
from packaging.version import InvalidVersion, parse

import beer_garden.config as config
import beer_garden.db.api as db
import beer_garden.local_plugins.manager as lpm
import beer_garden.queue.api as queue
from beer_garden.errors import NotFoundException, NotUniqueException
from beer_garden.events import publish, publish_event
from beer_garden.plugin import publish_stop
from beer_garden.topic import topic_add_subscriber, topic_remove_subscriber

REQUEST_FIELDS = set(SystemSchema.get_attribute_names())

logger = logging.getLogger(__name__)


def get_system(system_id: str) -> System:
    """Retrieve an individual System

    Args:
        system_id: The System ID

    Returns:
        The System

    """
    return db.query_unique(System, id=system_id)


async def get_system_async(system_id: str) -> System:
    """Retrieve an individual System

    Args:
        system_id: The System ID

    Returns:
        The System

    """
    system = await db.query_unique_async(System, id=system_id)
    return system


def _get_systems_filter(
    systems: list[System], filter_latest=False, filter_running=False
) -> list[System]:
    group_systems = {}

    for system in systems:
        system_key = f"{system.namespace}.{system.name}"
        if system_key not in group_systems:
            group_systems[system_key] = [system]
        else:
            group_systems[system_key].append(system)

    running_groups = {}
    running_systems = []
    latest_systems = []

    if filter_running:
        for group_key in group_systems:
            systems = group_systems[group_key]
            running_groups[group_key] = []
            for system in systems:
                # Only include systems with current namespace/name that have running instances
                # This allows filter latest to select only from pool of running systems
                if system.instances and any(
                    "RUNNING" == instance.status for instance in system.instances
                ):
                    running_groups[group_key].append(system)
                    running_systems.append(system)
            # If no running systems with current namespace/name then add them anyway
            # This allows filter latest to still return a system even if not running
            if not running_groups[group_key]:
                running_groups[group_key] = [system for system in systems]
        group_systems = running_groups

    if filter_latest:
        for group_key in group_systems:
            if len(group_systems[group_key]) == 1:
                latest_systems.append(group_systems[group_key][0])
            else:
                latest_systems.append(determine_latest(group_systems[group_key]))
    else:
        return running_systems

    return latest_systems


def get_systems(**kwargs) -> List[System]:
    """Search for Systems

    Keyword Args:
        Parameters to be passed to the DB query

    Returns:
        The list of Systems that matched the query

    """
    filter_latest = kwargs.pop("filter_latest", False)
    filter_running = kwargs.pop("filter_running", False)
    systems = db.query(System, **kwargs)

    if not (filter_latest or filter_running) or not systems:
        return systems

    return _get_systems_filter(
        systems, filter_latest=filter_latest, filter_running=filter_running
    )


async def get_systems_async(**kwargs) -> List[System]:
    """Search for Systems

    Keyword Args:
        Parameters to be passed to the DB query

    Returns:
        The list of Systems that matched the query

    """
    filter_latest = kwargs.pop("filter_latest", False)
    filter_running = kwargs.pop("filter_running", False)
    systems = await db.query_async(System, **kwargs)

    if not (filter_latest or filter_running) or not systems:
        return systems

    return _get_systems_filter(
        systems, filter_latest=filter_latest, filter_running=filter_running
    )


def determine_latest(systems):
    # type: (Iterable[System]) -> Optional[System]
    """Returns the system with the latest version from the provided list of Systems.
    Any version adhering to PEP440 is treated as "later" than a version that does
    not adhere to that standard.
    """
    versions = []
    legacy_versions = []
    system_versions_map = {}

    for system in systems:
        try:
            versions.append(parse(system.version))
            system_versions_map[str(parse(system.version))] = system
        except InvalidVersion:
            legacy_versions.append(system.version)
            system_versions_map[system.version] = system

    eligible_versions = versions if versions else legacy_versions

    if eligible_versions:
        latest_version = sorted(eligible_versions, reverse=True)[0]
        return system_versions_map.get(str(latest_version))
    else:
        return None


def clean_system(system: System) -> System:
    """Validate and Clean System Model

    Args:
        system: The System to clean

    Returns:
        The cleaned System
    """

    if system.max_instances is None:
        system.max_instances = -1

    if len(system.instances) > system.max_instances > -1:
        raise ModelValidationError(
            "Can not save System %s: Number of instances (%s) "
            "exceeds system limit (%s)"
            % (str(system), len(system.instances), system.max_instances)
        )

    if len(system.instances) != len(
        set(instance.name for instance in system.instances)
    ):
        raise ModelValidationError(
            "Can not save System %s: Duplicate instance names" % str(system)
        )

    for instance in system.instances:
        clean_instance(instance)

    for command in system.commands:
        clean_command(command)

    if system.garden_name is None and (system.local is True or system.local is None):
        system.garden_name = config.get("garden.name")

    if system.garden_name == config.get("garden.name"):
        system.local = True

    return system


def clean_command(command: Command) -> Command:
    if not command.name or command.name == "":
        raise ModelValidationError("Can not save a Command with an empty name")

    if command.command_type is None:
        command.command_type = "ACTION"

    if command.output_type is None:
        command.output_type = "STRING"

    if command.command_type not in Command.COMMAND_TYPES:
        raise ModelValidationError(
            f"Can not save Command {command}: Invalid command type"
            f" '{command.command_type}'"
        )

    if command.output_type not in Command.OUTPUT_TYPES:
        raise ModelValidationError(
            f"Can not save Command {command}: Invalid output type '{command.output_type}'"
        )

    if len(command.parameters) != len(
        set(parameter.key for parameter in command.parameters)
    ):
        raise ModelValidationError(
            f"Can not save Command {command}: Contains Parameters with duplicate keys"
        )

    for parameter in command.parameters:
        clean_parameter(parameter)

    return command


def clean_instance(instance: Instance) -> Instance:
    max_history = config.get("plugin.status_history", default=5)

    if instance.status_info and len(instance.status_info.history) > max_history:
        instance.status_info.history = instance.status_info.history[
            (max_history * -1) :
        ]

    if instance.status is None:
        instance.status = "INITIALIZING"

    if instance.id is None:
        instance.id = str(ObjectId())

    if instance.status not in Instance.INSTANCE_STATUSES:
        raise ModelValidationError(
            f"Can not save Instance {instance}: Invalid status '{instance.status}'"
        )

    return instance


def clean_parameter(parameter: Parameter) -> Parameter:
    if parameter.type is None:
        parameter.type = "Any"

    if not parameter.nullable and parameter.optional and parameter.default is None:
        raise ModelValidationError(
            f"Can not save Parameter {parameter}: For this Parameter nulls are not "
            "allowed, but the parameter is optional with no default defined."
        )

    if len(parameter.parameters) != len(
        set(parameter.key for parameter in parameter.parameters)
    ):
        raise ModelValidationError(
            f"Can not save Parameter {parameter}: Contains Parameters with duplicate"
            " keys"
        )

    if parameter.form_input_type:
        if parameter.form_input_type not in Parameter.FORM_INPUT_TYPES:
            raise ModelValidationError(
                f"Invalid parameter form_input_type '{parameter.form_input_type}'"
            )

    if parameter.display_name is None:
        parameter.display_name = parameter.key

    if parameter.choices:
        if parameter.choices.type == "static" and not isinstance(
            parameter.choices.value, (list, dict)
        ):
            raise ModelValidationError(
                f"Can not save choices '{parameter.choices}': type is 'static' "
                f"but the value is not a list or dictionary"
            )
        elif parameter.choices.type == "url" and not isinstance(
            parameter.choices.value, str
        ):
            raise ModelValidationError(
                f"Can not save choices '{parameter.choices}': type is 'url' but "
                f"the value is not a string"
            )
        elif parameter.choices.type == "command" and not isinstance(
            parameter.choices.value, (str, dict)
        ):
            raise ModelValidationError(
                f"Can not save choices '{parameter.choices}': type is 'command' "
                f"but the value is not a string or dict"
            )

        if parameter.choices.type == "command" and isinstance(
            parameter.choices.value, dict
        ):
            value_keys = parameter.choices.value.keys()
            for required_key in ("command", "system", "version"):
                if required_key not in value_keys:
                    raise ModelValidationError(
                        f"Can not save choices '{parameter.choices}': "
                        f"specifying value as a dictionary requires "
                        f"a '{required_key}' item"
                    )

        try:
            if parameter.choices.details == {}:
                if isinstance(parameter.choices.value, str):
                    parameter.choices.details = BrewtilsChoiceParse(
                        parameter.choices.value
                    )
                elif isinstance(parameter.choices.value, dict):
                    parameter.choices.details = BrewtilsChoiceParse(
                        parameter.choices.value["command"]
                    )
        except (LarkError, ParseError):
            raise ModelValidationError(
                f"Can not save choices '{parameter.choices}': Unable to parse"
            )

    return parameter


@publish_event(Events.SYSTEM_CREATED)
def create_system(system: System) -> System:
    """Create a new System

    Args:
        system: The System to create

    Returns:
        The created System

    """

    if system.local or system.namespace is None:
        system.garden_name = config.get("garden.name")

        if system.namespace is None:
            system.namespace = config.get("garden.name")

    clean_system(system)

    # Create in the database
    system = db.create(system)

    update_system_topics(system)

    # Also need to let the routing module know
    from beer_garden.router import add_routing_system

    add_routing_system(system=system)

    return system


@publish_event(Events.SYSTEM_UPDATED)
def update_system(
    system_id: str = None,
    system: System = None,
    commands: Sequence[Command] = None,
    new_commands: Sequence[Command] = None,
    instances: Sequence[Instance] = None,
    add_instances: Sequence[Instance] = None,
    description: str = None,
    display_name: str = None,
    icon_name: str = None,
    metadata: dict = None,
    template: str = None,
    groups: list = None,
    requires: list = None,
    requires_timeout: int = None,
) -> System:
    """Update an already existing System

    Args:
        system_id: The ID of the System to be updated
        system: The System to be updated
        new_commands: List of commands to overwrite existing commands
        add_instances: List of new instances that will be added to the current list
        description: Replacement description
        display_name: Replacement display_name
        icon_name: Replacement icon_name
        metadata: Dictionary that will be incorporated into current metadata
        template: Replacement template
        groups: List of group labels
        requires: List of system dependencies
        requires_timeout: Max time to wait for dependencies

    Returns:
        The updated System

    """
    system = system or db.query_unique(System, id=system_id)

    if commands is not None:
        for command in commands:
            clean_command(command)

        system.commands = commands

    if new_commands is not None:
        for command in new_commands:
            clean_command(command)

        if (
            system.commands
            and not config.get("plugin.allow_command_updates")
            and "dev" not in system.version
            and system.has_different_commands(new_commands)
        ):
            raise ModelValidationError(
                f"System {system} already exists with different commands"
            )

        system.commands = new_commands

    # If we set an attribute to None pymongo marks that attribute for deletion
    # That's why we explicitly test each of these
    if description is not None:
        system.description = description

    if display_name is not None:
        system.display_name

    if icon_name is not None:
        system.icon_name = icon_name

    if template is not None:
        system.template = template

    if groups is not None:
        system.groups = groups

    if requires is not None:
        system.requires = requires

    if requires_timeout is not None:
        system.requires_timeout = requires_timeout

    if metadata:
        metadata_update = copy.deepcopy(system.metadata)
        metadata_update.update(metadata)
        system.metadata = metadata_update

    if instances is not None:
        if -1 < system.max_instances < len(instances):
            raise ModelValidationError(
                f"Unable to add instance(s) to {system} - would exceed "
                f"the system instance limit of {system.max_instances}"
            )

        for instance in instances:
            if instance is None:
                raise ModelValidationError(
                    f"Unable to add Instance "
                    f"{SchemaParser.serialize_instance(instance, to_string=False)} "
                    f"to System {system}: Parses all instances as None"
                )
            clean_instance(instance)
        system.instances = instances

    if add_instances:
        if -1 < system.max_instances < len(system.instances) + len(add_instances):
            raise ModelValidationError(
                f"Unable to add instance(s) to {system} - would exceed "
                f"the system instance limit of {system.max_instances}"
            )

        instance_names = system.instance_names

        for instance in add_instances:
            if instance is None:
                raise ModelValidationError(
                    f"Unable to add Instance "
                    f"{SchemaParser.serialize_instance(instance, to_string=False)} "
                    f"to System {system}: Parses add instance as None"
                )

            clean_instance(instance)
            if instance.name in instance_names:
                raise ModelValidationError(
                    f"Unable to add Instance {instance} to System {system}: Duplicate "
                    "instance names"
                )

            system.instances.append(instance)

    system = db.update(system)

    if commands or add_instances:
        update_system_topics(system)

    # Also need to let the routing module know
    from beer_garden.router import add_routing_system

    add_routing_system(system=system)

    return system


def upsert_system(system: System) -> System:
    """Helper to create or update a system

    Args:
        system: The system to create or update

    Returns:
        The created / updated system
    """
    try:
        return create_system(system, _publish_error=False)
    except NotUniqueException:
        existing = db.query_unique(
            System, namespace=system.namespace, name=system.name, version=system.version
        )

        return update_system(
            system=existing,
            commands=system.commands,
            instances=system.instances,
            description=system.description,
            display_name=system.display_name,
            icon_name=system.icon_name,
            metadata=system.metadata,
        )


def reload_system(system_id: str = None, system: System = None) -> None:
    """Reload a local plugin System

    Args:
        system_id: The System ID
        system: The System

    Returns:
        None
    """
    system = system or db.query_unique(System, id=system_id)

    lpm.reload(system=system)

    return system


def update_system_topics(system: System):

    if system.local and len(system.instances) > 0:
        for command in system.commands:
            for instance in system.instances:
                if len(command.topics) > 0:
                    for topic in command.topics:
                        topic_add_subscriber(
                            subscriber=Subscriber(
                                garden=system.garden_name,
                                namespace=system.namespace,
                                system=system.name,
                                version=system.version,
                                instance=instance.name,
                                command=command.name,
                                subscriber_type="ANNOTATED",
                            ),
                            topic_name=topic,
                        )

                if not system.prefix_topic:
                    topic_generated = (
                        f"{system.garden_name}.{system.namespace}."
                        f"{system.name}.{system.version}."
                        f"{instance.name}.{command.name}"
                    )
                else:
                    topic_generated = f"{system.prefix_topic}.{command.name}"

                topic_add_subscriber(
                    subscriber=Subscriber(
                        garden=system.garden_name,
                        namespace=system.namespace,
                        system=system.name,
                        version=system.version,
                        instance=instance.name,
                        command=command.name,
                        subscriber_type="GENERATED",
                    ),
                    topic_name=topic_generated,
                )


@publish_event(Events.SYSTEM_REMOVED)
def remove_system(system_id: str = None, system: System = None) -> System:
    """Remove a system

    Args:
        system_id: The System ID
        system: The System

    Returns:
        The removed System

    """
    system = system or db.query_unique(System, id=system_id)

    if system.local and len(system.instances) > 0:
        for command in system.commands:
            for instance in system.instances:
                if len(command.topics) > 0:
                    for topic in command.topics:
                        topic_remove_subscriber(
                            Subscriber(
                                garden=system.garden_name,
                                system=system.name,
                                namespace=system.namespace,
                                version=system.version,
                                instance=instance.name,
                                command=command.name,
                                subscriber_type="ANNOTATED",
                            ),
                            topic_name=topic,
                        )

                if not system.prefix_topic:
                    topic_generated = (
                        f"{system.garden_name}.{system.namespace}."
                        f"{system.name}.{system.version}."
                        f"{instance.name}.{command.name}"
                    )
                else:
                    topic_generated = f"{system.prefix_topic}.{command.name}"

                topic_remove_subscriber(
                    Subscriber(
                        garden=system.garden_name,
                        system=system.name,
                        namespace=system.namespace,
                        version=system.version,
                        instance=instance.name,
                        command=command.name,
                        subscriber_type="GENERATED",
                    ),
                    topic_name=topic_generated,
                )

    db.delete(system)

    # Also need to let the routing module know
    from beer_garden.router import remove_routing_system

    remove_routing_system(system=system)

    return system


def purge_system(
    system_id: str = None, system: System = None, force: bool = False
) -> System:
    """Convenience method for *completely* removing a system

    This will:
    - Stop all instances of the system
    - Remove all message queues associated with the system
    - Remove the system from the database

    Args:
        system_id: The System ID
        system: The System

    Returns:
        The purged system

    """
    system = system or db.query_unique(System, id=system_id)

    if force and not system.local:
        return remove_system(system=system)

    for instance in system.instances:
        if lpm.has_instance_id(instance.id):
            try:
                lpm.remove(instance_id=instance.id)
            except Exception as ex:
                if not force:
                    raise PluginError(
                        f"Error attempting to stop {system}[{instance.name}]"
                    ) from ex

                logger.warning(
                    f"Error while stopping instance {system}[{instance.name}]. "
                    "Force flag was specified so system delete will continue. "
                    f"Underlying exception was: {ex}"
                )
        else:
            if instance.status not in ("STOPPED", "DEAD"):
                try:
                    # TODO - It would be nice to wait for the instance to stop
                    publish_stop(system, instance=instance)
                except Exception as ex:
                    if not force:
                        raise RequestPublishException(
                            "Error attempting to publish stop message for "
                            f"{system}[{instance.name}"
                        ) from ex

                    logger.warning(
                        "Error while publishing stop message for "
                        f"{system}[{instance.name}]. Force flag was specified so "
                        f"system delete will continue. Underlying exception was: {ex}"
                    )

        request_queue = ""
        try:
            request_queue = instance.queue_info.get("request", {}).get("name")
            if request_queue:
                queue.remove(request_queue, force_disconnect=force, clear_queue=True)
        except Exception as ex:
            if not force:
                raise PluginError(
                    f"Error attempting to remove request queue '{request_queue}' for "
                    f"{system}[{instance.name}]"
                ) from ex

            logger.warning(
                f"Error while removing request queue '{request_queue}' for "
                f"{system}[{instance.name}]. Force flag was specified so system delete "
                f"will continue. Underlying exception was: {ex}"
            )

        admin_queue = ""
        try:
            admin_queue = instance.queue_info.get("admin", {}).get("name")
            if admin_queue:
                queue.remove(admin_queue, force_disconnect=force, clear_queue=False)
        except Exception as ex:
            if not force:
                raise PluginError(
                    f"Error attempting to remove admin queue '{admin_queue}' for "
                    f"{system}[{instance.name}]"
                ) from ex

            logger.warning(
                f"Error while removing admin queue '{admin_queue}' for "
                f"{system}[{instance.name}]. Force flag was specified so system delete "
                f"will continue. Underlying exception was: {ex}"
            )

    # Finally, actually delete the system
    return remove_system(system=system)


def get_instance(
    instance_id: str = None,
    system_id: str = None,
    instance_name: str = None,
    instance: Instance = None,
    **_,
) -> Instance:
    """Retrieve an individual Instance

    Args:
        instance_id: The Instance ID
        system_id: The System ID
        instance_name: The Instance name
        instance: The Instance

    Returns:
        The Instance

    """
    if instance:
        return instance

    if system_id and instance_name:
        system = db.query_unique(System, raise_missing=True, id=system_id)

        try:
            return system.get_instance_by_name(instance_name, raise_missing=True)
        except BrewtilsException:
            raise NotFoundException(
                f"System {system} does not have an instance with name '{instance_name}'"
            ) from None

    elif instance_id:
        system = db.query_unique(
            System, raise_missing=True, raw_query={"instances.id": instance_id}
        )

        try:
            return system.get_instance_by_id(instance_id, raise_missing=True)
        except BrewtilsException:
            raise NotFoundException(
                f"System {system} does not have an instance with id '{instance_id}'"
            ) from None

    raise NotFoundException()


def remove_instance(
    *_, system: System = None, instance: Instance = None, **__
) -> Instance:
    """Removes an Instance

    Args:
        system: The System
        instance: The Instance

    Returns:
        The deleted Instance
    """
    system = db.modify(system, **{"$pull": {"instances": instance}})

    update_system_topics(system)

    return instance


def check_dead_runners() -> None:
    runners = lpm.runners()
    for runner in runners:
        if runner.dead:
            system = db.query_unique(
                System,
                raw_query={"metadata.runner_id": runner.id, "status": {"$ne": "ERROR"}},
            )
            if system:
                for instance in system.instances:
                    if instance.metadata.get("runner_id", None) == runner.id:
                        instance.status = "ERROR"
                        instance.status_info.set_status_heartbeat(
                            instance.status,
                            max_history=config.get("plugin.status_history"),
                        )

                system = db.update(
                    system,
                )
                publish(
                    Event(
                        name=Events.SYSTEM_UPDATED.name,
                        payload=system,
                        payload_type="System",
                    )
                )


def handle_event(event: Event) -> None:
    """Handle SYSTEM events

    When creating or updating a system, make sure to mark as non-local first.

    It's possible that we see SYSTEM_UPDATED events for systems that we don't currently
    know about. This will happen if a new system is created on the child while the child
    is operating in standalone mode. To handle that, just create the system.

    Args:
        event: The event to handle
    """
    if event.garden != config.get("garden.name"):
        if event.name in (Events.SYSTEM_CREATED.name, Events.SYSTEM_UPDATED.name):
            # Skip non local events that would override Local plugins
            if (
                db.count(
                    System,
                    namespace=event.payload.namespace,
                    name=event.payload.name,
                    version=event.payload.version,
                    local=True,
                )
                < 1
            ):
                event.payload.local = False

                clean_system(event.payload)

                # Update if the ID matches
                if db.count(System, id=event.payload.id) > 0:
                    db.update(event.payload)
                # Find and update if payload was missing ID
                elif (
                    db.count(
                        System,
                        namespace=event.payload.namespace,
                        name=event.payload.name,
                        version=event.payload.version,
                    )
                    > 0
                ):
                    event.payload.id = db.query_unique(
                        System,
                        namespace=event.payload.namespace,
                        name=event.payload.name,
                        version=event.payload.version,
                    ).id
                    db.update(event.payload)
                # Create object
                else:
                    db.create(event.payload)

        elif event.name == Events.SYSTEM_REMOVED.name:
            db.delete(event.payload)
