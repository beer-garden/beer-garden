# -*- coding: utf-8 -*-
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
    async def delete(self, path):
        """
        ---
        summary: Delete a specific folder
        parameters:
          - name: role_id
            in: path
            required: true
            description: The path
            type: string
        responses:
          204:
            description: Role has been successfully deleted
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
          - Roles
        """
        self.minimum_permission = Permissions.GARDEN_ADMIN.name
        self.verify_user_global_permission()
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


# Post the path
# async def get(self, path):
#         """
#         ---
#         summary: Retrieve a Directory
#         parameters:
#           - name: path
#             in: path
#             required: true
#             description: Path or relative path to the directory
#             type: string
#         responses:
#           200:
#             description: The requested directory data
#             content:
#               application/json:
#                 schema:
#                   type: array
#                   items:
#                     type: object
#                     properties:
#                       name:
#                         type: string
#                       isDirectory:
#                         type: boolean
#                       size:
#                         type: integer
#           404:
#             description: Resource does not exist
#             content:
#               text/plain:
#                 schema:
#                   type: 'string'
#                 example: Resource does not exist
#           50x:
#             description: Server Exception
#             content:
#               text/plain:
#                 schema:
#                   type: 'string'
#                 example: Server Exception
#         tags:
#           - Directory
#         """

#         self.verify_user_permission_for_object(local_garden())
#         directory = unquote(path)
#         directory_files = []

#         if directory == "plugins":
#             path = Path(directory)
#             if not path.exists():
#                 directory = "../plugins"

#         with os.scandir(directory) as entries:
#             for entry in entries:
#                 directory_files.append(
#                     {
#                         "name": entry.name,
#                         "isDirectory": entry.is_dir(),
#                         "size": entry.stat().st_size if entry.is_file() else 0,
#                     }
#                 )

#         self.set_header("Content-Type", "application/json; charset=UTF-8")
#         self.write(json.dumps(directory_files))
