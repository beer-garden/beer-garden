# -*- coding: utf-8 -*-
from pathlib import Path

from brewtils.errors import NotFoundError
from brewtils.models import Operation, Permissions

from beer_garden.api.http.handlers import AuthorizationHandler
from beer_garden.garden import local_garden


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

        self.verify_user_permission_for_object(local_garden())
        response = await self.process_operation(
            Operation(operation_type="DIRECTORY_READ_ALL")
        )
        self.set_header("Content-Type", "application/json; charset=UTF-8")
        self.write(response)


class PluginDirectoryAPI(AuthorizationHandler):
    async def get(self, path):
        """
        ---
        summary: Retrieve file structure for a specific path
        parameters:
          - name: path
            in: path
            required: true
            description: Path or relative path to the directory
            type: string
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
                      isDirectory:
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

        self.verify_user_permission_for_object(local_garden())
        response = await self.process_operation(
            Operation(
                operation_type="DIRECTORY_READ_FOLDER",
                kwargs={
                    "path": path,
                },
            )
        )
        self.set_header("Content-Type", "application/json; charset=UTF-8")
        self.write(response)

    async def delete(self, path):
        """
        ---
        summary: Delete a specific file or folder
        parameters:
          - name: path
            in: path
            required: true
            description: The path
            type: string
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


class PluginDirectoryCopyAPI(AuthorizationHandler):
    async def get(self, path):
        """
        ---
        summary: Copy a file or directory into same directory specified by path
        parameters:
          - name: path
            in: path
            required: true
            description: The path
            type: string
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

        response = await self.process_operation(
            Operation(
                operation_type="DIRECTORY_DUPLICATE",
                kwargs={
                    "path": path,
                },
            )
        )

        self.set_status(201)
        self.set_header("Content-Type", "application/json; charset=UTF-8")
        self.write(response)
