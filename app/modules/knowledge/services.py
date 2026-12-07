import re

from app.core.config import get_settings
from app.integrations.embeddings import EmbeddingClient
from app.modules.knowledge.repositories import KnowledgeRepository
from app.modules.knowledge.schemas import KnowledgeHit, KnowledgeSearchResult

CHUNK_CHARS = 700
CHUNK_OVERLAP = 120


def chunk_text(text: str, size: int = CHUNK_CHARS, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Split text into ~`size` character chunks on paragraph/sentence boundaries, with overlap."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    pieces: list[str] = []
    for paragraph in paragraphs:
        if len(paragraph) <= size:
            pieces.append(paragraph)
            continue
        # Long paragraph: split on sentence ends (English "." / Bangla "।").
        sentences = re.split(r"(?<=[.!?।])\s+", paragraph)
        current = ""
        for sentence in sentences:
            if current and len(current) + len(sentence) + 1 > size:
                pieces.append(current)
                current = sentence
            else:
                current = f"{current} {sentence}".strip()
        if current:
            pieces.append(current)

    chunks: list[str] = []
    current = ""
    for piece in pieces:
        if current and len(current) + len(piece) + 2 > size:
            chunks.append(current)
            tail = current[-overlap:] if overlap else ""
            current = f"{tail}\n\n{piece}".strip() if tail else piece
        else:
            current = f"{current}\n\n{piece}".strip()
    if current:
        chunks.append(current)
    return chunks


class KnowledgeService:
    def __init__(self, repo: KnowledgeRepository, embeddings: EmbeddingClient) -> None:
        self.repo = repo
        self.embeddings = embeddings

    async def ingest_text(self, *, source: str, title: str, text: str) -> int:
        """Chunk, embed and store a document. Re-ingesting the same source replaces it."""
        chunks = chunk_text(text)
        vectors = await self.embeddings.embed_passages(chunks)
        await self.repo.delete_by_source(source)
        stored = await self.repo.add_chunks(source=source, title=title, chunks=chunks, embeddings=vectors)
        await self.repo.commit()
        return stored

    async def search(self, query: str, top_k: int | None = None) -> KnowledgeSearchResult:
        settings = get_settings()
        vector = await self.embeddings.embed_query(query)
        rows = await self.repo.search(vector, top_k or settings.rag_top_k)
        hits = [
            KnowledgeHit(source=c.source, title=c.title, content=c.content, score=round(score, 3))
            for c, score in rows
            if score >= settings.rag_min_score
        ]
        return KnowledgeSearchResult(query=query, found=bool(hits), hits=hits)
