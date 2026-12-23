"""High: Qdrant deletes must be scoped by org_id."""

from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from app.services.qdrant import qdrant_service


@pytest.mark.asyncio
async def test_qdrant_delete_by_doc_id_scopes_org_id():
    doc_id = uuid4()
    org_id = uuid4()

    with patch.object(qdrant_service, "_async") as mock_async:
        mock_client = AsyncMock()
        mock_async.return_value = mock_client
        await qdrant_service.delete_by_doc_id(doc_id, org_id)

    mock_client.delete.assert_called_once()
    selector = mock_client.delete.call_args.kwargs["points_selector"]
    conditions = selector.filter.must
    keys = {c.key: c.match.value for c in conditions}
    assert keys["doc_id"] == str(doc_id)
    assert keys["org_id"] == str(org_id)
