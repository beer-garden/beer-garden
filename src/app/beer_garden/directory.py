import json
import logging
import os
import shutil
from pathlib import Path

import beer_garden.config as config

logger = logging.getLogger(__name__)


def get_plugin_directory():
    directory_files = []
    directory = config.get("plugin.local.directory")

    with os.scandir(directory) as entries:
        for entry in entries:
            directory_files.append(
                {
                    "name": entry.name,
                    "isDir": entry.is_dir(),
                    "size": entry.stat().st_size if entry.is_file() else 0,
                    "path": entry.path,
                }
            )

    return json.dumps(directory_files)


def delete_file_directory(path: str):
    """Delete a file"""
    target = Path(path)
    if target.exists() and target.is_file():
        os.remove(target)


def delete_plugin_directory(path: str):
    """Recusively delete a directory"""
    target = Path(path)
    if target.exists() and target.is_dir():
        shutil.rmtree(target)


def get_folder_directory(path: str):
    directory_files = []
    if not path or not Path(path).exists():
        path = config.get("plugin.local.directory")

    with os.scandir(path) as entries:
        for entry in entries:
            directory_files.append(
                {
                    "name": entry.name,
                    "isDir": entry.is_dir(),
                    "size": entry.stat().st_size if entry.is_file() else 0,
                    "path": entry.path,
                }
            )

    return json.dumps(directory_files)
