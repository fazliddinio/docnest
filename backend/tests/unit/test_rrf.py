"""Unit tests for RRF fusion."""

from uuid import uuid4

from app.services.rrf import reciprocal_rank_fusion


def test_rrf_equal_weight_fusion():
    id_a = uuid4()
    id_b = uuid4()
    id_c = uuid4()

    list1 = [{"id": id_a, "rank": 1}, {"id": id_b, "rank": 2}]
    list2 = [{"id": id_b, "rank": 1}, {"id": id_c, "rank": 2}]

    fused = reciprocal_rank_fusion(
        [list1, list2],
        key_fn=lambda x: x["id"],
        k=60,
        limit=3,
    )

    assert len(fused) == 3
    # id_b appears in both lists → highest RRF score
    assert fused[0][0]["id"] == id_b
