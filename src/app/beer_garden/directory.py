import logging
import os
import shutil
from pathlib import Path
from typing import Optional

from brewtils.errors import NotFoundError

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


def create_folder_file(isDir: bool, name: str, path: str, content: str):

    target = Path(path) / name

    if isDir:
        target.mkdir(exist_ok=True)
    else:
        target.write_text(content)

    return {
        "name": target.name,
        "isDir": target.is_dir(),
        "size": target.stat().st_size,
        "path": str(target),
        "modified_timestamp": target.stat().st_mtime,
    }


def delete_folder_file(path: str):
    """Delete a file or recursively delete a directory"""
    target = Path(path)
    if target.exists():
        if target.is_file():
            os.remove(target)
            return {"name": str(target)}
        if target.is_dir():
            shutil.rmtree(target)
            return {"name": str(target)}


def upload_file(path: str, file_name: str, file_bytes: bytes):
    """Upload a file to supplied path"""
    target = Path(os.path.join(path, file_name))

    # TODO: Should this overwrite existing files?

    # Write bytes
    with open(target, "wb") as f:
        f.write(file_bytes)

    return {
        "name": file_name,
        "isDir": target.is_dir(),
        "size": target.stat().st_size,
        "path": str(target),
        "modified_timestamp": target.stat().st_mtime,
    }


def duplicate_folder_file(path: str, name: str):
    """Duplicate a file or folder giving it the chosen name"""
    src = Path(path)

    if not src.exists():
        raise NotFoundError(f"Unable to find file or folder named {src}")

    orig_dest = src.with_name(name)
    dest = orig_dest
    counter = 1

    while dest.exists():
        dest = dest.with_name(f"{orig_dest.stem}_{counter}{orig_dest.suffix}")
        counter += 1

    if src.is_dir():
        shutil.copytree(src, dest)
    else:
        shutil.copy2(src, dest)

    return {
        "name": dest.name,
        "isDir": dest.is_dir(),
        "size": dest.stat().st_size,
        "path": str(dest),
        "modified_timestamp": dest.stat().st_mtime,
    }


def get_folder_file(path: str):
    """Get folder or file and information about it including content"""
    target = Path(path)

    file_content = None
    if not target.is_dir():
        try:
            file_content = target.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            file_content = None

    return {
        "name": target.name,
        "isDir": target.is_dir(),
        "size": target.stat().st_size,
        "path": str(target),
        "modified_timestamp": target.stat().st_mtime,
        "content": file_content,
    }


def update_folder_file(path: str, name: str, content: Optional[str]):
    """Partially update a folder or file"""
    target = Path(path)
    if name != target.name:
        new_target = target.with_name(name)
        target.rename(new_target)
        target = new_target
    if content is not None:
        target.write_text(content, encoding="utf-8")

    file_content = None
    if not target.is_dir():
        try:
            file_content = target.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            file_content = None

    return {
        "name": target.name,
        "isDir": target.is_dir(),
        "size": target.stat().st_size,
        "path": str(target),
        "modified_timestamp": target.stat().st_mtime,
        "content": file_content,
    }


def get_folder_list(path: Optional[str], plugin_folder: Optional[str]):
    directory_files = []

    root_path = config.get("plugin.local.directory")
    target = Path(root_path)
    # Use path over plugin_folder if both are set or navigation will break
    if path:
        target = Path(path)
    elif plugin_folder:
        target = Path(os.path.join(root_path, plugin_folder))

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
