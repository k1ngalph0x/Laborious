import ollama
from app.config import settings


client = ollama.Client(host=settings.ollama_host)

def embed_document(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []

    inputs = [
        f"search_document: {text}"
        for text in texts
    ]

    response = client.embed(
        model=settings.embedding_model,
        input = inputs
    )

    embeddings = response["embeddings"]

    if len(embeddings) != len(texts):
        raise ValueError("Embedding count mismatch")    

    for vector in embeddings:
        if len(vector) != settings.embedding_dim:
            raise ValueError(
                f"Expected {settings.embedding_dim} dimensions,"
                f"got {len(vector)}"
            )
    return embeddings   

def embed_query(query: str) -> list[float]:
    if not query.strip():
        raise ValueError("Query cannot be empty")

    response = client.embed(
        model = settings.embedding_model,
        input = f"search_query: {query}"
    )

    embedding = response["embeddings"][0]

    if len(embedding) != settings.embedding_dim:
        raise ValueError("Embedding dimension mismatch")

    return embedding
