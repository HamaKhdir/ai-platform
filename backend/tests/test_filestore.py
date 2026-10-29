from uuid import uuid4

import pytest

from app.core.filestore import FileStoreError, LocalFileStore, make_key


def _key():
    return make_key(uuid4(), uuid4())


async def test_put_get_delete_roundtrip(tmp_path):
    fs, key = LocalFileStore(str(tmp_path)), _key()
    await fs.put(key, b"hello")
    assert await fs.get(key) == b"hello"
    await fs.put(key, b"newer")
    assert await fs.get(key) == b"newer"
    await fs.delete(key)
    with pytest.raises(FileStoreError):
        await fs.get(key)


async def test_deleting_a_missing_file_is_not_an_error(tmp_path):
    await LocalFileStore(str(tmp_path)).delete(_key())


@pytest.mark.parametrize("bad", [
    "../etc/passwd",
    "a/b",
    "",
    "/abs/path",
    f"{uuid4()}/../{uuid4()}",
    f"{uuid4()}/{uuid4()}/extra",
    f"{uuid4()}\\{uuid4()}",
])
async def test_invalid_keys_are_rejected_for_every_operation(tmp_path, bad):
    fs = LocalFileStore(str(tmp_path))
    for call in (fs.put(bad, b"x"), fs.get(bad), fs.delete(bad)):
        with pytest.raises(FileStoreError, match="invalid key"):
            await call


async def test_nothing_is_written_outside_the_root_or_left_behind(tmp_path):
    root = tmp_path / "root"
    fs, key = LocalFileStore(str(root)), _key()
    await fs.put(key, b"x")
    files = [p for p in root.rglob("*") if p.is_file()]
    assert [p.name for p in files] == [key.split("/")[1]]
    assert not [p for p in tmp_path.iterdir() if p.name != "root"]


async def test_errors_never_contain_the_key_or_contents(tmp_path):
    fs, key = LocalFileStore(str(tmp_path)), _key()
    with pytest.raises(FileStoreError) as exc:
        await fs.get(key)
    assert key not in str(exc.value)


async def test_a_symlink_pointing_outside_the_root_is_refused(tmp_path):
    root, outside = tmp_path / "root", tmp_path / "outside"
    outside.mkdir()
    tenant, doc = str(uuid4()), str(uuid4())
    (root / tenant).mkdir(parents=True)
    (root / tenant / doc).symlink_to(outside / "secret")
    (outside / "secret").write_bytes(b"private")
    fs = LocalFileStore(str(root))
    with pytest.raises(FileStoreError, match="invalid key"):
        await fs.get(f"{tenant}/{doc}")
