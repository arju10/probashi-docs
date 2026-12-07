import pytest

from app.core.exceptions import ServiceUnavailableError
from scripts.ingest import wait_for_embeddings


class FlakyEmbeddings:
    """Fails the first `failures` calls, like an embedding service that is still downloading its model."""

    def __init__(self, failures: int) -> None:
        self.failures, self.calls = failures, 0

    async def embed_query(self, text):
        self.calls += 1
        if self.calls <= self.failures:
            raise ServiceUnavailableError("starting")
        return [0.0]


async def test_waits_until_the_service_answers():
    naps: list[float] = []

    async def fake_sleep(seconds):
        naps.append(seconds)

    client = FlakyEmbeddings(failures=3)
    await wait_for_embeddings(client, timeout=60, interval=5, sleep=fake_sleep)
    assert client.calls == 4 and naps == [5, 5, 5]


async def test_gives_up_after_the_timeout():
    async def fake_sleep(seconds):
        return None

    with pytest.raises(ServiceUnavailableError):
        await wait_for_embeddings(FlakyEmbeddings(failures=10**9), timeout=0, interval=0, sleep=fake_sleep)
