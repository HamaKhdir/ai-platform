import pytest
import pytest_asyncio
from redis.exceptions import RedisError
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.orm import Session

from app.core.filestore import LocalFileStore
from app.models import Tenant
from app.services.pending import PendingError, create_pending_document


class FakeArq:
    def __init__(self, result="job", error=None):
        self.result, self.error, self.calls = result, error, []

    async def enqueue_job(self, *args):
        self.calls.append(args)
        if self.error:
            raise self.error
        return self.result


@pytest_asyncio.fixture
async def env(db_engine, db_session, tmp_path):
    t = Tenant(name="One", slug="one")
    db_session.add(t)
    await db_session.commit()
    maker = async_sessionmaker(db_engine, expire_on_commit=False, info={"as_runtime": True})

    @event.listens_for(Session, "after_begin")
    def _rt(session, transaction, connection):
        if session.info.get("as_runtime"):
            connection.exec_driver_sql("SET LOCAL ROLE app_runtime")

    try:
        yield t, maker, LocalFileStore(str(tmp_path)), db_session, tmp_path
    finally:
        event.remove(Session, "after_begin", _rt)


async def _count(s):
    return (await s.execute(text("SELECT count(*) FROM documents"))).scalar_one()


async def test_success_stores_the_file_and_queues_one_job(env):
    t, maker, files, s, tmp = env
    arq = FakeArq()
    doc_id = await create_pending_document(maker, files, arq, t.id, "T", "pdf", b"%PDF")
    row = (await s.execute(text("SELECT status, storage_key FROM documents"))).one()
    assert row.status == "processing" and row.storage_key == f"{t.id}/{doc_id}"
    assert await files.get(row.storage_key) == b"%PDF"
    assert arq.calls == [("process_document", str(doc_id), str(t.id))]


@pytest.mark.parametrize("arq", [
    FakeArq(result=None),
    FakeArq(error=OSError("down")),
    FakeArq(error=RedisError("down")),
])
async def test_queue_failures_leave_no_row_and_no_file(env, arq):
    t, maker, files, s, tmp = env
    with pytest.raises(PendingError):
        await create_pending_document(maker, files, arq, t.id, "T", "pdf", b"%PDF")
    assert await _count(s) == 0
    assert not [p for p in tmp.rglob("*") if p.is_file()]


async def test_a_storage_failure_leaves_no_row(env):
    t, maker, files, s, tmp = env

    class Broken:
        async def put(self, key, data):
            from app.core.filestore import FileStoreError

            raise FileStoreError("write failed")

        async def delete(self, key):
            return None

    arq = FakeArq()
    with pytest.raises(PendingError):
        await create_pending_document(maker, Broken(), arq, t.id, "T", "pdf", b"x")
    assert await _count(s) == 0 and arq.calls == []
