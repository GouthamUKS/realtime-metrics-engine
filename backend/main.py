import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import uvicorn
from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from backend.aggregator import AggregationEngine
from backend.buffer import CircularBuffer
from backend.lifecycle import LifecycleManager
from backend.metrics_reporter import MetricsReporter
from backend.models import BatchIngestRequest
from backend.storage.clickhouse_store import ClickHouseStore
from backend.storage.cold_store import ColdStore
from backend.storage.postgres_store import PostgresStore

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)

clickhouse = ClickHouseStore()
postgres = PostgresStore()
cold = ColdStore()
ring_buffer = CircularBuffer(maxsize=10000)
aggregator: Optional[AggregationEngine] = None
lifecycle: Optional[LifecycleManager] = None
reporter: Optional[MetricsReporter] = None


class ConnectionManager:
    def __init__(self):
        self._connections: List[WebSocket] = []

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self._connections.append(ws)

    def disconnect(self, ws: WebSocket):
        if ws in self._connections:
            self._connections.remove(ws)

    async def broadcast(self, data: Dict[str, Any]):
        payload = json.dumps(data, default=str)
        dead = []
        for ws in self._connections:
            try:
                await ws.send_text(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)

    @property
    def count(self) -> int:
        return len(self._connections)


ws_manager = ConnectionManager()


async def _ws_broadcast_loop():
    while True:
        try:
            if ws_manager.count > 0 and reporter:
                snapshot = await reporter.get_realtime_snapshot()
                await ws_manager.broadcast({"type": "metrics_update", "data": snapshot})
        except Exception as exc:
            logger.error("WS broadcast error: %s", exc)
        await asyncio.sleep(2.0)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global aggregator, lifecycle, reporter
    try:
        clickhouse.connect()
        logger.info("ClickHouse connected")
    except Exception as exc:
        logger.error("ClickHouse connection failed: %s", exc)

    try:
        postgres.connect()
        logger.info("PostgreSQL connected")
    except Exception as exc:
        logger.error("PostgreSQL connection failed: %s", exc)

    aggregator = AggregationEngine(ring_buffer, clickhouse)
    await aggregator.start()

    lifecycle = LifecycleManager(clickhouse, postgres, cold)
    await lifecycle.start()

    reporter = MetricsReporter(clickhouse, aggregator)

    asyncio.create_task(_ws_broadcast_loop())
    logger.info("Application startup complete")

    yield

    await aggregator.stop()
    await lifecycle.stop()
    clickhouse.close()
    postgres.close()
    logger.info("Application shutdown complete")


app = FastAPI(
    title="Real-Time Video Streaming Metrics Engine",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "buffer_size": await ring_buffer.size(),
        "ws_connections": ws_manager.count,
    }


@app.post("/events")
async def ingest_events(request: BatchIngestRequest):
    accepted = await ring_buffer.put_batch(request.events)
    return {
        "accepted": accepted,
        "total": len(request.events),
        "buffer_stats": ring_buffer.stats,
    }


@app.websocket("/ws/realtime")
async def websocket_realtime(ws: WebSocket):
    await ws_manager.connect(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(ws)


@app.get("/api/realtime/concurrent_viewers")
async def api_concurrent_viewers():
    if not reporter:
        raise HTTPException(503, "Service not ready")
    return await reporter.get_concurrent_viewers()


@app.get("/api/realtime/quality_distribution")
async def api_quality_distribution():
    if not reporter:
        raise HTTPException(503, "Service not ready")
    return await reporter.get_quality_distribution()


@app.get("/api/realtime/errors_last_5min")
async def api_errors_last_5min():
    if not reporter:
        raise HTTPException(503, "Service not ready")
    return await reporter.get_errors_last_5min()


@app.get("/api/realtime/bitrate_by_region")
async def api_bitrate_by_region():
    if not reporter:
        raise HTTPException(503, "Service not ready")
    return await reporter.get_bitrate_by_region()


@app.get("/api/realtime/snapshot")
async def api_realtime_snapshot():
    if not reporter:
        raise HTTPException(503, "Service not ready")
    return await reporter.get_realtime_snapshot()


@app.get("/api/hourly/bitrate_trends")
async def api_bitrate_trends(
    days: int = Query(7, ge=1, le=90),
    group_by: str = Query("region", pattern="^(region|device|isp)$"),
):
    loop = asyncio.get_running_loop()
    data = await loop.run_in_executor(None, postgres.get_bitrate_trends, days, group_by)
    return {"data": data, "days": days, "group_by": group_by}


@app.get("/api/hourly/quality_trends")
async def api_quality_trends(days: int = Query(7, ge=1, le=90)):
    loop = asyncio.get_running_loop()
    data = await loop.run_in_executor(None, postgres.get_quality_trends, days)
    return {"data": data, "days": days}


@app.get("/api/analytics/cohort_analysis")
async def api_cohort_analysis(days: int = Query(30, ge=1, le=90)):
    loop = asyncio.get_running_loop()
    data = await loop.run_in_executor(None, postgres.get_rebuffer_cohorts, days)
    return {"data": data, "days": days}


@app.get("/api/analytics/rca")
async def api_rca(
    device: Optional[str] = Query(None),
    isp: Optional[str] = Query(None),
    region: Optional[str] = Query(None),
    max_bitrate: Optional[int] = Query(None, ge=0),
    hours: int = Query(24, ge=1, le=168),
):
    loop = asyncio.get_running_loop()
    data = await loop.run_in_executor(
        None,
        clickhouse.get_rca_sessions,
        device,
        isp,
        region,
        max_bitrate,
        hours,
    )
    return {"data": data, "filters": {"device": device, "isp": isp, "region": region, "max_bitrate": max_bitrate}}


@app.get("/api/analytics/session/{session_id}")
async def api_session_timeline(session_id: str):
    loop = asyncio.get_running_loop()
    data = await loop.run_in_executor(None, clickhouse.get_session_timeline, session_id)
    return {"session_id": session_id, "events": data}


@app.get("/api/analytics/user_experience")
async def api_user_experience(days: int = Query(7, ge=1, le=90)):
    loop = asyncio.get_running_loop()
    data = await loop.run_in_executor(None, postgres.get_user_experience_summary, days)
    return {"data": data, "days": days}


@app.get("/api/analytics/error_breakdown")
async def api_error_breakdown(days: int = Query(7, ge=1, le=90)):
    loop = asyncio.get_running_loop()
    data = await loop.run_in_executor(None, postgres.get_error_breakdown, days)
    return {"data": data, "days": days}


@app.get("/api/analytics/device_isp_matrix")
async def api_device_isp_matrix(window_minutes: int = Query(60, ge=5, le=1440)):
    loop = asyncio.get_running_loop()
    data = await loop.run_in_executor(None, clickhouse.get_device_isp_matrix, window_minutes)
    return {"data": data, "window_minutes": window_minutes}


@app.post("/admin/lifecycle/hot_to_warm")
async def admin_hot_to_warm():
    if not lifecycle:
        raise HTTPException(503, "Service not ready")
    await lifecycle.force_hot_to_warm()
    return {"status": "completed"}


@app.post("/admin/lifecycle/warm_to_cold")
async def admin_warm_to_cold():
    if not lifecycle:
        raise HTTPException(503, "Service not ready")
    await lifecycle.force_warm_to_cold()
    return {"status": "completed"}


@app.get("/admin/cold_storage/stats")
async def admin_cold_storage_stats():
    return cold.get_stats()


if __name__ == "__main__":
    uvicorn.run(
        "backend.main:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8003")),
        reload=False,
        workers=1,
    )
