import asyncio
import logging
from datetime import datetime, timezone
from typing import Dict, Any, Optional

from backend.storage.clickhouse_store import ClickHouseStore
from backend.aggregator import AggregationEngine

logger = logging.getLogger(__name__)


class MetricsReporter:
    def __init__(self, clickhouse: ClickHouseStore, aggregator: AggregationEngine):
        self._clickhouse = clickhouse
        self._aggregator = aggregator
        self._cached_realtime: Optional[Dict[str, Any]] = None
        self._cache_ts: Optional[datetime] = None
        self._CACHE_TTL_SECONDS = 2.0

    async def get_realtime_snapshot(self) -> Dict[str, Any]:
        now = datetime.now(timezone.utc)
        if (
            self._cached_realtime is not None
            and self._cache_ts is not None
            and (now - self._cache_ts).total_seconds() < self._CACHE_TTL_SECONDS
        ):
            return self._cached_realtime

        loop = asyncio.get_running_loop()
        concurrent = await loop.run_in_executor(
            None, self._clickhouse.get_concurrent_viewers, 5
        )
        avg_bitrate = await loop.run_in_executor(
            None, self._clickhouse.get_avg_bitrate, 5
        )
        rebuffer_rate = await loop.run_in_executor(
            None, self._clickhouse.get_rebuffer_rate, 5
        )
        error_rate = await loop.run_in_executor(
            None, self._clickhouse.get_error_rate, 5
        )
        quality_dist = await loop.run_in_executor(
            None, self._clickhouse.get_quality_distribution, 5
        )
        bitrate_region = await loop.run_in_executor(
            None, self._clickhouse.get_bitrate_by_region, 5
        )
        bitrate_device = await loop.run_in_executor(
            None, self._clickhouse.get_bitrate_by_device, 5
        )
        bitrate_isp = await loop.run_in_executor(
            None, self._clickhouse.get_bitrate_by_isp, 5
        )
        p95_buf = await loop.run_in_executor(
            None, self._clickhouse.get_p95_buffer_duration, 5
        )
        errors_5min = await loop.run_in_executor(
            None, self._clickhouse.get_errors_last_5min
        )
        bitrate_timeline = await loop.run_in_executor(
            None, self._clickhouse.get_bitrate_timeline, 1
        )
        device_isp_matrix = await loop.run_in_executor(
            None, self._clickhouse.get_device_isp_matrix, 60
        )

        latest = self._aggregator.get_latest_metrics()
        alerts = self._aggregator.compute_alerts(latest) if latest else []

        snapshot = {
            "timestamp": now.isoformat(),
            "concurrent_viewers": concurrent,
            "avg_bitrate_kbps": round(avg_bitrate, 1),
            "rebuffer_rate": round(rebuffer_rate, 4),
            "error_rate": round(error_rate, 4),
            "p95_buffer_duration": round(p95_buf, 2),
            "quality_distribution": quality_dist,
            "bitrate_by_region": {k: round(v, 1) for k, v in bitrate_region.items()},
            "bitrate_by_device": {k: round(v, 1) for k, v in bitrate_device.items()},
            "bitrate_by_isp": {k: round(v, 1) for k, v in bitrate_isp.items()},
            "errors_last_5min": errors_5min,
            "bitrate_timeline": bitrate_timeline,
            "device_isp_matrix": device_isp_matrix,
            "alerts": alerts,
        }

        self._cached_realtime = snapshot
        self._cache_ts = now
        return snapshot

    async def get_concurrent_viewers(self) -> Dict[str, Any]:
        loop = asyncio.get_running_loop()
        val = await loop.run_in_executor(None, self._clickhouse.get_concurrent_viewers, 5)
        return {"concurrent_viewers": val, "window_minutes": 5}

    async def get_quality_distribution(self) -> Dict[str, Any]:
        loop = asyncio.get_running_loop()
        val = await loop.run_in_executor(None, self._clickhouse.get_quality_distribution, 5)
        return {"quality_distribution": val, "window_minutes": 5}

    async def get_errors_last_5min(self) -> Dict[str, Any]:
        loop = asyncio.get_running_loop()
        val = await loop.run_in_executor(None, self._clickhouse.get_errors_last_5min)
        return {"errors": val, "window_minutes": 5}

    async def get_bitrate_by_region(self) -> Dict[str, Any]:
        loop = asyncio.get_running_loop()
        val = await loop.run_in_executor(None, self._clickhouse.get_bitrate_by_region, 5)
        return {"bitrate_by_region": {k: round(v, 1) for k, v in val.items()}}
