from typing import Literal
from decimal import Decimal
from dataclasses import dataclass
from sqlalchemy.orm import Session
from app.embeddings import embed_query
from app.db import Catalogue, Embedding
from sqlalchemy import func, select, cast, Text
from sqlalchemy.dialects.postgresql import TSQUERY


SourceType = Literal["catalogue", "proposal"]

@dataclass
class RetrievalHit:
    source_type: str
    source_id: str
    chunk_index: int
    content: str
    score: float
    vec_rank: int | None = None
    kw_rank: int | None = None
    name: str | None = None
    category: str | None = None
    unit: str | None = None
    unit_price: Decimal | None = None


def _vector_search(
        db: Session,
        query_vec: list[float],
        source_type: SourceType,
        limit: int,
) -> list[tuple[int, Embedding]]:

    distance = Embedding.embedding.cosine_distance(query_vec).label("distance")

    stmt = (
        select(Embedding, distance)
        .where(Embedding.source_type == source_type)
        .order_by(distance.asc())
        .limit(limit)
    )

    rows = db.execute(stmt).all()
    return [(rank + 1, emb) for rank, (emb, _) in enumerate(rows)]


def _keyword_search(
    db: Session,
    query: str,
    source_type: SourceType,
    limit: int
) -> list[tuple[int, Embedding]]:

    ts_vector = func.to_tsvector("english", Embedding.content)
    and_query = cast(func.plainto_tsquery("english", query), Text)
    ts_query = cast(func.replace(and_query, "&", "|"), TSQUERY)
    ts_rank = func.ts_rank_cd(ts_vector, ts_query)

    stmt = (
        select(Embedding)
        .where(
            Embedding.source_type == source_type,
            ts_vector.op("@@")(ts_query),
        )
        .order_by(ts_rank.desc())
        .limit(limit)
    )

    rows = db.execute(stmt).scalars().all()

    return [(rank + 1, emb) for rank, emb in enumerate(rows)]


def hybrid_search(
        db: Session,
        query: str,
        source_type: SourceType = "catalogue",
        top_k: int = 5,
        candidate_k: int = 20,
        rrf_k: int = 60,
) -> list[RetrievalHit]:

    query = query.strip()
    if not query:
        return []

    query_vec = embed_query(query)
    vec_hits = _vector_search(
        db,
        query_vec,
        source_type,
        candidate_k
    )

    kw_hits = _keyword_search(
        db,
        query,
        source_type,
        candidate_k
    )

    merged: dict[tuple[str, str, int], RetrievalHit] = {}

    for rank, emb in vec_hits:
        key = (emb.source_type, emb.source_id, emb.chunk_index)
        hit = merged.setdefault(
            key, 
            RetrievalHit(
                source_type = emb.source_type,
                source_id = emb.source_id,
                chunk_index = emb.chunk_index,
                content = emb.content,
                score = 0.0,
            ),
        )

        hit.vec_rank = rank
        hit.score += 1.0 / (rrf_k + rank)

    for rank, emb in kw_hits:
        key = (emb.source_type, emb.source_id, emb.chunk_index)
        hit = merged.setdefault(
            key, 
            RetrievalHit(
                source_type = emb.source_type,
                source_id = emb.source_id,
                chunk_index = emb.chunk_index,
                content = emb.content,
                score = 0.0,
            ),
        )

        hit.kw_rank = rank
        hit.score += 1.0/ (rrf_k + rank)

    ranked = sorted(merged.values(), key = lambda h: h.score, reverse = True)[:top_k]

    if source_type == "catalogue" and ranked:
        skus = [h.source_id for h in ranked]
        cat_rows = db.execute(
            select(Catalogue)
            .where(Catalogue.sku.in_(skus))
        ).scalars().all()

        cat_by_sku = {c.sku: c for c in cat_rows}

        ranked = [h for h in ranked if h.source_id in cat_by_sku]

        for hit in ranked:
            cat = cat_by_sku[hit.source_id]
            hit.name = cat.name
            hit.category = cat.category
            hit.unit = cat.unit
            hit.unit_price = cat.unit_price
    

    return ranked