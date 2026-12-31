import errno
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


def create_folder_file(name: str, path: str, content: str):

    root_path = Path(config.get("plugin.local.directory"))

    target = (Path(path) / name).resolve()
    if not target.is_relative_to(root_path) or target == root_path:
        raise ValueError(f"Name provided escapes the root plugin directory: {name}")

    if target.is_dir():
        target.mkdir(parents=True, exist_ok=True)
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            target.write_text(content)
        except IsADirectoryError:
            raise ValueError(f"Directory is not empty: {name}")

    return {
        "name": name,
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

    dest = target
    counter = 1

    while dest.exists():
        dest = dest.with_name(f"{target.stem}_{counter}{target.suffix}")
        counter += 1

    # Write bytes
    with open(dest, "wb") as f:
        f.write(file_bytes)

    return {
        "name": dest.name,
        "isDir": dest.is_dir(),
        "size": dest.stat().st_size,
        "path": str(dest),
        "modified_timestamp": dest.stat().st_mtime,
    }


def duplicate_folder_file(path: str, name: str):
    """Duplicate a file or folder giving it the chosen name"""
    root_path = Path(config.get("plugin.local.directory"))

    src = Path(path)

    if not src.exists():
        raise NotFoundError(f"Unable to find file or folder named {src}")

    orig_dest = (Path(path) / name).resolve()
    if not orig_dest.is_relative_to(root_path) or orig_dest == root_path:
        raise ValueError(f"Name provided escapes the root plugin directory: {name}")

    dest = orig_dest
    counter = 1

    while dest.exists():
        dest = dest.with_name(f"{orig_dest.stem}_{counter}{orig_dest.suffix}")
        counter += 1

    if src.is_dir():
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copytree(src, dest)
    else:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)

    return {
        "name": dest.name if dest.parent == src.parent else str(dest),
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
    root_path = Path(config.get("plugin.local.directory"))

    src = Path(path)
    target = src
    if name != target.name:
        new_target = (target.parent / name).resolve()
        if not new_target.is_relative_to(root_path) or new_target == root_path:
            raise ValueError(f"Name provided escapes the root plugin directory: {name}")
        new_target.parent.mkdir(parents=True, exist_ok=True)
        try:
            target.rename(new_target)
            target = new_target
        except OSError as err:
            if err.errno == errno.ENOTEMPTY:
                raise ValueError(f"Directory is not empty: {new_target}")
            else:
                raise

    if content is not None:
        target.write_text(content, encoding="utf-8")

    file_content = None
    if not target.is_dir():
        try:
            file_content = target.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            file_content = None

    return {
        "name": target.name if target.parent == src.parent else str(target),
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
