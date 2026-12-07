"""Embedding integration.

Talks to a Hugging Face Text Embeddings Inference (TEI) server (the `embeddings` service in
docker-compose) running a multilingual E5 model, so English and Bangla text both work.
"""

from functools import lru_cache
from typing import Protocol

import httpx

from app.core.config import get_settings
from app.core.exceptions import ServiceUnavailableError


class EmbeddingClient(Protocol):
    async def embed_passages(self, texts: list[str]) -> list[list[float]]: ...

    async def embed_query(self, text: str) -> list[float]: ...


class TEIEmbeddingClient:
    # E5 models expect these prefixes to tell queries and documents apart.
    QUERY_PREFIX = "query: "
    PASSAGE_PREFIX = "passage: "

    def __init__(self, base_url: str, timeout: float = 30.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    async def _embed(self, inputs: list[str]) -> list[list[float]]:
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    f"{self.base_url}/embed",
                    json={"inputs": inputs, "normalize": True, "truncate": True},
                )
                response.raise_for_status()
                return response.json()
        except (httpx.HTTPError, ValueError):
            raise ServiceUnavailableError("The embedding service is unavailable.") from None

    async def embed_passages(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors: list[list[float]] = []
        for start in range(0, len(texts), 32):  # keep request sizes small
            batch = [self.PASSAGE_PREFIX + t for t in texts[start : start + 32]]
            vectors.extend(await self._embed(batch))
        return vectors

    async def embed_query(self, text: str) -> list[float]:
        return (await self._embed([self.QUERY_PREFIX + text]))[0]


@lru_cache
def get_embedding_client() -> EmbeddingClient:
    return TEIEmbeddingClient(get_settings().embedding_base_url)
