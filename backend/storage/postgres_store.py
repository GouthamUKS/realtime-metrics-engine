import os
import json
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
import psycopg2
import psycopg2.extras
from psycopg2 import pool

logger = logging.getLogger(__name__)


class PostgresStore:
    def __init__(self):
        self._host = os.getenv("POSTGRES_HOST", "localhost")
        self._port = int(os.getenv("POSTGRES_PORT", "5432"))
        self._db = os.getenv("POSTGRES_DB", "streaming_warm")
        self._user = os.getenv("POSTGRES_USER", "streaming")
        self._password = os.getenv("POSTGRES_PASSWORD", "streaming_pass")
        self._pool: Optional[pool.ThreadedConnectionPool] = None

    def connect(self):
        self._pool = pool.ThreadedConnectionPool(
            minconn=2,
            maxconn=10,
            host=self._host,
            port=self._port,
            dbname=self._db,
            user=self._user,
            password=self._password,
            connect_timeout=10,
        )
        self._create_tables()

    def _get_conn(self):
        return self._pool.getconn()

    def _put_conn(self, conn):
        self._pool.putconn(conn)

    def _create_tables(self):
        conn = self._get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS hourly_aggregates (
                        id                  BIGSERIAL PRIMARY KEY,
                        window_start        TIMESTAMPTZ NOT NULL,
                        window_end          TIMESTAMPTZ NOT NULL,
                        region              VARCHAR(64),
                        device              VARCHAR(64),
                        isp                 VARCHAR(128),
                        concurrent_viewers  INTEGER,
                        avg_bitrate_kbps    REAL,
                        rebuffer_rate       REAL,
                        error_rate          REAL,
                        p95_buffer_duration REAL,
                        quality_4k          REAL,
                        quality_1080p       REAL,
                        quality_720p        REAL,
                        quality_480p        REAL,
                        quality_low         REAL,
                        event_count         INTEGER,
                        created_at          TIMESTAMPTZ DEFAULT NOW()
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE UNIQUE INDEX IF NOT EXISTS idx_hourly_agg_window
                    ON hourly_aggregates (window_start, window_end, region, device, isp)
                    """
                )
                cur.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_hourly_window_start
                    ON hourly_aggregates (window_start)
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS raw_events_warm (
                        id                    BIGSERIAL PRIMARY KEY,
                        event_timestamp       TIMESTAMPTZ NOT NULL,
                        client_id             VARCHAR(128) NOT NULL,
                        session_id            VARCHAR(256) NOT NULL,
                        bitrate_kbps          INTEGER,
                        buffer_duration_sec   REAL,
                        rebuffer_count        SMALLINT,
                        errors                JSONB,
                        playback_position_sec REAL,
                        device                VARCHAR(64),
                        os                    VARCHAR(64),
                        isp                   VARCHAR(128),
                        region                VARCHAR(64)
                    ) PARTITION BY RANGE (event_timestamp)
                    """
                )
                cur.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_raw_warm_ts
                    ON raw_events_warm (event_timestamp)
                    """
                )
                cur.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_raw_warm_session
                    ON raw_events_warm (session_id)
                    """
                )
                self._create_partitions(cur)
            conn.commit()
        finally:
            self._put_conn(conn)

    def _create_partitions(self, cur):
        now = datetime.utcnow()
        for offset in range(0, 95):
            d = now - timedelta(days=offset)
            start = d.replace(hour=0, minute=0, second=0, microsecond=0)
            end = start + timedelta(days=1)
            partition_name = f"raw_events_warm_{start.strftime('%Y%m%d')}"
            cur.execute(
                f"""
                CREATE TABLE IF NOT EXISTS {partition_name}
                PARTITION OF raw_events_warm
                FOR VALUES FROM ('{start.isoformat()}') TO ('{end.isoformat()}')
                """
            )

    def insert_hourly_aggregate(self, record: Dict[str, Any]) -> None:
        conn = self._get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO hourly_aggregates (
                        window_start, window_end, region, device, isp,
                        concurrent_viewers, avg_bitrate_kbps, rebuffer_rate,
                        error_rate, p95_buffer_duration,
                        quality_4k, quality_1080p, quality_720p, quality_480p, quality_low,
                        event_count
                    ) VALUES (
                        %(window_start)s, %(window_end)s, %(region)s, %(device)s, %(isp)s,
                        %(concurrent_viewers)s, %(avg_bitrate_kbps)s, %(rebuffer_rate)s,
                        %(error_rate)s, %(p95_buffer_duration)s,
                        %(quality_4k)s, %(quality_1080p)s, %(quality_720p)s, %(quality_480p)s, %(quality_low)s,
                        %(event_count)s
                    )
                    ON CONFLICT (window_start, window_end, region, device, isp)
                    DO UPDATE SET
                        concurrent_viewers  = EXCLUDED.concurrent_viewers,
                        avg_bitrate_kbps    = EXCLUDED.avg_bitrate_kbps,
                        rebuffer_rate       = EXCLUDED.rebuffer_rate,
                        error_rate          = EXCLUDED.error_rate,
                        p95_buffer_duration = EXCLUDED.p95_buffer_duration,
                        quality_4k          = EXCLUDED.quality_4k,
                        quality_1080p       = EXCLUDED.quality_1080p,
                        quality_720p        = EXCLUDED.quality_720p,
                        quality_480p        = EXCLUDED.quality_480p,
                        quality_low         = EXCLUDED.quality_low,
                        event_count         = EXCLUDED.event_count
                    """,
                    record,
                )
            conn.commit()
        finally:
            self._put_conn(conn)

    def insert_raw_events_batch(self, events: List[Dict[str, Any]]) -> int:
        if not events:
            return 0
        conn = self._get_conn()
        try:
            with conn.cursor() as cur:
                rows = [
                    (
                        e["timestamp"],
                        e["client_id"],
                        e["session_id"],
                        e["bitrate_kbps"],
                        e["buffer_duration_sec"],
                        e["rebuffer_count"],
                        json.dumps(e["errors"]),
                        e["playback_position_sec"],
                        e["device"],
                        e["os"],
                        e["isp"],
                        e["region"],
                    )
                    for e in events
                ]
                psycopg2.extras.execute_batch(
                    cur,
                    """
                    INSERT INTO raw_events_warm (
                        event_timestamp, client_id, session_id, bitrate_kbps,
                        buffer_duration_sec, rebuffer_count, errors,
                        playback_position_sec, device, os, isp, region
                    ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    """,
                    rows,
                    page_size=500,
                )
            conn.commit()
            return len(rows)
        finally:
            self._put_conn(conn)

    def get_bitrate_trends(self, days: int = 7, group_by: str = "region") -> List[Dict[str, Any]]:
        allowed = {"region", "device", "isp"}
        col = group_by if group_by in allowed else "region"
        conn = self._get_conn()
        try:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    f"""
                    SELECT
                        date_trunc('hour', window_start) AS hour,
                        {col},
                        AVG(avg_bitrate_kbps) AS avg_bitrate,
                        SUM(event_count) AS total_events
                    FROM hourly_aggregates
                    WHERE window_start >= NOW() - INTERVAL '{days} days'
                    GROUP BY hour, {col}
                    ORDER BY hour, {col}
                    """
                )
                return [dict(r) for r in cur.fetchall()]
        finally:
            self._put_conn(conn)

    def get_quality_trends(self, days: int = 7) -> List[Dict[str, Any]]:
        conn = self._get_conn()
        try:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    f"""
                    SELECT
                        date_trunc('hour', window_start) AS hour,
                        AVG(quality_4k)    AS quality_4k,
                        AVG(quality_1080p) AS quality_1080p,
                        AVG(quality_720p)  AS quality_720p,
                        AVG(quality_480p)  AS quality_480p,
                        AVG(quality_low)   AS quality_low
                    FROM hourly_aggregates
                    WHERE window_start >= NOW() - INTERVAL '{days} days'
                    GROUP BY hour
                    ORDER BY hour
                    """
                )
                return [dict(r) for r in cur.fetchall()]
        finally:
            self._put_conn(conn)

    def get_rebuffer_cohorts(self, days: int = 30) -> List[Dict[str, Any]]:
        conn = self._get_conn()
        try:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    f"""
                    SELECT
                        CASE
                            WHEN rebuffer_count = 0 THEN '0 rebuffers'
                            WHEN rebuffer_count BETWEEN 1 AND 3 THEN '1-3 rebuffers'
                            ELSE '4+ rebuffers'
                        END AS cohort,
                        COUNT(DISTINCT session_id) AS session_count,
                        AVG(bitrate_kbps) AS avg_bitrate,
                        AVG(buffer_duration_sec) AS avg_buffer
                    FROM raw_events_warm
                    WHERE event_timestamp >= NOW() - INTERVAL '{days} days'
                    GROUP BY cohort
                    ORDER BY cohort
                    """
                )
                return [dict(r) for r in cur.fetchall()]
        finally:
            self._put_conn(conn)

    def get_error_breakdown(self, days: int = 7) -> List[Dict[str, Any]]:
        conn = self._get_conn()
        try:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    f"""
                    SELECT
                        date_trunc('hour', event_timestamp) AS hour,
                        jsonb_array_elements_text(errors) AS error_type,
                        COUNT(*) AS error_count
                    FROM raw_events_warm
                    WHERE event_timestamp >= NOW() - INTERVAL '{days} days'
                      AND jsonb_array_length(errors) > 0
                    GROUP BY hour, error_type
                    ORDER BY hour, error_count DESC
                    """
                )
                return [dict(r) for r in cur.fetchall()]
        finally:
            self._put_conn(conn)

    def get_user_experience_summary(self, days: int = 7) -> Dict[str, Any]:
        conn = self._get_conn()
        try:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    f"""
                    SELECT
                        COUNT(DISTINCT session_id) AS total_sessions,
                        AVG(avg_bitrate_kbps) AS avg_bitrate,
                        AVG(rebuffer_rate) AS avg_rebuffer_rate,
                        AVG(error_rate) AS avg_error_rate,
                        AVG(p95_buffer_duration) AS avg_p95_buffer
                    FROM hourly_aggregates
                    WHERE window_start >= NOW() - INTERVAL '{days} days'
                    """
                )
                row = cur.fetchone()
                return dict(row) if row else {}
        finally:
            self._put_conn(conn)

    def purge_old_data(self, retention_days: int = 90) -> int:
        conn = self._get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    DELETE FROM hourly_aggregates
                    WHERE window_start < NOW() - INTERVAL %(days)s
                    """,
                    {"days": f"{retention_days} days"},
                )
                deleted = cur.rowcount
            conn.commit()
            return deleted
        finally:
            self._put_conn(conn)

    def get_warm_events_for_archival(self, before: datetime) -> List[Dict[str, Any]]:
        conn = self._get_conn()
        try:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT * FROM raw_events_warm
                    WHERE event_timestamp < %(before)s
                    ORDER BY event_timestamp
                    LIMIT 100000
                    """,
                    {"before": before},
                )
                return [dict(r) for r in cur.fetchall()]
        finally:
            self._put_conn(conn)

    def close(self):
        if self._pool:
            self._pool.closeall()
