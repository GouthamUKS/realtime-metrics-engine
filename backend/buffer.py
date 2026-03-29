import asyncio
from collections import deque
from typing import List, Optional
from backend.models import StreamingEvent


class CircularBuffer:
    def __init__(self, maxsize: int = 10000):
        self._maxsize = maxsize
        self._buffer: deque = deque(maxlen=maxsize)
        self._lock = asyncio.Lock()
        self._total_written = 0
        self._total_dropped = 0

    async def put(self, event: StreamingEvent) -> bool:
        async with self._lock:
            if len(self._buffer) >= self._maxsize:
                self._buffer.popleft()
                self._total_dropped += 1
            self._buffer.append(event)
            self._total_written += 1
            return True

    async def put_batch(self, events: List[StreamingEvent]) -> int:
        async with self._lock:
            accepted = 0
            for event in events:
                if len(self._buffer) >= self._maxsize:
                    self._buffer.popleft()
                    self._total_dropped += 1
                self._buffer.append(event)
                self._total_written += 1
                accepted += 1
            return accepted

    async def drain(self, max_items: Optional[int] = None) -> List[StreamingEvent]:
        async with self._lock:
            if max_items is None or max_items >= len(self._buffer):
                items = list(self._buffer)
                self._buffer.clear()
            else:
                items = []
                for _ in range(max_items):
                    if self._buffer:
                        items.append(self._buffer.popleft())
            return items

    async def peek(self, max_items: Optional[int] = None) -> List[StreamingEvent]:
        async with self._lock:
            if max_items is None:
                return list(self._buffer)
            return list(self._buffer)[-max_items:]

    async def size(self) -> int:
        async with self._lock:
            return len(self._buffer)

    @property
    def stats(self) -> dict:
        return {
            "maxsize": self._maxsize,
            "current_size": len(self._buffer),
            "total_written": self._total_written,
            "total_dropped": self._total_dropped,
            "drop_rate": self._total_dropped / max(self._total_written, 1),
        }
