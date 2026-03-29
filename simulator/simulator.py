import asyncio
import json
import logging
import os
import random
import string
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional

import aiohttp

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8003")
NUM_CLIENTS = int(os.getenv("NUM_CLIENTS", "120"))
EVENTS_PER_SECOND = 1
BATCH_SIZE = int(os.getenv("BATCH_SIZE", "50"))

DEVICES = ["chromecast", "firetv", "appletv", "rokutv", "smart_tv", "mobile", "tablet", "browser"]
OS_MAP = {
    "chromecast": "android",
    "firetv": "android",
    "appletv": "tvos",
    "rokutv": "roku_os",
    "smart_tv": "tizen",
    "mobile": random.choice(["android", "ios"]),
    "tablet": random.choice(["android", "ios", "ipados"]),
    "browser": random.choice(["windows", "macos", "linux"]),
}
ISPS = ["comcast", "at&t", "verizon", "cox", "spectrum", "centurylink", "tmobile", "starlink"]
REGIONS = ["us-east-1", "us-west-2", "eu-west-1", "eu-central-1", "ap-southeast-1", "ap-northeast-1"]

BITRATE_PROFILES = {
    "4K": (14000, 20000),
    "1080p": (7000, 12000),
    "720p": (3500, 6000),
    "480p": (1200, 3000),
    "low": (300, 1000),
}

ERROR_TYPES = [
    "decode_error",
    "network_timeout",
    "manifest_error",
    "drm_error",
    "segment_fetch_error",
    "codec_unsupported",
]


def _rand_id(prefix: str, length: int = 8) -> str:
    return prefix + "_" + "".join(random.choices(string.ascii_lowercase + string.digits, k=length))


def _is_peak_hour() -> bool:
    hour = datetime.now().hour
    return (8 <= hour <= 10) or (18 <= hour <= 20)


class ViewerSession:
    def __init__(self, client_id: str):
        self.client_id = client_id
        self.session_id = _rand_id("session")
        self.device = random.choice(DEVICES)
        self.os = OS_MAP.get(self.device, "unknown")
        self.isp = random.choice(ISPS)
        self.region = random.choice(REGIONS)
        self.playback_position = random.uniform(0, 300)
        self.rebuffer_count = 0
        self.quality_tier = random.choices(
            ["4K", "1080p", "720p", "480p", "low"],
            weights=[10, 35, 30, 15, 10],
        )[0]
        self.bitrate_kbps = random.randint(*BITRATE_PROFILES[self.quality_tier])
        self.buffer_duration = random.uniform(2.0, 8.0)
        self._degrading = False
        self._rebuffering = False
        self._disconnected = False
        self._reconnect_at: Optional[float] = None

    def tick(self) -> Optional[dict]:
        now = time.monotonic()

        if self._disconnected:
            if self._reconnect_at and now >= self._reconnect_at:
                self._disconnected = False
                self.session_id = _rand_id("session")
                self.rebuffer_count = 0
                self._reconnect_at = None
            else:
                return None

        errors: List[str] = []
        peak_multiplier = 1.5 if _is_peak_hour() else 1.0

        roll = random.random()

        if roll < 0.02 * peak_multiplier:
            self._disconnected = True
            self._reconnect_at = now + random.uniform(5, 30)
            return None

        if roll < 0.12:
            self._degrading = True
        elif self._degrading and roll > 0.08:
            self._degrading = False

        if self._degrading:
            self.bitrate_kbps = max(
                200,
                int(self.bitrate_kbps * random.uniform(0.7, 0.95)),
            )
        else:
            target = random.randint(*BITRATE_PROFILES[self.quality_tier])
            self.bitrate_kbps = int(self.bitrate_kbps * 0.85 + target * 0.15)

        if roll < 0.05:
            self._rebuffering = True
            self.rebuffer_count += random.randint(1, 2)
            self.buffer_duration = random.uniform(0.1, 0.8)
        else:
            self._rebuffering = False
            self.buffer_duration = min(
                self.buffer_duration + random.uniform(0.0, 0.5),
                12.0,
            )

        if roll < 0.01:
            errors.append(random.choice(ERROR_TYPES))
        if roll < 0.005:
            errors.append("network_timeout")

        self.playback_position += 1.0

        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "client_id": self.client_id,
            "session_id": self.session_id,
            "bitrate_kbps": self.bitrate_kbps,
            "buffer_duration_sec": round(self.buffer_duration, 2),
            "rebuffer_count": self.rebuffer_count,
            "errors": errors,
            "playback_position_sec": round(self.playback_position, 1),
            "device": self.device,
            "os": self.os,
            "isp": self.isp,
            "region": self.region,
        }


class StreamingSimulator:
    def __init__(self):
        self._sessions: Dict[str, ViewerSession] = {}
        self._session_count = aiohttp.connector.TCPConnector
        self._running = False
        self._stats = {
            "events_sent": 0,
            "events_failed": 0,
            "batches_sent": 0,
        }
        self._init_sessions()

    def _init_sessions(self):
        for i in range(NUM_CLIENTS):
            cid = f"client_{i:04d}"
            self._sessions[cid] = ViewerSession(cid)

    async def _post_batch(self, session: aiohttp.ClientSession, events: List[dict]):
        try:
            async with session.post(
                f"{BACKEND_URL}/events",
                json={"events": events},
                timeout=aiohttp.ClientTimeout(total=5),
            ) as resp:
                if resp.status == 200:
                    self._stats["events_sent"] += len(events)
                    self._stats["batches_sent"] += 1
                else:
                    self._stats["events_failed"] += len(events)
                    logger.warning("Ingest returned %d", resp.status)
        except Exception as exc:
            self._stats["events_failed"] += len(events)
            logger.error("Batch post failed: %s", exc)

    async def _run_tick(self, http_session: aiohttp.ClientSession):
        events = []
        peak_extra = int(NUM_CLIENTS * 0.5) if _is_peak_hour() else 0
        active_clients = list(self._sessions.values())

        for viewer in active_clients[:NUM_CLIENTS + peak_extra]:
            event = viewer.tick()
            if event:
                events.append(event)

        tasks = []
        for i in range(0, len(events), BATCH_SIZE):
            batch = events[i : i + BATCH_SIZE]
            tasks.append(self._post_batch(http_session, batch))

        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def run(self):
        self._running = True
        connector = aiohttp.TCPConnector(limit=50, limit_per_host=50)
        async with aiohttp.ClientSession(connector=connector) as http_session:
            logger.info("Simulator started with %d clients -> %s", NUM_CLIENTS, BACKEND_URL)
            tick = 0
            while self._running:
                start = time.monotonic()
                await self._run_tick(http_session)
                elapsed = time.monotonic() - start
                wait = max(0.0, 1.0 - elapsed)

                tick += 1
                if tick % 30 == 0:
                    logger.info(
                        "Simulator stats: sent=%d failed=%d batches=%d",
                        self._stats["events_sent"],
                        self._stats["events_failed"],
                        self._stats["batches_sent"],
                    )

                await asyncio.sleep(wait)

    def stop(self):
        self._running = False


async def main():
    sim = StreamingSimulator()

    retry_delay = 2
    for attempt in range(10):
        try:
            async with aiohttp.ClientSession() as s:
                async with s.get(
                    f"{BACKEND_URL}/health",
                    timeout=aiohttp.ClientTimeout(total=3),
                ) as r:
                    if r.status == 200:
                        logger.info("Backend is ready")
                        break
        except Exception:
            logger.info("Waiting for backend... attempt %d/10", attempt + 1)
            await asyncio.sleep(retry_delay)
            retry_delay = min(retry_delay * 1.5, 15)
    else:
        logger.warning("Backend not reachable, starting anyway")

    await sim.run()


if __name__ == "__main__":
    asyncio.run(main())
