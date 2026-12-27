import json
from typing import Any
from pathlib import Path
from decimal import Decimal
from sqlalchemy.orm import Session
from app.embeddings import embed_document
from sqlalchemy.dialects.postgresql import insert
from app.db import Catalogue, Embedding, SessionLocal, init_db


def load_json(filepath: str | Path) -> Any:
    path = Path(filepath)
    if not path.is_file():
        raise FileNotFoundError(f"JSON file not found at: {path.resolve()}")

    try:
        with path.open("r", encoding="utf-8") as file:
            return json.load(file)        
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in '{path.name}' : {exc}") from exc


def build_catalogue_text(item: dict[str, Any]) -> str:
    return (
        f"Name: {item['name']}\n"
        f"Category: {item['category']}\n"
        f"Description: {item.get('description', '')}"
    ).strip()


def build_proposal_text(proposal: dict[str, Any], catalogue_by_sku: dict[str, dict[str, Any]]) -> str:
    lines = [
        f"Request: {proposal['customer_request']}",
        "Items used:"
    ]

    for item in proposal["items"]:
        sku = item["sku"]
        lines.append(f"- {catalogue_by_sku[sku]['name']} ({sku})")

    if proposal.get("notes"):
        lines.append(f"Notes: {proposal['notes']}")

    return "\n".join(lines)


def chunk_text(text: str, max_chars: int = 800, overlap: int = 100) -> list[str]:
    text = text.strip()
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]

    chunks: list[str] = []
    start = 0
    step = max(1, max_chars - overlap)
    while start < len(text):
        end = min(len(text), start + max_chars)
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end == len(text):
            break
        start += step

    return chunks

def embed_and_store(db: Session, source_type: str, docs: list[tuple[str, str]]) -> None:
    chunked = [(source_id, chunk_text(text)) for source_id, text in docs]
    vectors = embed_document([chunk for _, chunks in chunked for chunk in chunks])

    start = 0
    for source_id, chunks in chunked:
        end = start + len(chunks)
        _upsert_embeddings(db, source_type, source_id, chunks, vectors[start:end])
        start = end

def _upsert_embeddings(
        db: Session,
        source_type: str,
        source_id: str,
        chunks: list[str],
        vectors: list[list[float]],
) -> None:
    for idx, (chunk, vector) in enumerate(zip(chunks, vectors, strict = True)):
        stmt = (
            insert(Embedding)
            .values(
                source_type = source_type, 
                source_id = source_id,
                chunk_index = idx,
                content = chunk,
                embedding = vector,
            )
            .on_conflict_do_update(
                constraint = "uq_embedding_source_chunk",
                set_={
                    "content": chunk,
                    "embedding": vector,
                },
            )
        )

        db.execute(stmt)

    db.query(Embedding).filter(
        Embedding.source_type == source_type, 
        Embedding.source_id == source_id,
        Embedding.chunk_index >= len(chunks),
    ).delete(synchronize_session = False)


def ingest_catalogue(
        db: Session, 
        items: list[dict[str, Any]], 
        batch_size: int = 32) -> int:
    
    if not items:
        return 0

    for item in items:
        stmt = (
            insert(Catalogue)
            .values(
                sku = item["sku"],
                name = item["name"],
                category = item["category"],
                unit = item["unit"],
                unit_price = Decimal(str(item["unit_price"])),
                description = item.get("description"),
            )
            .on_conflict_do_update(
                index_elements = [Catalogue.sku],
                set_={
                    "name":item["name"],
                    "category": item["category"],
                    "unit": item["unit"],
                    "unit_price": Decimal(str(item["unit_price"])),
                    "description": item.get("description"),  
                },
            )
        )

        db.execute(stmt)

    embed_and_store(
        db = db,
        source_type = "catalogue",
        docs = [(i["sku"], build_catalogue_text(i)) for i in items]
    )

    return len(items)



def ingest_proposals(
        db: Session, 
        proposals: list[dict[str, Any]], 
        catalogue_items: list[dict[str, Any]],
        batch_size: int = 32) -> int:
    
    if not proposals:
        return 0

    catalogue_by_sku = (
        {item["sku"]: item for item in catalogue_items}
        if catalogue_items
        else None
    )

    docs = [
        (proposal["proposal_id"], build_proposal_text(proposal, catalogue_by_sku))
        for proposal in proposals
    ]

    embed_and_store(
        db = db,
        source_type = "proposal",
        docs = docs,
        #batch_size = batch_size
    )

    return len(proposals)
        


def main(data_dir: Path | None = None) -> None:
    DATA_DIR = Path(__file__).resolve().parent.parent / "data"
    
    init_db()

    catalogue = load_json(DATA_DIR / "catalogue.json")
    proposals = load_json(DATA_DIR / "past_proposals.json")

    with SessionLocal.begin() as db:
        catalogue_count = ingest_catalogue(db, catalogue)
        proposal_count = ingest_proposals(db, proposals, catalogue)

    print(f"Ingested {catalogue_count} items and {proposal_count} proposals")

if __name__ == "__main__":
    main()
    

