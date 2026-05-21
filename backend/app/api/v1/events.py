"""Server-Sent Events (SSE) for real-time updates."""

import asyncio
import json
from typing import AsyncGenerator
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentUser, OrgViewer
from app.core.database import get_db
from app.models.document import Document, DocStatus

router = APIRouter()


async def document_status_stream(
    org_id: UUID,
    doc_id: UUID | None,
    user: CurrentUser,
    db: AsyncSession,
) -> AsyncGenerator[str, None]:
    """Stream document status updates via SSE.

    Args:
        org_id: Organization ID.
        doc_id: Optional document ID to filter.
        user: Current user.
        db: Database session.

    Yields:
        SSE formatted messages.
    """
    # Track last-seen status *per document*. Previously a single
    # `last_status` was overwritten in the inner loop, so on every
    # tick only the first document whose status had changed since
    # the previous tick's *final* doc was emitted; updates for
    # other docs were silently dropped.
    last_status_by_doc: dict[str, dict] = {}

    while True:
        try:
            query = select(Document).where(Document.org_id == org_id)
            if doc_id:
                query = query.where(Document.id == doc_id)

            result = await db.execute(query)
            documents = result.scalars().all()

            for doc in documents:
                doc_key = str(doc.id)
                current_status = {
                    "id": doc_key,
                    "status": doc.status.value,
                    "updated_at": doc.updated_at.isoformat() if doc.updated_at else None,
                }

                if last_status_by_doc.get(doc_key) != current_status:
                    event_data = {
                        "type": "document_status",
                        "data": current_status,
                    }
                    yield f"data: {json.dumps(event_data)}\n\n"
                    last_status_by_doc[doc_key] = current_status

            await asyncio.sleep(2)

        except asyncio.CancelledError:
            break
        except Exception as e:
            error_data = {
                "type": "error",
                "data": {"message": str(e)},
            }
            yield f"data: {json.dumps(error_data)}\n\n"
            await asyncio.sleep(5)


@router.get("/organizations/{org_id}/events")
async def stream_events(
    org_id: UUID,
    membership: OrgViewer,
    user: CurrentUser,
    doc_id: UUID | None = None,
    db: AsyncSession = Depends(get_db),
):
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
        document_status_stream(org_id, doc_id, user, db),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Disable nginx buffering
        },
    )

