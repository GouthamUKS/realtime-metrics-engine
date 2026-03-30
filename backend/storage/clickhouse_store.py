import os
import logging
import threading
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
from clickhouse_driver import Client
from backend.models import StreamingEvent

logger = logging.getLogger(__name__)


class ClickHouseStore:
    def __init__(self):
        self._host = os.getenv("CLICKHOUSE_HOST", "localhost")
        self._port = int(os.getenv("CLICKHOUSE_PORT", "9000"))
        self._db = os.getenv("CLICKHOUSE_DB", "streaming")
        self._user = os.getenv("CLICKHOUSE_USER", "default")
        self._password = os.getenv("CLICKHOUSE_PASSWORD", "")
        self._client: Optional[Client] = None
        self._lock = threading.Lock()

    def connect(self):
        self._client = Client(
            host=self._host,
            port=self._port,
            database=self._db,
            user=self._user,
            password=self._password,
            connect_timeout=10,
            send_receive_timeout=30,
            settings={"use_numpy": False},
        )
        self._create_tables()

    def _create_tables(self):
        self._client.execute(f"CREATE DATABASE IF NOT EXISTS {self._db}")

        self._client.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {self._db}.streaming_events (
                timestamp          DateTime64(3, 'UTC'),
                client_id          LowCardinality(String),
                session_id         String,
                bitrate_kbps       UInt32,
                buffer_duration_sec Float32,
                rebuffer_count     UInt8,
                errors             Array(String),
                playback_position_sec Float32,
                device             LowCardinality(String),
                os                 LowCardinality(String),
                isp                LowCardinality(String),
                region             LowCardinality(String),
                date               Date MATERIALIZED toDate(timestamp)
            )
            ENGINE = MergeTree()
            PARTITION BY toYYYYMM(timestamp)
            ORDER BY (timestamp, client_id, session_id)
            TTL date + INTERVAL 3 DAY
            SETTINGS index_granularity = 8192
            """
        )

        self._client.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {self._db}.live_metrics (
                window_start       DateTime64(3, 'UTC'),
                window_end         DateTime64(3, 'UTC'),
                concurrent_viewers UInt32,
                avg_bitrate_kbps   Float32,
                rebuffer_rate      Float32,
                error_rate         Float32,
                p95_buffer_duration Float32,
                quality_4k         Float32,
                quality_1080p      Float32,
                quality_720p       Float32,
                quality_480p       Float32,
                quality_low        Float32
            )
            ENGINE = ReplacingMergeTree()
            ORDER BY window_start
            TTL toDate(window_start) + INTERVAL 3 DAY
            SETTINGS index_granularity = 8192
            """
        )

    def insert_events(self, events: List[StreamingEvent]) -> int:
        if not events:
            return 0
        rows = [
            {
                "timestamp": e.timestamp.replace(tzinfo=None),
                "client_id": e.client_id,
                "session_id": e.session_id,
                "bitrate_kbps": e.bitrate_kbps,
                "buffer_duration_sec": e.buffer_duration_sec,
                "rebuffer_count": e.rebuffer_count,
                "errors": e.errors,
                "playback_position_sec": e.playback_position_sec,
                "device": e.device,
                "os": e.os,
                "isp": e.isp,
                "region": e.region,
            }
            for e in events
        ]
        with self._lock:
            self._client.execute(
                f"INSERT INTO {self._db}.streaming_events VALUES",
                rows,
            )
        return len(rows)

    def get_concurrent_viewers(self, window_minutes: int = 5) -> int:
        with self._lock:
            result = self._client.execute(
                f"""
                SELECT uniqExact(client_id)
                FROM {self._db}.streaming_events
                WHERE timestamp >= now() - INTERVAL {window_minutes} MINUTE
                """
            )
        return result[0][0] if result else 0

    def get_avg_bitrate(self, window_minutes: int = 5) -> float:
        with self._lock:
            result = self._client.execute(
                f"""
                SELECT avg(bitrate_kbps)
                FROM {self._db}.streaming_events
                WHERE timestamp >= now() - INTERVAL {window_minutes} MINUTE
                """
            )
        return float(result[0][0] or 0)

    def get_rebuffer_rate(self, window_minutes: int = 5) -> float:
        with self._lock:
            result = self._client.execute(
                f"""
                SELECT
                    countIf(rebuffer_count > 0) / count() AS rebuffer_rate
                FROM {self._db}.streaming_events
                WHERE timestamp >= now() - INTERVAL {window_minutes} MINUTE
                """
            )
        return float(result[0][0] or 0)

    def get_error_rate(self, window_minutes: int = 5) -> float:
        with self._lock:
            result = self._client.execute(
                f"""
                SELECT
                    countIf(length(errors) > 0) / count() AS error_rate
                FROM {self._db}.streaming_events
                WHERE timestamp >= now() - INTERVAL {window_minutes} MINUTE
                """
            )
        return float(result[0][0] or 0)

    def get_quality_distribution(self, window_minutes: int = 5) -> Dict[str, float]:
        with self._lock:
            result = self._client.execute(
                f"""
                SELECT
                    countIf(bitrate_kbps >= 15000) / count() AS q4k,
                    countIf(bitrate_kbps >= 8000 AND bitrate_kbps < 15000) / count() AS q1080p,
                    countIf(bitrate_kbps >= 4000 AND bitrate_kbps < 8000) / count() AS q720p,
                    countIf(bitrate_kbps >= 1500 AND bitrate_kbps < 4000) / count() AS q480p,
                    countIf(bitrate_kbps < 1500) / count() AS qlow
                FROM {self._db}.streaming_events
                WHERE timestamp >= now() - INTERVAL {window_minutes} MINUTE
                """
            )
        if not result:
            return {"4K": 0, "1080p": 0, "720p": 0, "480p": 0, "Low": 0}
        row = result[0]
        return {
            "4K": float(row[0] or 0),
            "1080p": float(row[1] or 0),
            "720p": float(row[2] or 0),
            "480p": float(row[3] or 0),
            "Low": float(row[4] or 0),
        }

    def get_bitrate_by_region(self, window_minutes: int = 5) -> Dict[str, float]:
        with self._lock:
            result = self._client.execute(
                f"""
                SELECT region, avg(bitrate_kbps)
                FROM {self._db}.streaming_events
                WHERE timestamp >= now() - INTERVAL {window_minutes} MINUTE
                GROUP BY region ORDER BY region
                """
            )
        return {row[0]: float(row[1]) for row in result}

    def get_bitrate_by_device(self, window_minutes: int = 5) -> Dict[str, float]:
        with self._lock:
            result = self._client.execute(
                f"""
                SELECT device, avg(bitrate_kbps)
                FROM {self._db}.streaming_events
                WHERE timestamp >= now() - INTERVAL {window_minutes} MINUTE
                GROUP BY device ORDER BY device
                """
            )
        return {row[0]: float(row[1]) for row in result}

    def get_bitrate_by_isp(self, window_minutes: int = 5) -> Dict[str, float]:
        with self._lock:
            result = self._client.execute(
                f"""
                SELECT isp, avg(bitrate_kbps)
                FROM {self._db}.streaming_events
                WHERE timestamp >= now() - INTERVAL {window_minutes} MINUTE
                GROUP BY isp ORDER BY isp
                """
            )
        return {row[0]: float(row[1]) for row in result}

    def get_p95_buffer_duration(self, window_minutes: int = 5) -> float:
        with self._lock:
            result = self._client.execute(
                f"""
                SELECT quantile(0.95)(buffer_duration_sec)
                FROM {self._db}.streaming_events
                WHERE timestamp >= now() - INTERVAL {window_minutes} MINUTE
                """
            )
        return float(result[0][0] or 0)

    def get_errors_last_5min(self) -> List[Dict[str, Any]]:
        with self._lock:
            result = self._client.execute(
                f"""
                SELECT arrayJoin(errors) AS error_type, region, count() AS cnt
                FROM {self._db}.streaming_events
                WHERE timestamp >= now() - INTERVAL 5 MINUTE AND length(errors) > 0
                GROUP BY error_type, region ORDER BY cnt DESC LIMIT 100
                """
            )
        return [{"error_type": r[0], "region": r[1], "count": r[2]} for r in result]

    def get_bitrate_timeline(self, hours: int = 1) -> List[Dict[str, Any]]:
        with self._lock:
            result = self._client.execute(
                f"""
                SELECT toStartOfMinute(timestamp) AS minute, region, avg(bitrate_kbps) AS avg_bitrate
                FROM {self._db}.streaming_events
                WHERE timestamp >= now() - INTERVAL {hours} HOUR
                GROUP BY minute, region ORDER BY minute, region
                """
            )
        return [{"minute": r[0].isoformat(), "region": r[1], "avg_bitrate": float(r[2])} for r in result]

    def get_device_isp_matrix(self, window_minutes: int = 60) -> List[Dict[str, Any]]:
        with self._lock:
            result = self._client.execute(
                f"""
                SELECT device, isp, avg(bitrate_kbps) AS avg_bitrate, count() AS event_count
                FROM {self._db}.streaming_events
                WHERE timestamp >= now() - INTERVAL {window_minutes} MINUTE
                GROUP BY device, isp ORDER BY device, isp
                """
            )
        return [{"device": r[0], "isp": r[1], "avg_bitrate": float(r[2]), "event_count": r[3]} for r in result]

    def get_events_for_archival(self, before: datetime) -> List[Dict[str, Any]]:
        with self._lock:
            result = self._client.execute(
                f"SELECT * FROM {self._db}.streaming_events WHERE timestamp < %(before)s ORDER BY timestamp",
                {"before": before.replace(tzinfo=None)},
            )
        columns = [
            "timestamp", "client_id", "session_id", "bitrate_kbps",
            "buffer_duration_sec", "rebuffer_count", "errors",
            "playback_position_sec", "device", "os", "isp", "region",
        ]
        return [dict(zip(columns, row)) for row in result]

    def delete_events_before(self, before: datetime) -> None:
        with self._lock:
            self._client.execute(
                f"ALTER TABLE {self._db}.streaming_events DELETE WHERE timestamp < %(before)s",
                {"before": before.replace(tzinfo=None)},
            )

    def get_rca_sessions(
        self,
        device: Optional[str] = None,
        isp: Optional[str] = None,
        region: Optional[str] = None,
        max_bitrate: Optional[int] = None,
        hours: int = 24,
    ) -> List[Dict[str, Any]]:
        conditions = [f"timestamp >= now() - INTERVAL {hours} HOUR"]
        params: Dict[str, Any] = {}
        if device:
            conditions.append("device = %(device)s")
            params["device"] = device
        if isp:
            conditions.append("isp = %(isp)s")
            params["isp"] = isp
        if region:
            conditions.append("region = %(region)s")
            params["region"] = region
        if max_bitrate:
            conditions.append("bitrate_kbps <= %(max_bitrate)s")
            params["max_bitrate"] = max_bitrate
        where = " AND ".join(conditions)
        with self._lock:
            result = self._client.execute(
                f"""
                SELECT session_id, client_id, device, isp, region,
                    min(timestamp) AS session_start, max(timestamp) AS session_end,
                    avg(bitrate_kbps) AS avg_bitrate, max(rebuffer_count) AS max_rebuffers,
                    countIf(length(errors) > 0) AS error_events
                FROM {self._db}.streaming_events
                WHERE {where}
                GROUP BY session_id, client_id, device, isp, region
                ORDER BY session_start DESC LIMIT 200
                """,
                params,
            )
        columns = [
            "session_id", "client_id", "device", "isp", "region",
            "session_start", "session_end", "avg_bitrate", "max_rebuffers", "error_events",
        ]
        return [dict(zip(columns, row)) for row in result]

    def get_session_timeline(self, session_id: str) -> List[Dict[str, Any]]:
        with self._lock:
            result = self._client.execute(
                f"""
                SELECT timestamp, bitrate_kbps, buffer_duration_sec,
                    rebuffer_count, errors, playback_position_sec
                FROM {self._db}.streaming_events
                WHERE session_id = %(session_id)s ORDER BY timestamp
                """,
                {"session_id": session_id},
            )
        return [
            {
                "timestamp": r[0].isoformat(),
                "bitrate_kbps": r[1],
                "buffer_duration_sec": float(r[2]),
                "rebuffer_count": r[3],
                "errors": list(r[4]),
                "playback_position_sec": float(r[5]),
            }
            for r in result
        ]

    def close(self):
        if self._client:
            self._client.disconnect()
