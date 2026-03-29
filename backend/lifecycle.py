import asyncio
import logging
from datetime import datetime, timezone, timedelta
from typing import Optional

from backend.storage.clickhouse_store import ClickHouseStore
from backend.storage.postgres_store import PostgresStore
from backend.storage.cold_store import ColdStore

logger = logging.getLogger(__name__)


class LifecycleManager:
    def __init__(
        self,
        clickhouse: ClickHouseStore,
        postgres: PostgresStore,
        cold: ColdStore,
    ):
        self._clickhouse = clickhouse
        self._postgres = postgres
        self._cold = cold
        self._running = False
        self._hot_to_warm_task: Optional[asyncio.Task] = None
        self._warm_to_cold_task: Optional[asyncio.Task] = None

    async def start(self):
        self._running = True
        self._hot_to_warm_task = asyncio.create_task(self._hot_to_warm_loop())
        self._warm_to_cold_task = asyncio.create_task(self._warm_to_cold_loop())
        logger.info("LifecycleManager started")

    async def stop(self):
        self._running = False
        for task in [self._hot_to_warm_task, self._warm_to_cold_task]:
            if task:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

    async def _hot_to_warm_loop(self):
        while self._running:
            try:
                await asyncio.sleep(3600)
                await self._run_hot_to_warm()
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.error("hot->warm error: %s", exc, exc_info=True)

    async def _warm_to_cold_loop(self):
        while self._running:
            try:
                now = datetime.now(timezone.utc)
                target = now.replace(hour=1, minute=0, second=0, microsecond=0)
                if now >= target:
                    target += timedelta(days=1)
                wait_seconds = (target - now).total_seconds()
                await asyncio.sleep(wait_seconds)
                await self._run_warm_to_cold()
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.error("warm->cold error: %s", exc, exc_info=True)

    async def _run_hot_to_warm(self):
        loop = asyncio.get_running_loop()
        cutoff = datetime.now(timezone.utc) - timedelta(hours=1)
        logger.info("hot->warm archival: cutoff=%s", cutoff.isoformat())

        events = await loop.run_in_executor(
            None, self._clickhouse.get_events_for_archival, cutoff
        )
        if not events:
            logger.info("hot->warm: no events to archive")
            return

        inserted = await loop.run_in_executor(
            None, self._postgres.insert_raw_events_batch, events
        )

        await loop.run_in_executor(
            None, self._compute_and_store_hourly_aggregate, events, cutoff
        )

        await loop.run_in_executor(
            None, self._clickhouse.delete_events_before, cutoff
        )

        logger.info("hot->warm: moved %d events", inserted)

    def _compute_and_store_hourly_aggregate(self, events: list, window_start: datetime):
        if not events:
            return
        window_end = window_start + timedelta(hours=1)
        bitrates = [e["bitrate_kbps"] for e in events]
        rebuffer_count = sum(1 for e in events if e["rebuffer_count"] > 0)
        error_count = sum(1 for e in events if e["errors"])
        buffer_durs = sorted(e["buffer_duration_sec"] for e in events)
        total = len(events)
        p95_idx = int(total * 0.95)
        p95_buf = buffer_durs[min(p95_idx, total - 1)]

        def q_frac(pred):
            return sum(1 for e in events if pred(e["bitrate_kbps"])) / total

        record = {
            "window_start": window_start,
            "window_end": window_end,
            "region": "ALL",
            "device": "ALL",
            "isp": "ALL",
            "concurrent_viewers": len({e["client_id"] for e in events}),
            "avg_bitrate_kbps": sum(bitrates) / total,
            "rebuffer_rate": rebuffer_count / total,
            "error_rate": error_count / total,
            "p95_buffer_duration": p95_buf,
            "quality_4k": q_frac(lambda b: b >= 15000),
            "quality_1080p": q_frac(lambda b: 8000 <= b < 15000),
            "quality_720p": q_frac(lambda b: 4000 <= b < 8000),
            "quality_480p": q_frac(lambda b: 1500 <= b < 4000),
            "quality_low": q_frac(lambda b: b < 1500),
            "event_count": total,
        }
        self._postgres.insert_hourly_aggregate(record)

    async def _run_warm_to_cold(self):
        loop = asyncio.get_running_loop()
        cutoff = datetime.now(timezone.utc) - timedelta(days=30)
        logger.info("warm->cold archival: cutoff=%s", cutoff.isoformat())

        events = await loop.run_in_executor(
            None, self._postgres.get_warm_events_for_archival, cutoff
        )
        if not events:
            logger.info("warm->cold: no events to archive")
            return

        await loop.run_in_executor(None, self._cold.write_events, events, "postgres")

        deleted = await loop.run_in_executor(
            None, self._postgres.purge_old_data, 90
        )
        logger.info("warm->cold: archived %d events, purged %d old records", len(events), deleted)

    async def force_hot_to_warm(self):
        await self._run_hot_to_warm()

    async def force_warm_to_cold(self):
        await self._run_warm_to_cold()
