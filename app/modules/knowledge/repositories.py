from sqlalchemy import delete, func, select

from app.core.repository import BaseRepository
from app.modules.knowledge.models import KnowledgeChunk


class KnowledgeRepository(BaseRepository):
    async def delete_by_source(self, source: str) -> None:
        await self.session.execute(delete(KnowledgeChunk).where(KnowledgeChunk.source == source))

    async def add_chunks(
        self, *, source: str, title: str, chunks: list[str], embeddings: list[list[float]]
    ) -> int:
        self.session.add_all(
            KnowledgeChunk(source=source, title=title, chunk_index=i, content=text, embedding=vector)
            for i, (text, vector) in enumerate(zip(chunks, embeddings, strict=True))
        )
        await self.session.flush()
        return len(chunks)

    async def search(self, query_embedding: list[float], top_k: int) -> list[tuple[KnowledgeChunk, float]]:
        """Nearest chunks by cosine distance. Returns (chunk, similarity) with similarity = 1 - distance."""
        distance = KnowledgeChunk.embedding.cosine_distance(query_embedding)
        result = await self.session.execute(
            select(KnowledgeChunk, distance.label("distance")).order_by(distance).limit(top_k)
        )
        return [(chunk, 1.0 - float(dist)) for chunk, dist in result.all()]

    async def count(self) -> int:
        return (await self.session.scalar(select(func.count()).select_from(KnowledgeChunk))) or 0
