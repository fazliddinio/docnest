"""Failure handling of the ingestion tasks: retry what can recover, skip finished work."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from app.core.resilience import is_transient
from app.models.document import DocStatus, Document
from app.services.async_io import run_in_worker_loop
from app.tasks import document_tasks
from sqlalchemy.ext.asyncio import async_sessionmaker


@pytest.fixture
def worker(test_engine, test_document):
    """Run the task functions against the test database and a stored text file."""
    test_document.mime_type = "text/plain"
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    with (
        patch.object(document_tasks, "get_async_session", lambda: sessions),
        patch.object(
            document_tasks.storage_service, "download_file", return_value=b"some text to index"
        ) as download,
    ):
        yield sessions, download


async def _status(sessions, doc_id) -> DocStatus:
    async with sessions() as db:
        return (await db.get(Document, doc_id)).status


async def test_transient_failure_is_raised_so_that_celery_retries(worker, test_db, test_document):
    sessions, download = worker
    await test_db.commit()
    download.side_effect = ConnectionError("storage is down")
    with pytest.raises(ConnectionError):
        await document_tasks._parse_document(test_document.id)
    assert await _status(sessions, test_document.id) == DocStatus.FAILED

    download.side_effect = None
    assert (await document_tasks._parse_document(test_document.id))["status"] == "success"
    assert await _status(sessions, test_document.id) == DocStatus.PARSED


async def test_permanent_failure_is_recorded_and_not_retried(worker, test_db, test_document):
    sessions, download = worker
    await test_db.commit()
    download.side_effect = FileNotFoundError("gone")
    result = await document_tasks._parse_document(test_document.id)
    assert result == {"status": "error", "message": "gone"}
    assert await _status(sessions, test_document.id) == DocStatus.FAILED


async def test_repeated_tasks_skip_unchanged_documents(worker, test_db, test_document):
    sessions, _ = worker
    await test_db.commit()
    doc_id = test_document.id
    assert "skipped" not in await document_tasks._parse_document(doc_id)
    assert "skipped" not in await document_tasks._index_document(doc_id)

    assert (await document_tasks._parse_document(doc_id))["skipped"] is True
    assert (await document_tasks._index_document(doc_id))["skipped"] is True
    assert await _status(sessions, doc_id) == DocStatus.INDEXED

    assert "skipped" not in await document_tasks._index_document(doc_id, reindex=True)


def test_last_retry_goes_to_the_dead_letter_task():
    task = MagicMock(max_retries=2)
    task.retry.side_effect = RuntimeError("retry scheduled")
    error = ConnectionError("down")
    with patch.object(document_tasks.record_dead_letter, "delay") as dead_letter:
        task.request.retries = 1
        with pytest.raises(RuntimeError, match="retry scheduled"):
            document_tasks._retry_or_dead_letter(task, error, task_name="parse", doc_id="d")
        dead_letter.assert_not_called()

        task.request.retries = 2
        with pytest.raises(ConnectionError):
            document_tasks._retry_or_dead_letter(task, error, task_name="parse", doc_id="d")
        dead_letter.assert_called_once_with("parse", "d", "down")


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (httpx.ConnectTimeout("slow"), True),
        (TimeoutError(), True),
        (ValueError("not a PDF"), False),
        (FileNotFoundError("gone"), False),
    ],
)
def test_is_transient(error, expected):
    assert is_transient(error) is expected


def test_worker_tasks_share_one_event_loop():
    """Cached network clients stay bound to the loop that first used them."""

    async def current_loop():
        return asyncio.get_running_loop()

    assert run_in_worker_loop(current_loop()) is run_in_worker_loop(current_loop())


async def test_reindex_of_a_never_parsed_document_starts_with_parsing(
    auth_client, test_org, test_document
):
    url = f"/api/v1/organizations/{test_org.id}/documents/{test_document.id}/reindex"
    with (
        patch.object(document_tasks.parse_document_task, "delay") as parse,
        patch.object(document_tasks.index_document_task, "delay") as index,
    ):
        assert (await auth_client.post(url)).status_code == 202
    parse.assert_called_once()
    index.assert_not_called()


async def test_hybrid_search_survives_an_unreachable_vector_store(test_db, test_org):
    from app.services.search import search_service

    down = AsyncMock(side_effect=httpx.ConnectError("qdrant is down"))
    with patch("app.services.search.qdrant_service.search", down):
        assert await search_service.hybrid_search("anything", test_org.id, db=test_db) == []
    down.assert_awaited_once()
