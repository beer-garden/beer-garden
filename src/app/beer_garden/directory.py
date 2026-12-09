import logging
import os
import shutil
from pathlib import Path

import beer_garden.config as config

logger = logging.getLogger(__name__)


def get_plugin_directory():
    directory_files = []
    directory = Path(config.get("plugin.local.directory"))

    with os.scandir(directory) as entries:
        for entry in entries:
            stat_info = entry.stat()
            directory_files.append(
                {
                    "name": entry.name,
                    "isDir": entry.is_dir(),
                    "size": stat_info.st_size if entry.is_file() else 0,
                    "path": entry.path,
                    "modified_timestamp": stat_info.st_mtime * 1000,  # put in ms
                }
            )

    return {"dir": str(directory), "files": directory_files}


def delete_folder_file(path: str):
    """Delete a file or recursively delete a directory"""
    target = Path(path)
    if target.exists():
        if target.is_file():
            os.remove(target)
            return str(target)
        if target.is_dir():
            shutil.rmtree(target)
            return str(target)


# def delete_file_directory(path: str):
#     """Delete a file"""
#     target = Path(path)
#     if target.exists() and target.is_file():
#         os.remove(target)


# def delete_plugin_directory(path: str):
#     """Recusively delete a directory"""
#     target = Path(path)
#     if target.exists() and target.is_dir():
#         shutil.rmtree(target)


def get_folder_directory(path: str):
    directory_files = []

    target = Path(path)
    if not target.exists():
        plugin_dir = config.get("plugin.local.directory")
        target = Path(os.path.join(plugin_dir, path))

    with os.scandir(target) as entries:
        for entry in entries:
            stat_info = entry.stat()
            directory_files.append(
                {
                    "name": entry.name,
                    "isDir": entry.is_dir(),
                    "size": stat_info.st_size if entry.is_file() else 0,
                    "path": entry.path,
                    "modified_timestamp": stat_info.st_mtime * 1000,  # put in ms
                }
            )

    return {"dir": str(target), "files": directory_files}
