# -*- coding: utf-8 -*-
"""Request Service

The request service is responsible for:

* Validating requests
* Request completion notification
"""

import base64
import datetime
import gzip
import json
import logging
import re
import sys
import threading
import time
from asyncio import Future
from builtins import str
from copy import deepcopy
from typing import Dict, Sequence, Union

import urllib3
from brewtils.choices import parse
from brewtils.errors import (
    ConflictError,
    ModelValidationError,
    RequestPublishException,
    RequestStatusTransitionError,
)
from brewtils.models import (
    Choices,
    Event,
    Events,
    Operation,
    Request,
    RequestTemplate,
    System,
)
from brewtils.pika import PERSISTENT_DELIVERY_MODE
from pymongo.errors import BulkWriteError, DocumentTooLarge, WriteError
from requests import Session

import beer_garden.config as config
import beer_garden.db.api as db
import beer_garden.queue.api as queue
from beer_garden.errors import NotFoundException, NotUniqueException, ShutdownError
from beer_garden.events import publish, publish_event, publish_event_async
from beer_garden.gridfs import (
    create_gridfs,
    create_gridfs_async,
    create_raw_file,
    create_raw_file_async,
    delete_gridfs_request,
    exists_gridfs,
    exists_gridfs_async,
    read_gridfs,
    update_associated_gridfs,
    update_associated_gridfs_async,
    update_associated_raw_file,
    update_associated_raw_file_async,
)
from beer_garden.metrics import request_completed, request_created, request_started

logger = logging.getLogger(__name__)

request_map: Dict[str, threading.Event] = {}


class RequestValidator(object):
    """Class responsible for validating Requests"""

    _instance = None

    def __init__(self, validator_config):
        self.logger = logging.getLogger(__name__)

        self._command_timeout = config.get(
            "dynamic_choices.command.timeout", validator_config
        )

        self._session = Session()
        if not config.get("dynamic_choices.url.ca_verify", validator_config):
            urllib3.disable_warnings()
            self._session.verify = False
        elif config.get("dynamic_choices.url.ca_cert", validator_config):
            self._session.verify = config.get(
                "dynamic_choices.url.ca_cert", validator_config
            )

    @classmethod
    def instance(cls):
        if not cls._instance:
            cls._instance = cls(config.get("request_validation"))
        return cls._instance

    def validate_request(self, request, choice_validation_enabled: bool = True):
        """Validation to be called before you save a request from a user

        :param request: The request to validate
        :param choice_validation_enabled: Whether choice validation is enabled
        """
        self.logger.debug("Validating request")

        system = self.get_and_validate_system(request)
        command = self.get_and_validate_command_for_system(request, system)
        request.parameters = self.get_and_validate_parameters(
            request, command, choice_validation_enabled=choice_validation_enabled
        )

        self.validate_parent_status(request)

        return request

    def validate_parent_status(self, request):
        """Ensure that a Request's parent request hasn't already completed.

        :param request: The request to validate
        :raises ConflictError: The parent request has already completed
        """

        # Pub/Sub Requests can be generated after Parent Request is completed
        if request.metadata is not None and "_topic" in request.metadata:
            return

        if request.parent_id is not None:
            if (
                db.count(
                    Request, id=request.parent_id, status__in=Request.COMPLETED_STATUSES
                )
                > 0
            ):
                raise ConflictError("Parent request has already completed")

    def get_and_validate_system(self, request):
        """Ensure there is a system in the DB that corresponds to this Request.

        :param request: The request to validate
        :return: The system corresponding to this Request
        :raises ModelValidationError: There is no system that corresponds to this Request
        """
        system = db.query_unique(
            System,
            namespace=request.namespace,
            name=request.system,
            version=request.system_version,
        )
        if system is None:
            raise ModelValidationError(
                "Could not find System named '%s' matching version '%s'"
                % (request.system, request.system_version)
            )

        if request.instance_name not in system.instance_names:
            raise ModelValidationError(
                "Could not find instance with name '%s' in system '%s'"
                % (request.instance_name, system.name)
            )

        self.logger.debug(
            "Found System %s-%s" % (request.system, request.instance_name)
        )
        return system

    def get_and_validate_command_for_system(self, request, system=None):
        """Ensure the System has a command with a name that matches this request.

        :param request: The request to validate
        :param system: Specifies a System to use. If None a system lookup will be attempted.
        :return: The database command
        :raises ValidationError: if the request or command is invalid
        """
        self.logger.debug("Getting and Validating Command for System")
        if system is None:
            self.logger.debug("No System was passed in")
            system = self.get_and_validate_system(request)

        if request.command is None:
            raise ModelValidationError(
                "Could not validate command because it was None."
            )

        self.logger.debug(
            "Looking through Command Names to find the Command Specified."
        )
        command_names = []
        for command in system.commands:
            if command.name == request.command:
                self.logger.debug("Found Command with name: %s" % request.command)

                if request.command_type is None:
                    request.command_type = command.command_type
                elif request.command_type not in Request.COMMAND_TYPES:
                    raise ModelValidationError(
                        "Command Type for Request was %s but the command specified "
                        "the type as %s" % (request.command_type, command.command_type)
                    )

                if request.output_type is None:
                    request.output_type = command.output_type
                elif command.output_type != request.output_type:
                    raise ModelValidationError(
                        "Output Type for Request was %s but the command specified "
                        "the type as %s" % (request.output_type, command.output_type)
                    )
                request.hidden = command.hidden

                return command

            command_names.append(command.name)

        raise ModelValidationError(
            "No Command with name: %s could be found. Valid Commands for %s are: %s"
            % (request.command, system.name, command_names)
        )

    def get_and_validate_parameters(
        self,
        request,
        command=None,
        command_parameters=None,
        request_parameters=None,
        choice_validation_enabled=True,
    ):
        """Validates all request parameters

        Note: It is significant that we build the parameters as a separate object and
        then assign it. This is significant because when you are setting a value to
        None, pymongo interprets this as "mark the item for deletion" meaning that
        when you save that attribute, it will actually get deleted. Sounds weird right?
        Well at least you didn't have to troubleshoot it.

        :param request: The Request to validate
        :param command: The the Command for this request. Will attempt to discover if None.
        :param command_parameters:  The command parameters.
        :param request_parameters: The request parameters.
        :param choice_validation_enabled: Whether choice validation is enabled
        :return: The updated Parameters, ready to be saved to the database
        """
        self.logger.debug("Updating and Validating Parameters")

        if command is None:
            self.logger.debug("No Command Provided.")
            command = self.get_and_validate_command_for_system(request)

        if command_parameters is None:
            command_parameters = command.parameters or []

        if request_parameters is None:
            request_parameters = request.parameters or {}

        if not command.allow_any_kwargs:
            self._validate_no_extra_request_parameter_keys(
                request_parameters, command_parameters
            )

        parameters_to_save = {}
        for command_parameter in command_parameters:
            self._validate_required_parameter_is_included_in_request(
                request, command_parameter, request_parameters
            )
            extracted_value = self._extract_parameter_value_from_request(
                request,
                command_parameter,
                request_parameters,
                command,
                choice_validation_enabled,
            )
            if choice_validation_enabled:
                self._validate_value_in_choices(
                    request, extracted_value, command_parameter
                )
            self._validate_maximum(extracted_value, command_parameter)
            self._validate_minimum(extracted_value, command_parameter)
            self._validate_regex(extracted_value, command_parameter)
            parameters_to_save[command_parameter.key] = extracted_value

        if command.allow_any_kwargs:
            for request_parameter_key in request_parameters:
                if request_parameter_key not in parameters_to_save:
                    parameters_to_save[request_parameter_key] = request_parameters[
                        request_parameter_key
                    ]

        self.logger.debug("Successfully Updated and Validated Parameters.")
        self.logger.debug("Parameters: %s", parameters_to_save)
        return parameters_to_save

    def _validate_value_in_choices(self, request, value, command_parameter):
        """Validate that the value(s) are valid according to the choice constraints"""
        if (
            value is not None
            and not command_parameter.optional
            and command_parameter.choices
            and command_parameter.choices.strict
        ):
            choices = command_parameter.choices

            def map_param_values(kv_pair_list):
                param_map = {}
                for param_name, param_ref in kv_pair_list:
                    if param_ref == "instance_name":
                        param_map[param_name] = request.instance_name
                    else:
                        param_map[param_name] = request.parameters[param_ref]

                return param_map

            if choices.type == "static":
                if isinstance(choices.value, list):
                    raw_allowed = choices.value
                elif isinstance(choices.value, dict):
                    key = choices.details.get("key_reference")
                    if key is None:
                        raise ModelValidationError(
                            "Unable to validate choices for parameter '%s' - Choices"
                            " with a dictionary value must specify a key_reference"
                            % command_parameter.key
                        )

                    if key == "instance_name":
                        key_reference_value = request.instance_name
                    else:
                        # pymongo stores None keys as 'null', use instead of None
                        key_reference_value = request.parameters.get(key) or "null"

                    raw_allowed = choices.value.get(key_reference_value)
                    if raw_allowed is None:
                        raise ModelValidationError(
                            "Unable to validate choices for parameter '%s' - Choices"
                            " dictionary doesn't contain an entry with key '%s'"
                            % (command_parameter.key, key_reference_value)
                        )
                else:
                    raise ModelValidationError(
                        "Unable to validate choices for parameter '%s' - Choices value"
                        " must be a list or dictionary " % command_parameter.key
                    )
            elif choices.type == "url":
                parsed_value = parse(choices.value, parse_as="url")
                query_params = map_param_values(parsed_value["args"])

                raw_allowed = json.loads(
                    self._session.get(parsed_value["address"], params=query_params).text
                )
            elif choices.type == "command":
                if isinstance(choices.value, str):
                    parsed_value = parse(choices.value, parse_as="func")

                    choices_request = Request(
                        system=request.system,
                        system_version=request.system_version,
                        instance_name=request.instance_name,
                        namespace=request.namespace,
                        command=parsed_value["name"],
                        parameters=map_param_values(parsed_value["args"]),
                    )
                elif isinstance(choices.value, dict):
                    parsed_value = parse(choices.value["command"], parse_as="func")
                    choices_request = Request(
                        system=choices.value.get("system"),
                        system_version=choices.value.get("version"),
                        namespace=choices.value.get(
                            "namespace", config.get("garden.name")
                        ),
                        instance_name=choices.value.get("instance_name", "default"),
                        command=parsed_value["name"],
                        parameters=map_param_values(parsed_value["args"]),
                    )
                else:
                    raise ModelValidationError(
                        "Unable to validate choices for parameter '%s' - Choices value"
                        " must be a string or dictionary " % command_parameter.key
                    )

                try:
                    response = process_wait(choices_request, self._command_timeout)
                except TimeoutError:
                    raise ModelValidationError(
                        "Unable to validate choices for parameter '%s' - Choices "
                        "request took too long to complete" % command_parameter.key
                    )

                raw_allowed = json.loads(response.output)

                if isinstance(raw_allowed, list):
                    if len(raw_allowed) < 1:
                        raise ModelValidationError(
                            "Unable to validate choices for parameter '%s' - Result "
                            "of choices query was empty list" % command_parameter.key
                        )
                else:
                    raise ModelValidationError(
                        "Unable to validate choices for parameter '%s' - Result of "
                        " choices query must be a list" % command_parameter.key
                    )
            else:
                raise ModelValidationError(
                    "Unable to validate choices for parameter '%s' - No valid type "
                    "specified (valid types are %s)"
                    % (command_parameter.key, Choices.TYPES)
                )

            # At this point raw_allowed is a list, but that list can potentially contain
            # {"value": "", "text": ""} dicts. Need to collapse those to strings
            allowed_values = []
            for allowed in raw_allowed:
                if isinstance(allowed, dict):
                    allowed_values.append(allowed["value"])
                else:
                    allowed_values.append(allowed)

            if command_parameter.multi:
                for single_value in value:
                    if single_value not in allowed_values:
                        raise ModelValidationError(
                            "Value '%s' is not a valid choice for parameter with key "
                            "'%s'. Valid choices are: %s"
                            % (single_value, command_parameter.key, allowed_values)
                        )
            else:
                if value not in allowed_values:
                    raise ModelValidationError(
                        "Value '%s' is not a valid choice for parameter with key '%s'. "
                        "Valid choices are: %s"
                        % (value, command_parameter.key, allowed_values)
                    )

    def _validate_maximum(self, value, command_parameter):
        """Validate that the value(s) are below the specified maximum"""
        if value is not None and not command_parameter.optional:
            if command_parameter.maximum:
                if isinstance(value, Sequence):
                    if len(value) > command_parameter.maximum:
                        raise ModelValidationError(
                            "Length %s is greater than the maximum allowed length (%s) "
                            "for parameter %s"
                            % (
                                len(value),
                                command_parameter.maximum,
                                command_parameter.key,
                            )
                        )
                else:
                    if value > command_parameter.maximum:
                        raise ModelValidationError(
                            "Value %s is greater than the maximum allowed value (%s) "
                            "for parameter %s"
                            % (value, command_parameter.maximum, command_parameter.key)
                        )

    def _validate_minimum(self, value, command_parameter):
        """Validate that the value(s) are above the specified minimum"""
        if value is not None and not command_parameter.optional:
            if command_parameter.minimum:
                if isinstance(value, Sequence):
                    if len(value) < command_parameter.minimum:
                        raise ModelValidationError(
                            "Length %s is less than the minimum allowed length (%s) "
                            "for parameter %s"
                            % (
                                len(value),
                                command_parameter.minimum,
                                command_parameter.key,
                            )
                        )
                else:
                    if value < command_parameter.minimum:
                        raise ModelValidationError(
                            "Value %s is less than the minimum allowed value (%s) "
                            "for parameter %s"
                            % (value, command_parameter.minimum, command_parameter.key)
                        )

    def _validate_regex(self, value, command_parameter):
        """Validate that the value matches the regex"""
        if value is not None and not command_parameter.optional:
            if command_parameter.regex:
                if not re.match(command_parameter.regex, value):
                    raise ModelValidationError(
                        "Value %s does not match regular expression %s"
                        % (value, command_parameter.regex)
                    )

    def _extract_parameter_value_from_request(
        self,
        request,
        command_parameter,
        request_parameters,
        command,
        choice_validation_enabled,
    ):
        """Extracts the expected value based on the parameter in the database,
        uses the default and validates the type of the request parameter"""
        request_value = request_parameters.get(
            command_parameter.key, command_parameter.default
        )

        if request_value is None and command_parameter.nullable:
            return None

        if command_parameter.multi:
            request_values = request_value
            if not isinstance(request_values, list):
                raise ModelValidationError(
                    "%s was specified as a list, but was not provided as such"
                    % command_parameter.key
                )

            value_to_return = []
            for value in request_values:
                value_to_return.append(
                    self._validate_parameter_based_on_type(
                        value,
                        command_parameter,
                        command,
                        request,
                        choice_validation_enabled,
                    )
                )
        else:
            value_to_return = self._validate_parameter_based_on_type(
                request_value,
                command_parameter,
                command,
                request,
                choice_validation_enabled,
            )

        return value_to_return

    def _validate_required_parameter_is_included_in_request(
        self, request, command_parameter, request_parameters
    ):
        """If the parameter is required but was not provided in the request_parameters
        and does not have a default, then raise a ValidationError"""
        self.logger.debug(
            "Validating that Required Parameters are included in the request."
        )
        if not command_parameter.optional:
            if (
                command_parameter.key not in request_parameters
                and command_parameter.default is None
            ):
                raise ModelValidationError(
                    "Required key '%s' not provided in request. Parameters are: %s"
                    % (command_parameter.key, request.parameters)
                )

    def _validate_no_extra_request_parameter_keys(
        self, request_parameters, command_parameters
    ):
        """Validate that all the parameters passed in were valid keys. If there is a key
        specified that is not noted in the database, then a validation error is thrown
        """
        self.logger.debug("Validating Keys")
        valid_keys = [cp.key for cp in command_parameters]
        self.logger.debug("Valid Keys are : %s" % valid_keys)
        for key in request_parameters:
            if key not in valid_keys:
                raise ModelValidationError(
                    "Unknown key '%s' provided in the parameters. Valid Keys are: %s"
                    % (key, valid_keys)
                )

    def _validate_parameter_based_on_type(
        self, value, parameter, command, request, choice_validation_enabled
    ):
        """Validates the value passed in, ensures the type matches.
        Recursive calls for dictionaries which also have nested parameters"""

        try:
            if value is None and not parameter.nullable:
                raise ModelValidationError(
                    "There is no value for parameter '%s' "
                    "and this field is not nullable." % parameter.key
                )
            elif parameter.type.upper() == "STRING":
                if isinstance(value, str):
                    return value
                else:
                    raise TypeError("Invalid value for string (%s)" % value)
            elif parameter.type.upper() == "INTEGER":
                if int(value) != float(value):
                    raise TypeError("Invalid value for integer (%s)" % value)
                return int(value)
            elif parameter.type.upper() == "FLOAT":
                return float(value)
            elif parameter.type.upper() == "BOOLEAN":
                if value in [True, False]:
                    return value
                else:
                    raise TypeError("Invalid value for boolean (%s)" % value)
            elif parameter.type.upper() == "DICTIONARY":
                dict_value = dict(value)
                if parameter.parameters:
                    self.logger.debug("Found Nested Parameters.")
                    return self.get_and_validate_parameters(
                        request,
                        command,
                        parameter.parameters,
                        dict_value,
                        choice_validation_enabled=choice_validation_enabled,
                    )
                return dict_value
            elif parameter.type.upper() == "DATE":
                return int(value)
            elif parameter.type.upper() == "DATETIME":
                return int(value)
            elif parameter.type.upper() in ("ANY", "BASE64", "BYTES"):
                return value
            else:
                raise ModelValidationError(
                    "Unknown type for parameter. Please contact a system administrator."
                )
        except TypeError as ex:
            self.logger.exception(ex)
            raise ModelValidationError(
                "Value for key: %s is not the correct type. Should be: %s"
                % (parameter.key, parameter.type)
            )
        except ValueError as ex:
            self.logger.exception(ex)
            raise ModelValidationError(
                "Value for key: %s is not the correct type. Should be: %s"
                % (parameter.key, parameter.type)
            )


def get_request_children(request, max_depth=1, **kwargs) -> Request:

    request.children = db.query(Request, raw_query={"parent_id": request.id}, **kwargs)

    if max_depth != 0:
        if request.children:
            for child in request.children:
                child = load_request_parameter_and_output(child, **kwargs)
                child = get_request_children(child, max_depth=(max_depth - 1), **kwargs)
    return request


async def get_request_children_async(request, max_depth=1, **kwargs) -> Request:

    request.children = await db.query_async(
        Request, raw_query={"parent_id": request.id}, **kwargs
    )

    if max_depth != 0:
        if request.children:
            for child in request.children:
                child = await load_request_parameter_and_output_async(child, **kwargs)
                child = await get_request_children_async(
                    child, max_depth=(max_depth - 1), **kwargs
                )
    return request


def get_request_parent(request, max_depth=1, **kwargs) -> Request:

    if request.parent_id and request.parent is None:
        request.parent = db.query_unique(Request, id=request.parent_id, **kwargs)

    if request.parent:
        request.parent = load_request_parameter_and_output(request.parent, **kwargs)

    if max_depth != 0 and request.parent:
        request.parent = get_request_parent(
            request.parent, max_depth=(max_depth - 1), **kwargs
        )

    return request


async def get_request_parent_async(request, max_depth=1, **kwargs) -> Request:

    if request.parent_id and request.parent is None:
        request.parent = await db.query_unique_async(
            Request, id=request.parent_id, **kwargs
        )

    if request.parent:
        request.parent = await load_request_parameter_and_output_async(
            request.parent, **kwargs
        )

    if max_depth != 0 and request.parent:
        request.parent = await get_request_parent_async(
            request.parent, max_depth=(max_depth - 1), **kwargs
        )

    return request


def get_request(
    request_id: str = None,
    request: Request = None,
    parent_depth=1,
    children_depth=1,
    **kwargs,
) -> Request:
    """Retrieve an individual Request

    Args:
        request_id: The Request ID
        request: The Request
        parent_depth: Recursive depth of query parent Requests, -1 is all
        children_depth: Recursive depth of query children Requests, -1 is all

    Returns:
        The Request

    """

    if (
        parent_depth != 0
        and "include_fields" in kwargs
        and "parent_id" not in kwargs["include_fields"]
    ):
        kwargs["include_fields"].append("parent_id")

    request = request or db.query_unique(
        Request, id=request_id, raise_missing=True, **kwargs
    )
    request = load_request_parameter_and_output(request, **kwargs)

    if children_depth != 0:
        get_request_children(request, max_depth=(children_depth - 1), **kwargs)

    if parent_depth != 0:
        get_request_parent(request, max_depth=(parent_depth - 1), **kwargs)

    return request


async def get_request_async(
    request_id: str = None,
    request: Request = None,
    parent_depth=1,
    children_depth=1,
    **kwargs,
) -> Request:
    """Retrieve an individual Request

    Args:
        request_id: The Request ID
        request: The Request
        parent_depth: Recursive depth of query parent Requests, -1 is all
        children_depth: Recursive depth of query children Requests, -1 is all

    Returns:
        The Request

    """
    if (
        parent_depth != 0
        and "include_fields" in kwargs
        and "parent_id" not in kwargs["include_fields"]
    ):
        kwargs["include_fields"].append("parent_id")

    request = request or await db.query_unique_async(
        Request, id=request_id, raise_missing=True, **kwargs
    )
    request = await load_request_parameter_and_output_async(request, **kwargs)

    if children_depth != 0:
        request = await get_request_children_async(
            request, max_depth=(children_depth - 1), **kwargs
        )

    if parent_depth != 0:
        request = await get_request_parent_async(
            request, max_depth=(parent_depth - 1), **kwargs
        )

    return request


def get_requests(**kwargs) -> list[Request]:
    """Search for Requests

    Args:
        kwargs: Parameters to be passed to the DB query

    Returns:
        The list of Requests that matched the query

    """
    requests = db.query(Request, **kwargs)
    for request in requests:
        request = load_request_parameter_and_output(request, **kwargs)

    return requests


async def get_requests_async(**kwargs) -> list[Request]:
    """Search for Requests

    Args:
        kwargs: Parameters to be passed to the DB query

    Returns:
        The list of Requests that matched the query

    """

    requests = await db.query_async(Request, **kwargs)
    for request in requests:
        request = await load_request_parameter_and_output_async(request, **kwargs)

    return requests


def determine_latest_system_version(request: Request) -> Request:
    from beer_garden.systems import determine_latest

    if request.system_version and request.system_version.lower() != "latest":
        return request

    raw_query = {"name": request.system}

    if request.instance_name:
        raw_query["instances.name"] = request.instance_name

    if request.namespace:
        raw_query["namespace"] = request.namespace
    else:
        raw_query["namespace"] = config.get("garden.name")

    systems = db.query(
        System,
        raw_query=raw_query,
    )

    if systems:
        running = []
        not_running = []

        for system in systems:
            if system.instances and any(
                "RUNNING" == instance.status for instance in system.instances
            ):
                running.append(system)
            else:
                not_running.append(system)

        eligible_versions = running if running else not_running

        latest_system_found = determine_latest(eligible_versions)
        if latest_system_found:
            request.system_version = latest_system_found.version

    return request


def delete_requests(**kwargs) -> dict:
    """Delete Requests

    Args:
        kwargs: Parameters to be passed to the DB query

    Returns:
        The kwargs used to match Requests

    """
    requests = db.query(Request, filter_params=kwargs)

    for request in requests:
        delete_request(request)

    logger.info(f"Deleted {len(requests)} requests")
    return kwargs


@publish_event(Events.REQUEST_DELETED)
def delete_request(
    request: Request = None, request_id: str = None, force_delete: bool = False
) -> Request:
    if request is None:
        request = db.query_unique(Request, id=request_id)

    # Delete All Children
    if request.children is None or len(request.children) == 0:
        request = get_request_children(request, max_depth=-1)

    if request.children:
        for child in request.children:
            if force_delete or child.status in Request.COMPLETED_STATUSES:
                delete_request(request=child)
            else:
                # Remove association so request can finish
                child.has_parent = False
                child.parent_id = None
                child.parent = None
                db.update(child)

    # Delete all FS Chunks
    delete_gridfs_request(request)

    # Delete Request
    db.delete(request)

    return request


def _publish_request(request: Request, is_admin: bool, priority: int) -> None:
    """Publish a Request"""
    queue.put(
        request,
        is_admin=is_admin,
        priority=priority,
        confirm=True,
        mandatory=True,
        delivery_mode=PERSISTENT_DELIVERY_MODE,
    )


def _validate_request(
    request: Request, choice_validation_enabled: bool = None
) -> Request:
    """Validates a Request"""
    migrate_parent_id(request)
    if choice_validation_enabled is None:
        choice_validation_enabled = request.parent_id is None
    return RequestValidator.instance().validate_request(
        request, choice_validation_enabled=choice_validation_enabled
    )


def _is_local_request(request: Request) -> bool:

    if request.target_garden:
        if request.target_garden == config.get("garden.name"):
            return True
        return False

    system = db.query_unique(
        System,
        namespace=request.namespace,
        name=request.system,
        version=request.system_version,
    )

    if system is None:
        # Can't find target system, treat as local request
        return True

    return system.local


async def _is_local_request_async(request: Request) -> bool:

    if request.target_garden:
        if request.target_garden == config.get("garden.name"):
            return True
        return False

    system = await db.query_unique_async(
        System,
        namespace=request.namespace,
        name=request.system,
        version=request.system_version,
    )

    if system is None:
        # Can't find target system, treat as local request
        return True

    return system.local


def process_request(
    new_request: Union[Request, RequestTemplate],
    wait_event: Union[Future, threading.Event] = None,
    is_admin: bool = False,
    priority: int = 0,
    choice_validation_enabled: bool = None,
) -> Request:
    """Validates and publishes a Request.

    Args:
        new_request: The Request
        wait_event: Event that will be added to the local event_map. Event will be set
        when the request completes.
        is_admin: Flag indicating this request should be published on the admin queue
        priority: Number between 0 and 1, inclusive. High numbers equal higher priority
        choice_validation_enabled: Whether choice validation is enabled

    Returns:
        The processed Request

    """

    if isinstance(new_request, Request):
        request = new_request
    elif isinstance(new_request, RequestTemplate):
        request = Request.from_template(new_request)
    else:
        raise TypeError(
            f"new_request type is {type(new_request)}, expected "
            "brewtils.models.Request or brewtils.models.RequestTemplate,"
        )

    # Check if Latest system version is utilized
    request = determine_latest_system_version(request)

    # Validation is only required for non Admin commands because Admin commands
    # are hard coded to map Plugin functions
    if not is_admin:
        try:
            request = _validate_request(request, choice_validation_enabled)
        except ModelValidationError:
            invalid_request(request)
            raise

    if request.command_type == "EPHEMERAL":
        logger.debug(f"Publishing {request!r}")
    else:
        # Save after validation since validate can modify the request

        request = create_request(request)

        logger.debug(f"Publishing {request!r}")

        if wait_event:
            request_map[request.id] = wait_event

    try:
        _publish_request(request, is_admin=is_admin, priority=priority)
    except Exception as ex:
        # An error publishing means this request will never complete, so remove it
        if not request.command_type == "EPHEMERAL":
            delete_request(request)

            if wait_event:
                request_map.pop(request.id, None)
                if type(wait_event) is Future:
                    wait_event.set_exception(
                        RequestPublishException(
                            f"Error while publishing {request!r} to message broker"
                        )
                    )
                else:
                    wait_event.set()

        raise RequestPublishException(
            f"Error while publishing {request!r} to message broker"
        ) from ex

    # Metrics
    request_created(request)

    return request


@publish_event(Events.REQUEST_CREATED)
def create_request(request: Request) -> Request:
    """Create a database entry (mongo Document based Request object) from a brewtils
    Request model object. Some transformations happen on a copy of the supplied Request
    prior to saving it to the database. The returned Request object is derived from this
    transformed copy, while the input Request object remains unmodified.

    Args:
        request: The brewtils Request object from which a database entry will be created

    Returns:
        Request: A brewtils Request model based on the newly created database entry.
            The parameters of the returned object may have been modified from the
            during processing of files in "bytes" type parameters.
    """
    # TODO: This deepcopy could be very memory intensive if the request contains large
    # file parameters. This should be revisited to see if there is a way to persist
    # remote requests locally without the base64 encoded data while avoiding this copy.
    request = deepcopy(request)

    if hasattr(request.metadata, "_topic") and request.source_garden == config.get(
        "garden.name"
    ):
        event_request = deepcopy(request)
        topic = request.metadata.pop("_topic")
        propagate = request.metadata.pop("_propagate", False)
        publish(
            Event(
                name=Events.REQUEST_TOPIC_PUBLISH.name,
                metadata={
                    "topic": topic,
                    "propagate": propagate,
                },
                payload=event_request,
                payload_type="Request",
            )
        )

    return save_request(request)


REQUEST_MAX_PARAM_SIZE = 5 * 1_000_000


def _save_request_validation(request: Request, validation: bool = True) -> None:
    if validation:
        if request.status not in Request.STATUS_LIST:
            raise ModelValidationError(
                f"Can not save Request {request}: Invalid status '{request.status}'"
            )

        if (
            request.command_type is not None
            and request.command_type not in Request.COMMAND_TYPES
        ):
            raise ModelValidationError(
                f"Can not save Request {request}: Invalid command type"
                f" '{request.command_type}'"
            )

        if (
            request.output_type is not None
            and request.output_type not in Request.OUTPUT_TYPES
        ):
            raise ModelValidationError(
                f"Can not save Request {request}: Invalid output type '{request.output_type}'"
            )


def _save_request_existing_checks(
    request: Request, db_request: Request, validation: bool = True
) -> Request:
    if db_request.metadata:
        request.metadata = {**db_request.metadata, **request.metadata}

    if validation and request.status != db_request.status:
        if db_request.status in Request.COMPLETED_STATUSES:
            raise RequestStatusTransitionError(
                "Status for a request cannot be updated once it has been "
                f"completed. Current: {db_request.status}, "
                f"Requested: {request.status}"
            )

        if (
            db_request.status == "IN_PROGRESS"
            and request.status not in Request.COMPLETED_STATUSES
        ):
            raise RequestStatusTransitionError(
                "Request status can only transition from IN_PROGRESS to a "
                f"completed status. Requested: {request.status}, completed statuses "
                f"are {Request.COMPLETED_STATUSES}."
            )

    if (
        not request.target_garden or request.target_garden == config.get("garden.name")
    ) and (request.status != db_request.status):
        request.status_updated_at = datetime.datetime.now(tz=datetime.timezone.utc)

    return request


def _save_request_default_mappings(request: Request) -> Request:
    # Pre Serialize
    request.updated_at = datetime.datetime.now(tz=datetime.timezone.utc)

    # Handle Metadata
    if not request.metadata:
        request.metadata = {}

    if request.status is None:
        request.status = "CREATED"

    if request.hidden is None:
        request.hidden = False

    if request.status == "CREATED" and (
        not hasattr(request, "created_at") or request.created_at is None
    ):
        request.created_at = datetime.datetime.now(tz=datetime.timezone.utc)

    if request.status_updated_at is None:
        request.status_updated_at = datetime.datetime.now(tz=datetime.timezone.utc)

    status_key = f"{request.status}_{config.get('garden.name')}"
    if status_key not in request.metadata:
        request.metadata[status_key] = int(
            datetime.datetime.now(tz=datetime.timezone.utc).timestamp() * 1000
        )

    if not request.command_display_name:
        request.command_display_name = request.command

    if request.parent is not None and request.parent_id is None:
        request.parent_id = request.parent.id

    if request.target_garden is None and _is_local_request(request):
        request.target_garden = config.get("garden.name")

    if request.source_garden is None and _is_local_request(request):
        request.source_garden = config.get("garden.name")

    if request.has_parent is None:
        request.has_parent = False

    return request


def _save_request_parent_check(request: Request) -> Request:
    if request.has_parent or request.parent_id is not None:

        if request.parent_id is None:
            if request.parent is not None:
                request.parent_id = request.parent.id
            else:
                request.has_parent = False
        elif db.count(Request, id=request.parent_id) == 0:
            # Request is an Orphan, removing parent
            request.has_parent = False
            request.parent_id = None
        else:
            request.has_parent = True
    return request


async def _save_request_parent_check_async(request: Request) -> Request:
    if request.has_parent or request.parent_id is not None:

        if request.parent_id is None:
            if request.parent is not None:
                request.parent_id = request.parent.id
            else:
                request.has_parent = False
        else:
            parent_count = await db.count_async(Request, id=request.parent_id)
            if parent_count == 0:
                # Request is an Orphan, removing parent
                request.has_parent = False
                request.parent_id = None
            else:
                request.has_parent = True
    return request


def _save_request_command_type_check(request: Request) -> Request:
    if request.root_command_type is None:
        if request.command_type == "TEMP":
            request.root_command_type = "TEMP"
        elif not request.has_parent or request.parent_id is None:
            request.root_command_type = request.command_type

        else:
            # If this is a child request, we need to set the root_command_type
            # to the same as the parent request
            try:
                parent_request = db.query_unique(
                    Request,
                    raise_missing=True,
                    id=request.parent_id,
                    include_fields=["root_command_type"],
                )
                request.root_command_type = parent_request.root_command_type
            except NotFoundException:
                # Parent request was deleted, so we need to set the root_command_type
                # to the same as this request
                request.root_command_type = request.command_type

    return request


async def _save_request_command_type_check_async(request: Request) -> Request:
    if request.root_command_type is None:
        if request.command_type == "TEMP":
            request.root_command_type = "TEMP"
        elif not request.has_parent or request.parent_id is None:
            request.root_command_type = request.command_type

        else:
            # If this is a child request, we need to set the root_command_type
            # to the same as the parent request
            try:
                parent_request = await db.query_unique_async(
                    Request,
                    raise_missing=True,
                    id=request.parent_id,
                    include_fields=["root_command_type"],
                )
                request.root_command_type = parent_request.root_command_type
            except NotFoundException:
                # Parent request was deleted, so we need to set the root_command_type
                # to the same as this request
                request.root_command_type = request.command_type

    return request


def save_request(
    request: Request, validation: bool = True, modify=False, **kwargs
) -> Request:

    existing = request.id is not None and db.count(Request, id=request.id) == 1

    if modify and existing:
        existing_request = db.query_unique(Request, id=request.id)
        updated = False

        if "parameters" in kwargs or "output" in kwargs:
            existing_request = load_request_parameter_and_output(existing_request)

        for field in kwargs:
            if field == "metadata":
                kwargs[field] = {**getattr(existing_request, field), **kwargs[field]}
            if getattr(existing_request, field) != kwargs[field]:
                setattr(existing_request, field, kwargs[field])
                updated = True
        if not updated:
            logger.warning(
                f"Modify Request for {request.id} did not update any existing fields"
            )
            return existing_request
        request = existing_request

    elif modify and not existing:
        raise Exception(f"Unable to find Request {request.id} to modify")

    if not existing and request.id:
        logger.warning(
            f"Failed to update request {request.id}. Creating new request instead."
        )

    _save_request_default_mappings(request)
    _save_request_validation(request, validation)

    if existing:
        db_request = db.query_unique(
            Request,
            raise_missing=True,
            id=request.id,
            include_fields=["metadata", "status"],
        )
        _save_request_existing_checks(request, db_request, validation)

    # Async options
    _save_request_parent_check(request)
    _save_request_command_type_check(request)

    large_output = None
    large_parameters = None
    # Checkout Output Size
    if (
        request.output
        and sys.getsizeof(request.output) > REQUEST_MAX_PARAM_SIZE
        and not exists_gridfs({"request_id": request.id, "output": True})
    ):
        large_output = deepcopy(request.output)
        request.output = None

    # Save Request

    if not existing:
        remove_bytes_parameter_base64(request.parameters, _is_local_request(request))

        try:
            request = db.create(request)
        except (DocumentTooLarge, WriteError):
            large_parameters = deepcopy(request.parameters)
            request.parameters = None
            request = db.create(request)

        _update_raw_file_references(request)
    else:
        request = db.update(request)

    if large_output:
        create_gridfs(large_output, request_id=request.id, output=True)
    if large_parameters:
        create_gridfs(large_parameters, request_id=request.id, parameters=True)

    update_associated_gridfs(request)

    return request


async def save_request_async(
    request: Request, validation: bool = True, modify=False, **kwargs
) -> Request:

    existing = (
        request.id is not None and await db.count_async(Request, id=request.id) == 1
    )

    if modify and existing:
        existing_request = await db.query_unique_async(Request, id=request.id)

        updated = False

        if "parameters" in kwargs or "output" in kwargs:
            existing_request = await load_request_parameter_and_output_async(
                existing_request
            )

        for field in kwargs:
            if field == "metadata":
                kwargs[field] = {**getattr(existing_request, field), **kwargs[field]}
            if getattr(existing_request, field) != kwargs[field]:
                setattr(existing_request, field, kwargs[field])
                updated = True
        if not updated:
            logger.warning(
                f"Modify Request for {request.id} did not update any existing fields"
            )
            return existing_request

        request = existing_request

    elif modify and not existing:
        raise Exception(f"Unable to find Request {request.id} to modify")

    if not existing and request.id:
        logger.warning(
            f"Failed to update request {request.id}. Creating new request instead."
        )

    _save_request_default_mappings(request)
    _save_request_validation(request, validation)

    if existing:
        db_request = await db.query_unique_async(
            Request,
            raise_missing=True,
            id=request.id,
            include_fields=["metadata", "status"],
        )
        _save_request_existing_checks(request, db_request, validation)

    request = await _save_request_parent_check_async(request)
    request = await _save_request_command_type_check_async(request)

    large_output = None
    large_parameters = None
    # Checkout Output Size
    if (
        request.output
        and sys.getsizeof(request.output) > REQUEST_MAX_PARAM_SIZE
        and not await exists_gridfs_async({"request_id": request.id, "output": True})
    ):
        large_output = deepcopy(request.output)
        request.output = None

    # Save Request
    if not existing:
        await remove_bytes_parameter_base64_async(
            request.parameters, await _is_local_request_async(request)
        )

        try:
            request = await db.create_async(request)

        except (DocumentTooLarge, WriteError):
            large_parameters = deepcopy(request.parameters)
            request.parameters = None
            request = await db.create_async(request)

        request = await _update_raw_file_references_async(request)
    else:
        request = await db.update_async(request)

    if large_output:
        request = await create_gridfs_async(
            large_output, request_id=request.id, output=True
        )
    if large_parameters:
        request = await create_gridfs_async(
            large_parameters, request_id=request.id, parameters=True
        )

    request = await update_associated_gridfs_async(request)

    return request


def _update_raw_file_references(request: Request) -> None:
    parameters = request.parameters or {}
    if _is_local_request(request):
        for param_value in parameters.values():
            if (
                isinstance(param_value, dict)
                and param_value.get("type") == "bytes"
                and param_value.get("id") is not None
            ):

                update_associated_raw_file(param_value["id"], request)


async def _update_raw_file_references_async(request: Request) -> None:
    parameters = request.parameters or {}
    if _is_local_request(request):
        for param_value in parameters.values():
            if (
                isinstance(param_value, dict)
                and param_value.get("type") == "bytes"
                and param_value.get("id") is not None
            ):

                await update_associated_raw_file_async(param_value["id"], request)


async def load_request_parameter_and_output_async(
    request: Request, **kwargs
) -> Request:

    skip_parameters = request.parameters is not None and request.parameters is not {}
    skip_output = (
        request.status not in Request.COMPLETED_STATUSES or request.output is not None
    )

    if "include_fields" in kwargs:
        skip_parameters = (
            skip_parameters or "parameters" not in kwargs["include_fields"]
        )
        skip_output = skip_output or "output" not in kwargs["include_fields"]

    if "exclude_fields" in kwargs:
        skip_parameters = skip_parameters or "parameters" in kwargs["exclude_fields"]
        skip_output = skip_output or "output" in kwargs["exclude_fields"]

    if not skip_parameters:
        parameters = await db.gridfs_read_async(
            {"request_id": request.id, "parameters": True}
        )
        if parameters is not None:
            request.parameters = parameters

    if not skip_output:
        output = await db.gridfs_read_async({"request_id": request.id, "output": True})
        if output is not None:
            request.output = output

    return request


def load_request_parameter_and_output(request: Request, **kwargs) -> Request:

    skip_parameters = request.parameters is not None and request.parameters is not {}
    skip_output = (
        request.status not in Request.COMPLETED_STATUSES or request.output is not None
    )

    if "include_fields" in kwargs:
        skip_parameters = (
            skip_parameters or "parameters" not in kwargs["include_fields"]
        )
        skip_output = skip_output or "output" not in kwargs["include_fields"]

    if "exclude_fields" in kwargs:
        skip_parameters = skip_parameters or "parameters" in kwargs["exclude_fields"]
        skip_output = skip_output or "output" in kwargs["exclude_fields"]

    if not skip_parameters:
        parameters = read_gridfs({"request_id": request.id, "parameters": True})
        if parameters is not None:
            request.parameters = parameters

    if not skip_output:
        output = read_gridfs({"request_id": request.id, "output": True})
        if output is not None:
            request.output = output

    return request


def remove_bytes_parameter_base64(
    parameters: dict, replace_with_raw_file: bool
) -> None:
    """Strips out the "base64" property of any parameters that are of type "bytes".
    Optionally can create a RawFile object from the "base64" and insert a reference
    to the RawFile.id in its place.

    This is done because the "base64" property is only used for transport of the
    request to remote gardens and is never intended to be persisted as an actual
    parameter.

    Args:
       parameters: A dict representing the request parameters
       replace_with_raw_file: If True, a RawFile will be created from the "base64" and
           an "id" reference to the RawFile will be inserted in place of "base64".

    Returns:
        None
    """
    if parameters is None:
        parameters = {}

    for param in parameters:
        request_param = parameters[param]
        if isinstance(request_param, dict) and request_param.get("type") == "bytes":
            bytes_base64 = request_param.get("base64")

            if bytes_base64 is not None:
                if replace_with_raw_file:
                    raw_file = create_raw_file(
                        gzip.decompress(base64.b64decode(bytes_base64))
                    )
                    request_param["id"] = str(raw_file.id)

                del request_param["base64"]


async def remove_bytes_parameter_base64_async(
    parameters: dict, replace_with_raw_file: bool
) -> dict:
    """Strips out the "base64" property of any parameters that are of type "bytes".
    Optionally can create a RawFile object from the "base64" and insert a reference
    to the RawFile.id in its place.

    This is done because the "base64" property is only used for transport of the
    request to remote gardens and is never intended to be persisted as an actual
    parameter.

    Args:
       parameters: A dict representing the request parameters
       replace_with_raw_file: If True, a RawFile will be created from the "base64" and
           an "id" reference to the RawFile will be inserted in place of "base64".

    Returns:
        dict
    """
    if parameters is None:
        parameters = {}

    for param in parameters:
        request_param = parameters[param]
        if isinstance(request_param, dict) and request_param.get("type") == "bytes":
            bytes_base64 = request_param.get("base64")

            if bytes_base64 is not None:
                if replace_with_raw_file:
                    raw_file = await create_raw_file_async(
                        gzip.decompress(base64.b64decode(bytes_base64))
                    )
                    request_param["id"] = str(raw_file.id)

                del request_param["base64"]

    return parameters


@publish_event(Events.REQUEST_STARTED)
def start_request(request_id: str = None, request: Request = None) -> Request:
    """Mark a Request as IN PROGRESS

    Args:
        request_id: The Request ID to start
        request: The Request to start

    Returns:
        The modified Request

    Raises:
        ModelValidationError: The Request is already completed

    """
    request = request or db.query_unique(Request, raise_missing=True, id=request_id)

    request.status = "IN_PROGRESS"
    request = save_request(request)

    # Metrics
    request_started(request)

    return request


@publish_event_async(Events.REQUEST_STARTED)
async def start_request_async(
    request_id: str = None, request: Request = None
) -> Request:
    """Mark a Request as IN PROGRESS

    Args:
        request_id: The Request ID to start
        request: The Request to start

    Returns:
        The modified Request

    Raises:
        ModelValidationError: The Request is already completed

    """

    if request is None:
        request = await db.query_unique_async(
            Request, raise_missing=True, id=request_id
        )

    request.status = "IN_PROGRESS"
    request = await save_request_async(request)
    # Metrics
    request_started(request)

    return request


@publish_event(Events.REQUEST_COMPLETED)
def complete_request(
    request_id: str = None,
    request: Request = None,
    status: str = None,
    output: str = None,
    error_class: str = None,
) -> Request:
    """Mark a Request as completed

    Args:
        request_id: The Request ID to complete
        request: The Request to complete
        status: The status to apply to the Request
        output: The output to apply to the Request
        error_class: The error class to apply to the Request

    Returns:
        The modified Request

    Raises:
        ModelValidationError: The Request is already completed

    """
    request = request or db.query_unique(Request, raise_missing=True, id=request_id)

    request.status = status
    request.output = output
    request.error_class = error_class

    request = save_request(request)

    # Metrics
    request_completed(request)

    return request


@publish_event_async(Events.REQUEST_COMPLETED)
async def complete_request_async(
    request_id: str = None,
    request: Request = None,
    status: str = None,
    output: str = None,
    error_class: str = None,
) -> Request:
    """Mark a Request as completed

    Args:
        request_id: The Request ID to complete
        request: The Request to complete
        status: The status to apply to the Request
        output: The output to apply to the Request
        error_class: The error class to apply to the Request

    Returns:
        The modified Request

    Raises:
        ModelValidationError: The Request is already completed

    """
    request = request or await db.query_unique_async(
        Request, raise_missing=True, id=request_id
    )

    request.status = status
    request.output = output
    request.error_class = error_class

    request = await save_request_async(request)

    # Metrics
    request_completed(request)

    return request


def cancel_requests(**kwargs) -> dict:
    """Cancel Requests

    Args:
        kwargs: Parameters to be passed to the DB query

    Returns:
        The kwargs used to match Requests

    """
    requests = db.query(Request, filter_params=kwargs)

    for request in requests:
        try:
            cancel_request(request=request)
        except RequestStatusTransitionError:
            logger.error("Attempted to cancel an already completed Request")

    logger.info(f"Cancled {len(requests)} requests")
    return kwargs


@publish_event(Events.REQUEST_CANCELED)
def cancel_request(request_id: str = None, request: Request = None) -> Request:
    """Mark a Request as CANCELED

    Args:
        request_id: The Request ID to cancel
        request: The Request to cancel

    Returns:
        The modified Request

    Raises:
        ModelValidationError: The Request is already completed

    """
    request = request or db.query_unique(Request, raise_missing=True, id=request_id)

    request.status = "CANCELED"
    request = save_request(request)

    # TODO - Metrics here?

    return request


@publish_event(Events.REQUEST_UPDATED)
def invalid_request(request: Request = None) -> Request:
    request.status = "INVALID"
    return request


@publish_event(Events.REQUEST_UPDATED)
def update_request(request: Request) -> Request:
    return save_request(request)


def process_wait(request: Request, timeout: float) -> Request:
    """Helper to process a request and wait for completion using a threading.Event

    Args:
        request: Request to create
        timeout: Timeout used for wait

    Returns:
        The completed request
    """

    # We need a better solution for this. Because the Request library is imported
    # everywhere it causes issues when importing the router at the top because all of
    # the functions are not initialized. So we either leave this as is, or move the
    # requests import to the end of all of the files.
    import beer_garden.router as router

    req_complete = threading.Event()

    # Send the request through the router to allow for commands to work across Gardens
    created_request = router.route(
        Operation(
            operation_type="REQUEST_CREATE",
            model=request,
            model_type="Request",
            kwargs={"wait_event": req_complete},
        )
    )

    if not req_complete.wait(timeout):
        raise TimeoutError("Request did not complete before the specified timeout")

    request = db.query_unique(Request, id=created_request.id)

    return load_request_parameter_and_output(request)


def handle_wait_event_filter(event) -> bool:
    if event.name == Events.GARDEN_STOPPED.name and event.garden == config.get(
        "garden.name"
    ):
        return False
    if (
        event.name.startswith("REQUEST_")
        and event.garden == config.get("garden.name")
        and event.payload.status in Request.COMPLETED_STATUSES
    ):
        return False
    return True


def handle_wait_events(event) -> None:
    # Whenever a request is completed check to see if this process is waiting for it
    if not event.error and event.name in [
        Events.REQUEST_COMPLETED.name,
        Events.REQUEST_CANCELED.name,
    ]:
        completion_event = request_map.pop(event.payload.id, None)
        if completion_event:
            # Async events return the result object
            if type(completion_event) is Future:
                if not completion_event.done():
                    completion_event.set_result(event.payload)
            # Threading events must retrieve the results in a seperate call
            else:
                if event.garden != config.get("garden.name"):
                    time.sleep(0.1)
                completion_event.set()

    # Only care about local garden
    if event.garden == config.get("garden.name"):
        if event.name == Events.GARDEN_STOPPED.name:
            # When shutting down we need to close all handing connections/threads
            # waiting for a response. This will invoke each connection/thread to be
            # returned the current status of the Request.
            for request_event in request_map:
                if type(request_map[request_event]) is Future:
                    completion_event.set_exception(
                        ShutdownError("Shutting down, cancelling all request waits")
                    )
                else:
                    request_map[request_event].set()


def handle_event_filter(event) -> bool:

    if event.error:
        return True

    if event.payload.id is None and event.payload.status == "INVALID":
        return True

    if (
        event.garden == config.get("garden.name")
        and event.name == Events.REQUEST_UPDATED.name
    ):
        return True

    if (
        event.garden != config.get("garden.name")
        and "REQUEST" in event.name
        and event.payload.command_type == "TEMP"
    ):
        # Temporary requests are no longer forwarded, so we don't care about them
        return False

    return False


def rebroadcast(request_id: str) -> None:
    """
    Rebroadcast a request event.
    This function retrieves a request by its ID and triggers a rebroadcast of the
    REQUEST_UPDATED event for that request.
    Args:
        request_id (str): The unique identifier of the request to rebroadcast.
    Returns:
        None
    Raises:
        NotFoundException: If a request with the given request_id does not exist.
    """

    request = get_request(request_id=request_id)
    handle_event_rebroadcast(Events.REQUEST_UPDATED.name, request)


def handle_event_rebroadcast(event_name, request) -> None:

    # If no parent are set, we only want to publish to the UI events handler
    if not config.get("parent.stomp.enabled") and not config.get("parent.http.enabled"):
        migrate_parent_id(request)
        publish(
            Event(
                name=event_name,
                payload=Request(
                    id=request.id,
                    parent=(
                        Request(id=request.parent_id)
                        if request.parent_id is not None
                        else None
                    ),
                ),
                payload_type="Request",
                metadata={"API_ONLY": True, "UI_RELOAD": True},
            )
        )

    else:
        publish(Event(name=event_name, payload=request, payload_type="Request"))


def handle_event_create(event) -> Request | None:
    # Attempt to create the request, if it already exists then continue on

    if event.payload.command_type == "TEMP":
        # Nothing could be waiting for it in the handle_wait_event queue and originated from
        # downstream, so we can skip the request
        return None

    try:
        parent_request = None

        # Check if parent request exists and load only fields required for
        # auth features
        event.payload = migrate_parent_id(event.payload)
        if event.payload.has_parent and event.payload.parent_id is not None:

            parent_request = db.query_unique(
                Request, id=event.payload.parent_id, include_fields=["requester"]
            )

            # Missing Parent Request in the database
            if parent_request is None:
                event.payload.parent = None
                event.payload.parent_id = None
                event.payload.has_parent = False

        # Set source and target gardens if not already set
        if event.payload.source_garden is None:
            event.payload.source_garden = event.garden

        if event.payload.target_garden is None:
            event.payload.target_garden = event.garden

        # User mappings back to local usernames
        if event.payload.requester and config.get("auth.enabled"):
            foundUser = False

            # First try to grab requester from Parent Request
            if parent_request and parent_request.requester:
                event.payload.requester = parent_request.requester
                foundUser = True

            # If no parent request is found or request on it,
            # update via remote user mappings
            if not foundUser:
                if "get_users" not in dir():
                    from beer_garden.user import get_users

                for user in get_users():
                    for remote_user_map in user.remote_user_mapping:
                        if (
                            remote_user_map.target_garden == event.garden
                            and remote_user_map.username == event.payload.requester
                        ):
                            event.payload.requester = user.username
                            foundUser = True
                            break
                    if foundUser:
                        break

        return save_request(event.payload)
    except (NotUniqueException, BulkWriteError):
        return


def handle_event(event) -> None:
    if event.name == Events.REQUEST_DELETED.name and event.garden != config.get(
        "garden.name"
    ):
        if (
            event.payload.status
            in [
                "IN_PROGRESS",
                "CREATED",
                "RECEIVED",
            ]
            and event.payload.target_garden == event.garden
        ):
            cancel_request(event.payload)

    if event.garden == config.get("garden.name"):

        if event.name == Events.REQUEST_CANCELED.name or (
            event.name == Events.REQUEST_COMPLETED.name
            and event.payload.status == "CANCELED"
        ):
            cancel_request_children(event.payload)

    # These are all of the downstream events that we care about
    if event.garden != config.get("garden.name") and event.name in (
        Events.REQUEST_CREATED.name,
        Events.REQUEST_STARTED.name,
        Events.REQUEST_COMPLETED.name,
        Events.REQUEST_UPDATED.name,
        Events.REQUEST_CANCELED.name,
    ):
        # No database actions for invalid requests
        if event.payload.id is None and event.payload.status == "INVALID":
            return

        # Only care about downstream garden
        if event.payload.status == "CREATED":
            created_request = handle_event_create(event)
            if created_request:
                handle_event_rebroadcast(event.name, created_request)
            return

        elif event.payload.status not in Request.COMPLETED_STATUSES:
            existing_request = db.query_unique(
                Request, id=event.payload.id, include_fields=["status", "metadata"]
            )

            if existing_request:
                if existing_request.status == event.payload.status:
                    return

                if existing_request.status in Request.COMPLETED_STATUSES:
                    return

                if (
                    event.payload.status == "RECEIVED"
                    and existing_request.status in ["CREATED"]
                ) or (
                    event.payload.status == "IN_PROGRESS"
                    and existing_request.status in ["CREATED", "RECEIVED"]
                ):

                    metadata = {**existing_request.metadata, **event.payload.metadata}

                    if (
                        f"{event.payload.status}_{config.get('garden.name')}"
                        not in metadata
                    ):
                        metadata[
                            f"{event.payload.status}_{config.get('garden.name')}"
                        ] = int(
                            datetime.datetime.now(datetime.timezone.utc).timestamp()
                            * 1000
                        )

                    modified_request = save_request(
                        existing_request,
                        modify=True,
                        status=event.payload.status,
                        metadata=metadata,
                    )
                    modified_request = load_request_parameter_and_output(
                        modified_request
                    )
                    handle_event_rebroadcast(event.name, modified_request)

            else:
                created_request = handle_event_create(event)
                if created_request:
                    handle_event_rebroadcast(event.name, created_request)
            return
        else:  # Only Completed statuses are handled in this else statement
            existing_request = db.query_unique(
                Request, id=event.payload.id, include_fields=["status"]
            )

            if existing_request and existing_request.status != event.payload.status:
                # Skip status that revert
                if existing_request.status in Request.COMPLETED_STATUSES:
                    return

            if existing_request is None:

                if event.payload.status == "CANCELED":
                    # If the request doesn't exist, we cannot cancel it
                    return

                created_request = handle_event_create(event)
                if created_request:
                    handle_event_rebroadcast(event.name, event.payload)
            else:
                # When we send child requests to child gardens where the parent was on
                # the local garden we remove the parent before sending them. Only setting
                # the subset of fields that change "corrects" the parent

                updates = {}
                for field in (
                    "status",
                    "status_updated_at",
                    "target_garden",
                    "updated_at",
                    "metadata",
                    "output",
                    "error_class",
                ):
                    updates[field] = getattr(event.payload, field)

                request = save_request(event.payload, modify=True, **updates)
                handle_event_rebroadcast(event.name, request)


def migrate_parent_id(request: Request) -> Request:
    # This handles any requests generated prior to 3.35.0

    if request.parent is not None and request.parent_id is None:
        request.parent_id = request.parent.id

    return request


def clean_command_type_temp(request: Request, is_remote: bool) -> bool:
    try:
        # Only delete TEMP requests if it is the root request or
        # if its parent has already completed
        migrate_parent_id(request)
        if request.command_type == "TEMP" and (
            not request.has_parent
            or (
                request.parent_id is not None
                and db.count(
                    Request,
                    id=request.parent_id,
                    status__in=[
                        "INVALID",
                        "CANCELED",
                        "ERROR",
                        "SUCCESS",
                    ],
                )
                > 0
            )
        ):
            if is_remote:
                # Give Threading based requests a chance to pull the
                # Request before deleting it
                time.sleep(0.5)
            delete_request(request)
            return True

        # Delete any children that are TEMP once the current request
        # is completed
        request.children = db.query(
            Request,
            raw_query={
                "parent_id": request.id,
                "command_type": "TEMP",
                "status": {
                    "$in": [
                        "INVALID",
                        "CANCELED",
                        "ERROR",
                        "SUCCESS",
                    ]
                },
            },
        )

        for child in request.children:
            delete_request(child)

        return False

    except NotFoundException:
        logger.warning(
            (
                f"Failed to clean temp commands for {request.id}. "
                "Request may have already been deleted."
            )
        )
        return True


def cancel_request_children(request: Request) -> None:
    """Cancel any children in a non completed status

    Args:
        request (Request): Parent Request
    """
    request.children = db.query(Request, raw_query={"parent_id": request.id})

    for child in request.children:
        if child.status in [
            "IN_PROGRESS",
            "CREATED",
            "RECEIVED",
        ]:
            cancel_request(request=child)
