import os
import re
import tempfile
from pathlib import Path
from typing import Protocol

_KEY = re.compile(r"^[0-9a-f-]{36}/[0-9a-f-]{36}$")


class FileStoreError(Exception):
    """Storage failed or the key is invalid. Never carries file contents."""


class FileStore(Protocol):
    async def put(self, key: str, data: bytes) -> None: ...

    async def get(self, key: str) -> bytes: ...

    async def delete(self, key: str) -> None: ...


def make_key(tenant_id: object, document_id: object) -> str:
    return f"{tenant_id}/{document_id}"


class LocalFileStore:
    """Disk-backed store for dev and tests only."""

    def __init__(self, root: str):
        self._root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        if not _KEY.match(key):
            raise FileStoreError("invalid key")
        p = (self._root / key).resolve()
        if self._root not in p.parents:
            raise FileStoreError("invalid key")
        return p

    async def put(self, key: str, data: bytes) -> None:
        p = self._path(key)
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=p.parent)
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            os.replace(tmp, p)
        except OSError:
            raise FileStoreError("write failed") from None

    async def get(self, key: str) -> bytes:
        try:
            return self._path(key).read_bytes()
        except OSError:
            raise FileStoreError("read failed") from None

    async def delete(self, key: str) -> None:
        try:
            self._path(key).unlink(missing_ok=True)
        except OSError:
            raise FileStoreError("delete failed") from None
