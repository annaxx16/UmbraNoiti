"""Fix global: psycopg async no funciona con ProactorEventLoop de Windows.

Pytest-asyncio usaría el policy default si no lo cambiamos antes.

Además: autouse fixture que limpia los mercados sintéticos de tests previos
(prefijo `0xtest_`) antes de cada test, para evitar contaminación cuando un
test falla y deja residuos.
"""

import asyncio
import sys

import pytest_asyncio

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


@pytest_asyncio.fixture(autouse=True)
async def _wipe_synthetic_test_state():
    """Antes de cada test, borra cualquier residuo `0xtest_%` de runs anteriores.

    Después del test, repite la limpieza para no contaminar el siguiente.
    """
    from sqlalchemy import text

    from umbra.cache.redis_client import dispose as redis_dispose
    from umbra.db.session import get_sessionmaker

    sm = get_sessionmaker()

    async def _purge() -> None:
        async with sm() as session:
            await session.execute(
                text(
                    "DELETE FROM fills_paper WHERE market_id LIKE '0xtest_%' OR "
                    "signal_id IN (SELECT id FROM signals WHERE market_id LIKE '0xtest_%')"
                )
            )
            await session.execute(
                text("DELETE FROM portfolio_state WHERE market_id LIKE '0xtest_%'")
            )
            await session.execute(
                text("DELETE FROM signals WHERE market_id LIKE '0xtest_%'")
            )
            await session.execute(
                text("DELETE FROM outcomes WHERE market_id LIKE '0xtest_%'")
            )
            await session.execute(
                text("DELETE FROM book_snapshots WHERE market_id LIKE '0xtest_%'")
            )
            await session.execute(
                text("DELETE FROM markets WHERE condition_id LIKE '0xtest_%'")
            )
            await session.commit()

    await _purge()
    try:
        yield
    finally:
        await _purge()
        # Cerrar el cliente Redis atado a este loop antes de que pytest lo destruya
        await redis_dispose()
