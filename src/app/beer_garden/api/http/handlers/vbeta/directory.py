# -*- coding: utf-8 -*-
from pathlib import Path

from brewtils.errors import NotFoundError, ValidationError
from brewtils.models import Operation, Permissions
from tornado.escape import json_decode

from beer_garden.api.http.handlers import AuthorizationHandler


class PluginDirectoryListAPI(AuthorizationHandler):
    async def get(self):
        """
        ---
        summary: Retrieve a Directory
        responses:
          200:
            description: The requested directory data
            content:
              application/json:
                schema:
                  type: array
                  items:
                    type: object
                    properties:
                      name:
                        type: string
                      isDir:
                        type: boolean
                      size:
                        type: integer
          404:
            description: Resource does not exist
            content:
              text/plain:
                schema:
                  type: 'string'
                example: Resource does not exist
          50x:
            description: Server Exception
            content:
              text/plain:
                schema:
                  type: 'string'
                example: Server Exception
        tags:
          - Directory
        """
        self.minimum_permission = Permissions.GARDEN_ADMIN.name
        self.verify_user_global_permission()

        response = await self.process_operation(
            Operation(operation_type="DIRECTORY_READ_ALL")
        )
        self.set_header("Content-Type", "application/json; charset=UTF-8")
        self.write(response)

    async def post(self):
        """
        ---
        summary: Get a directory specified by path
        requestBody:
          name: body
          description: path, plugin_folder
          content:
              application/json:
                schema:
                  properties:
                    "path":
                      type: string
                      required: true
                    "plugin_folder":
                      type: string
                      required: true
        responses:
          200:
            description: The request directory data
          404:
            description: Resource does not exist
            content:
              text/plain:
                schema:
                  type: 'string'
                example: Resource does not exist
          50x:
            description: Server Exception
            content:
              text/plain:
                schema:
                  type: 'string'
                example: Server Exception
        tags:
          - Directory
        """
        self.minimum_permission = Permissions.GARDEN_ADMIN.name
        self.verify_user_global_permission()

        args = json_decode(self.request.body)
        path = args.get("path", None)
        plugin_folder = args.get("plugin_folder", None)

        response = await self.process_operation(
            Operation(
                operation_type="DIRECTORY_READ_FOLDER",
                args=[path, plugin_folder],
            )
        )

        self.set_header("Content-Type", "application/json; charset=UTF-8")
        self.write(response)


class PluginDirectoryAPI(AuthorizationHandler):
    async def post(self):
        """
        ---
        summary: Create a file or directory
        requestBody:
          name: body
          description: isDir, path, name, content
          content:
              application/json:
                schema:
                  properties:
                    "isDir":
                      type: boolean
                      required: true
                    "name":
                      type: string
                      required: true
                    "path":
                      type: string
                      required: true
                    "content":
                      type: string
                      required: false
        responses:
          201:
            description: File or folder has been successfully created
          404:
            description: Resource does not exist
            content:
              text/plain:
                schema:
                  type: 'string'
                example: Resource does not exist
          50x:
            description: Server Exception
            content:
              text/plain:
                schema:
                  type: 'string'
                example: Server Exception
        tags:
          - Directory
        """
        self.minimum_permission = Permissions.GARDEN_ADMIN.name
        self.verify_user_global_permission()

        args = json_decode(self.request.body)
        isDir = args.get("isDir", None)
        name = args.get("name", None)
        path = args.get("path", None)
        content = args.get("content", None)

        response = await self.process_operation(
            Operation(
                operation_type="DIRECTORY_CREATE",
                args=[isDir, name, path, content],
            )
        )

        self.set_status(201)
        self.set_header("Content-Type", "application/json; charset=UTF-8")
        self.write(response)


class PluginDirectoryFileAPI(AuthorizationHandler):
    async def post(self):
        """
        ---
        summary: Get a file or directory
        requestBody:
          name: body
          description: path, name
          content:
              application/json:
                schema:
                  properties:
                    "path":
                      type: string
                      required: true
        responses:
          200:
            description: File or folder has been successfully found
          404:
            description: Resource does not exist
            content:
              text/plain:
                schema:
                  type: 'string'
                example: Resource does not exist
          50x:
            description: Server Exception
            content:
              text/plain:
                schema:
                  type: 'string'
                example: Server Exception
        tags:
          - Directory
        """
        self.minimum_permission = Permissions.GARDEN_ADMIN.name
        self.verify_user_global_permission()

        args = json_decode(self.request.body)
        path = args.get("path", None)

        response = await self.process_operation(
            Operation(
                operation_type="DIRECTORY_READ_FILE",
                args=[path],
            )
        )

        self.set_header("Content-Type", "application/json; charset=UTF-8")
        self.write(response)

    async def put(self):
        """
        ---
        summary: Update a folder or file
        requestBody:
          name: body
          description: path
          content:
              application/json:
                schema:
                  properties:
                    "path":
                      type: string
                      required: true
                    "name":
                      type: string
                      required: true
                    "content":
                      type: string
                      required: false
        responses:
          201:
            description: Updated folder or file with given name
          400:
            description: Parameter validation error
            content:
              text/plain:
                schema:
                  type: 'string'
                example: Parameter validation error
          404:
            description: Resource does not exist
            content:
              text/plain:
                schema:
                  type: 'string'
                example: Resource does not exist
          50x:
            description: Server Exception
            content:
              text/plain:
                schema:
                  type: 'string'
                example: Server Exception
        tags:
          - Directory
        """
        self.minimum_permission = Permissions.GARDEN_ADMIN.name
        self.verify_user_global_permission()

        args = json_decode(self.request.body)
        path = args.get("path", None)
        if not path:
            raise ValidationError("No path was provided")
        name = args.get("name", None)
        if not name:
            raise ValidationError("No name was provided")
        content = args.get("content", None)
        target = Path(path)
        if not target.exists():
            raise NotFoundError

        response = await self.process_operation(
            Operation(
                operation_type="DIRECTORY_UPDATE",
                kwargs={
                    "path": path,
                    "name": name,
                    "content": content,
                },
            ),
            filter_results=False,
        )

        self.set_status(201)
        self.set_header("Content-Type", "application/json; charset=UTF-8")
        self.write(response)


class PluginDirectoryDeleteAPI(AuthorizationHandler):
    async def post(self):
        """
        ---
        summary: Delete a specific file or folder
        requestBody:
            name: body
            description: path
            content:
                application/json:
                  schema:
                    properties:
                      "path":
                        type: string
                        required: true
        responses:
          204:
            description: Path has been successfully deleted
          404:
            description: Resource does not exist
            content:
              text/plain:
                schema:
                  type: 'string'
                example: Resource does not exist
          50x:
            description: Server Exception
            content:
              text/plain:
                schema:
                  type: 'string'
                example: Server Exception
        tags:
          - Directory
        """
        self.minimum_permission = Permissions.GARDEN_ADMIN.name
        self.verify_user_global_permission()

        args = json_decode(self.request.body)
        path = args.get("path", None)
        target = Path(path)
        if not target.exists():
            raise NotFoundError

        await self.process_operation(
            Operation(
                operation_type="DIRECTORY_DELETE",
                kwargs={
                    "path": path,
                },
            ),
            filter_results=False,
        )

        self.set_status(204)


class PluginDirectoryUploadAPI(AuthorizationHandler):
    async def post(self):
        """
        ---
        summary: Upload a file into same directory specified by path
        requestBody:
          name: body
          description: path
          content:
              application/json:
                schema:
                  properties:
                    "path":
                      type: string
                      required: true
                    "file":
                      type: bytes
                      required: true
        responses:
          201:
            description: Path has been successfully uploaded
          404:
            description: Resource does not exist
            content:
              text/plain:
                schema:
                  type: 'string'
                example: Resource does not exist
          50x:
            description: Server Exception
            content:
              text/plain:
                schema:
                  type: 'string'
                example: Server Exception
        tags:
          - Directory
        """
        self.minimum_permission = Permissions.GARDEN_ADMIN.name
        self.verify_user_global_permission()

        path = self.get_body_argument("path")
        file_info = self.request.files["file"][0]

        response = await self.process_operation(
            Operation(
                operation_type="DIRECTORY_UPLOAD",
                kwargs={
                    "path": path,
                    "file_name": file_info["filename"],
                    "file_bytes": file_info["body"],
                },
            )
        )

        self.set_status(201)
        self.set_header("Content-Type", "application/json; charset=UTF-8")
        self.write(response)


class PluginDirectoryCopyAPI(AuthorizationHandler):
    async def post(self):
        """
        ---
        summary: Copy a file or directory into same directory specified by path
        requestBody:
          name: body
          description: path
          content:
              application/json:
                schema:
                  properties:
                    "path":
                      type: string
                      required: true
        responses:
          201:
            description: Path has been successfully copied
          404:
            description: Resource does not exist
            content:
              text/plain:
                schema:
                  type: 'string'
                example: Resource does not exist
          50x:
            description: Server Exception
            content:
              text/plain:
                schema:
                  type: 'string'
                example: Server Exception
        tags:
          - Directory
        """
        self.minimum_permission = Permissions.GARDEN_ADMIN.name
        self.verify_user_global_permission()

        args = json_decode(self.request.body)
        path = args.get("path", None)
        name = args.get("name", None)

        response = await self.process_operation(
            Operation(
                operation_type="DIRECTORY_COPY",
                kwargs={
                    "path": path,
                    "name": name,
                },
            )
        )

        self.set_status(201)
        self.set_header("Content-Type", "application/json; charset=UTF-8")
        self.write(response)
