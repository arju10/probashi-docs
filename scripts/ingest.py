"""Chunk, embed and store every Markdown file in data/knowledge/ into pgvector.

    python -m scripts.ingest            # all files
    python -m scripts.ingest path.md    # specific files

Safe to re-run: each file replaces its previous chunks.
"""

import asyncio
import os
import sys
import time
from pathlib import Path

from app.core.database import SessionLocal, engine
from app.core.exceptions import ServiceUnavailableError
from app.integrations.embeddings import EmbeddingClient, get_embedding_client
from app.modules.knowledge.repositories import KnowledgeRepository
from app.modules.knowledge.services import KnowledgeService

KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "data" / "knowledge"


def _title(text: str, fallback: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return fallback


async def wait_for_embeddings(
    embeddings: EmbeddingClient, timeout: float = 900.0, interval: float = 5.0, sleep=asyncio.sleep
) -> None:
    """Block until the embedding service answers a real request.

    On the first start the service downloads its model (a few hundred MB), which can take minutes,
    so retrying here is normal. A real request is used as the readiness check on purpose: it does not
    depend on a health URL or on tools being present inside the embedding container.
    """
    deadline = time.monotonic() + timeout
    attempt = 0
    while True:
        attempt += 1
        try:
            await embeddings.embed_query("ready check")
            return
        except ServiceUnavailableError:
            if time.monotonic() >= deadline:
                raise
            if attempt == 1 or attempt % 6 == 0:
                print("waiting for the embedding service (the first start downloads the model)...", flush=True)
            await sleep(interval)


async def main(paths: list[Path]) -> None:
    embeddings = get_embedding_client()
    await wait_for_embeddings(embeddings, timeout=float(os.environ.get("INGEST_WAIT_SECONDS", "900")))
    async with SessionLocal() as session:
        service = KnowledgeService(KnowledgeRepository(session), embeddings)
        for path in paths:
            text = path.read_text(encoding="utf-8")
            stored = await service.ingest_text(source=path.name, title=_title(text, path.stem), text=text)
            print(f"ingested {path.name}: {stored} chunks")
    await engine.dispose()


if __name__ == "__main__":
    files = [Path(p) for p in sys.argv[1:]] or sorted(KNOWLEDGE_DIR.glob("*.md"))
    if not files:
        sys.exit(f"No Markdown files found in {KNOWLEDGE_DIR}")
    asyncio.run(main(files))
