import os
import logging
from typing import List, Dict, Any
from datetime import datetime
from pathlib import Path
import pyarrow as pa
import pyarrow.parquet as pq

logger = logging.getLogger(__name__)

COLD_STORAGE_PATH = os.getenv("COLD_STORAGE_PATH", "./cold_storage")

STREAMING_EVENTS_SCHEMA = pa.schema(
    [
        pa.field("timestamp", pa.timestamp("ms", tz="UTC")),
        pa.field("client_id", pa.string()),
        pa.field("session_id", pa.string()),
        pa.field("bitrate_kbps", pa.int32()),
        pa.field("buffer_duration_sec", pa.float32()),
        pa.field("rebuffer_count", pa.int8()),
        pa.field("errors", pa.list_(pa.string())),
        pa.field("playback_position_sec", pa.float32()),
        pa.field("device", pa.string()),
        pa.field("os", pa.string()),
        pa.field("isp", pa.string()),
        pa.field("region", pa.string()),
    ]
)


class ColdStore:
    def __init__(self):
        self._base_path = Path(COLD_STORAGE_PATH)
        self._base_path.mkdir(parents=True, exist_ok=True)

    def _partition_path(self, dt: datetime, source: str) -> Path:
        p = (
            self._base_path
            / source
            / f"year={dt.year}"
            / f"month={dt.month:02d}"
            / f"day={dt.day:02d}"
        )
        p.mkdir(parents=True, exist_ok=True)
        return p

    def write_events(self, events: List[Dict[str, Any]], source: str = "clickhouse") -> str:
        if not events:
            return ""

        ts_values = []
        for e in events:
            t = e.get("timestamp")
            if isinstance(t, datetime):
                ts_values.append(t)
            elif isinstance(t, str):
                ts_values.append(datetime.fromisoformat(t))
            else:
                ts_values.append(datetime.utcnow())

        partition_dt = ts_values[0] if ts_values else datetime.utcnow()
        out_dir = self._partition_path(partition_dt, source)

        file_ts = datetime.utcnow().strftime("%Y%m%dT%H%M%S")
        out_path = out_dir / f"events_{file_ts}.parquet"

        arrays = {
            "timestamp": pa.array(
                [int(t.timestamp() * 1000) for t in ts_values], type=pa.int64()
            ),
            "client_id": pa.array([e.get("client_id", "") for e in events], type=pa.string()),
            "session_id": pa.array([e.get("session_id", "") for e in events], type=pa.string()),
            "bitrate_kbps": pa.array([int(e.get("bitrate_kbps", 0)) for e in events], type=pa.int32()),
            "buffer_duration_sec": pa.array(
                [float(e.get("buffer_duration_sec", 0.0)) for e in events], type=pa.float32()
            ),
            "rebuffer_count": pa.array(
                [int(e.get("rebuffer_count", 0)) for e in events], type=pa.int8()
            ),
            "errors": pa.array(
                [list(e.get("errors", [])) for e in events], type=pa.list_(pa.string())
            ),
            "playback_position_sec": pa.array(
                [float(e.get("playback_position_sec", 0.0)) for e in events], type=pa.float32()
            ),
            "device": pa.array([e.get("device", "") for e in events], type=pa.string()),
            "os": pa.array([e.get("os", "") for e in events], type=pa.string()),
            "isp": pa.array([e.get("isp", "") for e in events], type=pa.string()),
            "region": pa.array([e.get("region", "") for e in events], type=pa.string()),
        }

        table = pa.table(
            {
                "timestamp": pa.array(
                    [t.replace(tzinfo=None) for t in ts_values],
                    type=pa.timestamp("ms"),
                ),
                **{k: v for k, v in arrays.items() if k != "timestamp"},
            }
        )

        pq.write_table(
            table,
            str(out_path),
            compression="snappy",
            row_group_size=50000,
        )

        logger.info("Wrote %d events to cold storage: %s", len(events), out_path)
        return str(out_path)

    def write_aggregates(self, aggregates: List[Dict[str, Any]], date: datetime) -> str:
        if not aggregates:
            return ""

        out_dir = self._partition_path(date, "aggregates")
        file_ts = datetime.utcnow().strftime("%Y%m%dT%H%M%S")
        out_path = out_dir / f"aggregates_{file_ts}.parquet"

        table = pa.Table.from_pylist(aggregates)
        pq.write_table(table, str(out_path), compression="snappy")

        logger.info("Wrote %d aggregates to cold storage: %s", len(aggregates), out_path)
        return str(out_path)

    def list_files(self, source: str = "clickhouse") -> List[str]:
        source_path = self._base_path / source
        if not source_path.exists():
            return []
        return [str(p) for p in source_path.rglob("*.parquet")]

    def get_stats(self) -> Dict[str, Any]:
        total_size = 0
        total_files = 0
        for p in self._base_path.rglob("*.parquet"):
            total_size += p.stat().st_size
            total_files += 1
        return {
            "total_files": total_files,
            "total_size_bytes": total_size,
            "total_size_mb": round(total_size / (1024 * 1024), 2),
            "base_path": str(self._base_path),
        }
