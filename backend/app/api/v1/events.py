"""Server-Sent Events (SSE) for real-time updates."""

import asyncio
import json
from collections.abc import AsyncGenerator
from typing import TYPE_CHECKING, Any
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentUser, OrgViewer
from app.core.database import get_db
from app.core.logging import get_logger
from app.models.document import DocStatus, Document

if TYPE_CHECKING:
    from datetime import datetime

router = APIRouter()
logger = get_logger("events")

POLL_SECONDS = 2
ERROR_BACKOFF_SECONDS = 5


async def document_status_stream(
    org_id: UUID,
    doc_id: UUID | None,
    db: AsyncSession,
) -> AsyncGenerator[str, None]:
    """Yield an SSE message whenever a document's status changes.

    Polls plain columns rather than ORM objects: a long-lived session keeps returning the
    first version of an object it has already loaded, so changes made by the worker would
    never show up.
    """
    query = select(Document.id, Document.status, Document.updated_at).where(
        Document.org_id == org_id, Document.deleted_at.is_(None)
    )
    if doc_id:
        query = query.where(Document.id == doc_id)

    last_seen: dict[UUID, tuple[DocStatus, datetime | None]] = {}

    while True:
        try:
            rows = (await db.execute(query)).all()
            await db.rollback()  # do not sit idle inside a transaction between polls

            for row in rows:
                current = (row.status, row.updated_at)
                if last_seen.get(row.id) == current:
                    continue
                last_seen[row.id] = current
                yield _sse(
                    "document_status",
                    {
                        "id": str(row.id),
                        "status": row.status.value,
                        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
                    },
                )
            await asyncio.sleep(POLL_SECONDS)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.warning("event_stream_poll_failed", error_type=type(exc).__name__)
            yield _sse("error", {"message": "Status updates are temporarily unavailable"})
            await asyncio.sleep(ERROR_BACKOFF_SECONDS)


def _sse(event_type: str, data: dict[str, Any]) -> str:
    return f"data: {json.dumps({'type': event_type, 'data': data})}\n\n"


@router.get("/organizations/{org_id}/events")
async def stream_events(
    org_id: UUID,
    membership: OrgViewer,
    user: CurrentUser,
    doc_id: UUID | None = None,
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Stream real-time events via Server-Sent Events.

    Args:
        org_id: Organization ID.
        membership: Organization membership.
        user: Current user.
        doc_id: Optional document ID to monitor.
        db: Database session.

    Returns:
        StreamingResponse with SSE events.
    """
    return StreamingResponse(
        document_status_stream(org_id, doc_id, db),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Disable nginx buffering
        },
    )
