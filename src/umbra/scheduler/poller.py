"""Poller: cada N segundos, para cada mercado del universo descarga snapshot
desde Gamma y lo persiste en book_snapshots.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select

from umbra.cache.book_cache import CachedBook, now_iso, set_book
from umbra.config import settings
from umbra.db.models import BookSnapshot, MarketActive
from umbra.db.session import get_sessionmaker
from umbra.engine.orchestrator import evaluate_market
from umbra.logging import get_logger
from umbra.polymarket.client import GammaClient
from umbra.polymarket.schemas import GammaMarket

log = get_logger("umbra.poller")


def _dec(v: float | None) -> Decimal | None:
    return None if v is None else Decimal(str(v))


def _to_snapshot(condition_id: str, m: GammaMarket) -> BookSnapshot:
    return BookSnapshot(
        market_id=condition_id,
        ts=datetime.now(timezone.utc),
        best_bid=_dec(m.best_bid),
        best_ask=_dec(m.best_ask),
        last_trade_price=_dec(m.last_trade_price),
        spread=_dec(m.spread),
        liquidity_num=_dec(m.liquidity_num),
        volume_24hr=_dec(m.volume_24hr),
        active=m.active,
        accepting_orders=m.accepting_orders,
    )


async def poll_once() -> int:
    sm = get_sessionmaker()
    async with sm() as session:
        result = await session.execute(
            select(MarketActive.condition_id).order_by(MarketActive.rank)
        )
        condition_ids = [row[0] for row in result.all()]

    if not condition_ids:
        log.warning("poller.empty_universe")
        return 0

    written = 0
    fetched: list[tuple[str, GammaMarket]] = []
    async with GammaClient(base_url=settings.polymarket_gamma_url) as client:
        async with sm() as session:
            for cid in condition_ids:
                try:
                    market = await client.get_market_by_condition_id(cid)
                except Exception as exc:
                    log.warning("poller.fetch_failed", condition_id=cid, error=repr(exc))
                    continue
                if market is None:
                    continue
                session.add(_to_snapshot(cid, market))
                fetched.append((cid, market))
                written += 1
            await session.commit()

    cached = 0
    for cid, m in fetched:
        try:
            await set_book(
                CachedBook(
                    condition_id=cid,
                    ts=now_iso(),
                    best_bid=m.best_bid,
                    best_ask=m.best_ask,
                    last_trade_price=m.last_trade_price,
                    spread=m.spread,
                    liquidity_num=m.liquidity_num,
                    volume_24hr=m.volume_24hr,
                )
            )
            cached += 1
        except Exception as exc:
            log.warning("poller.cache_failed", condition_id=cid, error=repr(exc))

    signals_emitted = 0
    async with sm() as session:
        for cid, _ in fetched:
            try:
                sig = await evaluate_market(session, cid)
                if sig is not None and sig.accepted:
                    signals_emitted += 1
            except Exception as exc:
                log.warning(
                    "poller.evaluate_failed", condition_id=cid, error=repr(exc)
                )
        await session.commit()

    log.info(
        "poller.tick",
        written=written,
        cached=cached,
        signals=signals_emitted,
        universe_size=len(condition_ids),
    )
    return written


async def poller_loop(stop_event: asyncio.Event) -> None:
    while not stop_event.is_set():
        try:
            await poll_once()
        except Exception as exc:
            log.error("poller.tick_failed", error=repr(exc))
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=settings.poll_interval_sec)
        except asyncio.TimeoutError:
            continue
