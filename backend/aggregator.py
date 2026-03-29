import asyncio
import logging
import statistics
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
from collections import defaultdict

from backend.models import StreamingEvent, AggregatedMetrics
from backend.buffer import CircularBuffer
from backend.storage.clickhouse_store import ClickHouseStore

logger = logging.getLogger(__name__)


def _quality_label(bitrate_kbps: int) -> str:
    if bitrate_kbps >= 15000:
        return "4K"
    if bitrate_kbps >= 8000:
        return "1080p"
    if bitrate_kbps >= 4000:
        return "720p"
    if bitrate_kbps >= 1500:
        return "480p"
    return "Low"


def _compute_p95(values: List[float]) -> float:
    if not values:
        return 0.0
    sorted_vals = sorted(values)
    idx = int(len(sorted_vals) * 0.95)
    return sorted_vals[min(idx, len(sorted_vals) - 1)]


class AggregationEngine:
    def __init__(self, buffer: CircularBuffer, clickhouse: ClickHouseStore):
        self._buffer = buffer
        self._clickhouse = clickhouse
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._latest_metrics: Optional[AggregatedMetrics] = None
        self._window_events: List[StreamingEvent] = []
        self._window_start = datetime.now(timezone.utc)
        self._WINDOW_SECONDS = 300
        self._POLL_INTERVAL = 0.1

    async def start(self):
        self._running = True
        self._task = asyncio.create_task(self._run_loop())
        logger.info("AggregationEngine started")

    async def stop(self):
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _run_loop(self):
        while self._running:
            try:
                events = await self._buffer.drain()
                if events:
                    self._window_events.extend(events)
                    await self._flush_to_clickhouse(events)

                now = datetime.now(timezone.utc)
                elapsed = (now - self._window_start).total_seconds()
                if elapsed >= self._WINDOW_SECONDS:
                    if self._window_events:
                        metrics = self._compute_metrics(self._window_events, self._window_start, now)
                        self._latest_metrics = metrics
                        self._window_events = []
                    self._window_start = now

                await asyncio.sleep(self._POLL_INTERVAL)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.error("Aggregation loop error: %s", exc, exc_info=True)
                await asyncio.sleep(1.0)

    async def _flush_to_clickhouse(self, events: List[StreamingEvent]):
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, self._clickhouse.insert_events, events)

    def _compute_metrics(
        self,
        events: List[StreamingEvent],
        window_start: datetime,
        window_end: datetime,
    ) -> AggregatedMetrics:
        if not events:
            return AggregatedMetrics(
                window_start=window_start,
                window_end=window_end,
                concurrent_viewers=0,
                avg_bitrate_kbps=0.0,
                rebuffer_rate=0.0,
                error_rate=0.0,
                p95_buffer_duration=0.0,
                quality_distribution={},
                bitrate_by_region={},
                bitrate_by_device={},
                bitrate_by_isp={},
            )

        unique_clients = len({e.client_id for e in events})
        bitrates = [e.bitrate_kbps for e in events]
        avg_bitrate = sum(bitrates) / len(bitrates)
        rebuffer_count = sum(1 for e in events if e.rebuffer_count > 0)
        error_count = sum(1 for e in events if e.errors)
        buffer_durations = [e.buffer_duration_sec for e in events]
        p95_buf = _compute_p95(buffer_durations)

        quality_counts: Dict[str, int] = defaultdict(int)
        for e in events:
            quality_counts[_quality_label(e.bitrate_kbps)] += 1

        total = len(events)
        quality_dist = {k: quality_counts[k] / total for k in ["4K", "1080p", "720p", "480p", "Low"]}

        region_bitrates: Dict[str, List[float]] = defaultdict(list)
        device_bitrates: Dict[str, List[float]] = defaultdict(list)
        isp_bitrates: Dict[str, List[float]] = defaultdict(list)

        for e in events:
            region_bitrates[e.region].append(e.bitrate_kbps)
            device_bitrates[e.device].append(e.bitrate_kbps)
            isp_bitrates[e.isp].append(e.bitrate_kbps)

        return AggregatedMetrics(
            window_start=window_start,
            window_end=window_end,
            concurrent_viewers=unique_clients,
            avg_bitrate_kbps=avg_bitrate,
            rebuffer_rate=rebuffer_count / total,
            error_rate=error_count / total,
            p95_buffer_duration=p95_buf,
            quality_distribution=quality_dist,
            bitrate_by_region={r: sum(v) / len(v) for r, v in region_bitrates.items()},
            bitrate_by_device={d: sum(v) / len(v) for d, v in device_bitrates.items()},
            bitrate_by_isp={i: sum(v) / len(v) for i, v in isp_bitrates.items()},
        )

    def get_latest_metrics(self) -> Optional[AggregatedMetrics]:
        return self._latest_metrics

    def compute_alerts(self, metrics: AggregatedMetrics) -> List[Dict[str, Any]]:
        alerts = []
        now = datetime.now(timezone.utc)

        if metrics.rebuffer_rate > 0.05:
            alerts.append(
                {
                    "alert_type": "high_rebuffer_rate",
                    "severity": "warning",
                    "message": f"Rebuffer rate {metrics.rebuffer_rate:.1%} exceeds 5% threshold",
                    "value": metrics.rebuffer_rate,
                    "threshold": 0.05,
                    "timestamp": now.isoformat(),
                }
            )
        if metrics.error_rate > 0.02:
            alerts.append(
                {
                    "alert_type": "high_error_rate",
                    "severity": "critical",
                    "message": f"Error rate {metrics.error_rate:.1%} exceeds 2% threshold",
                    "value": metrics.error_rate,
                    "threshold": 0.02,
                    "timestamp": now.isoformat(),
                }
            )
        low_quality = metrics.quality_distribution.get("480p", 0) + metrics.quality_distribution.get("Low", 0)
        if low_quality > 0.3:
            alerts.append(
                {
                    "alert_type": "low_quality_stream",
                    "severity": "warning",
                    "message": f"{low_quality:.1%} of streams below 720p",
                    "value": low_quality,
                    "threshold": 0.3,
                    "timestamp": now.isoformat(),
                }
            )
        if metrics.avg_bitrate_kbps < 4000:
            alerts.append(
                {
                    "alert_type": "low_avg_bitrate",
                    "severity": "warning",
                    "message": f"Average bitrate {metrics.avg_bitrate_kbps:.0f} kbps below 720p threshold",
                    "value": metrics.avg_bitrate_kbps,
                    "threshold": 4000,
                    "timestamp": now.isoformat(),
                }
            )
        return alerts
