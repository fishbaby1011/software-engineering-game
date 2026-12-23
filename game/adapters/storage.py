import re
import sys
from pathlib import Path
from typing import Protocol


class StorageError(Exception):
    pass


class Storage(Protocol):
    def read(self, key: str) -> str | None: ...
    def write(self, key: str, value: str) -> None: ...


class FileStorage:
    def __init__(self, directory):
        self.directory = Path(directory)

    def path(self, key):
        if not re.fullmatch(r"kr\.[a-z0-9.]+", key):
            raise StorageError("無效的儲存位置。")
        return self.directory / (key + ".json")

    def read(self, key):
        try:
            return self.path(key).read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        except (OSError, UnicodeError) as error:
            raise StorageError("無法讀取本機資料。") from error

    def write(self, key, value):
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            target = self.path(key)
            temporary = target.with_suffix(".tmp")
            temporary.write_text(value, encoding="utf-8")
            temporary.replace(target)
        except OSError as error:
            raise StorageError("無法儲存，請確認磁碟空間與資料夾權限。") from error


class BrowserStorage:
    def __init__(self):
        from platform import window
        self.window = window

    def read(self, key):
        try:
            value = self.window.localStorage.getItem(key)
            return None if value is None else str(value)
        except Exception as error:
            raise StorageError("瀏覽器不允許讀取本機儲存空間。") from error

    def write(self, key, value):
        try:
            self.window.localStorage.setItem(key, value)
        except Exception as error:
            raise StorageError("儲存失敗，請確認瀏覽器儲存空間與隱私設定。") from error


def create_storage(directory):
    return BrowserStorage() if sys.platform == "emscripten" else FileStorage(directory)
