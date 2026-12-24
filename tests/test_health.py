import pytest
from httpx import ASGITransport, AsyncClient

from app.core import rate_limit
from app.main import app


@pytest.mark.asyncio
async def test_health() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_general_rate_limit(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    assert (await client.get("/health")).status_code == 200
    monkeypatch.setitem(rate_limit._hits, "all:127.0.0.1", 2999)

    # rotas sem limite próprio, de módulos diferentes, somam na mesma conta
    assert (await client.get("/health")).status_code == 200
    assert (await client.get("/companies")).status_code == 429

    transport = ASGITransport(app=app, client=("10.0.0.2", 123))
    async with AsyncClient(transport=transport, base_url="http://test") as other_ip:
        assert (await other_ip.get("/health")).status_code == 200
