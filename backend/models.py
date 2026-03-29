from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime


class StreamingEvent(BaseModel):
    timestamp: datetime
    client_id: str
    session_id: str
    bitrate_kbps: int = Field(ge=0)
    buffer_duration_sec: float = Field(ge=0.0)
    rebuffer_count: int = Field(ge=0, default=0)
    errors: List[str] = Field(default_factory=list)
    playback_position_sec: float = Field(ge=0.0)
    device: str
    os: str
    isp: str
    region: str

    class Config:
        json_encoders = {datetime: lambda v: v.isoformat()}


class BatchIngestRequest(BaseModel):
    events: List[StreamingEvent]


class AggregatedMetrics(BaseModel):
    window_start: datetime
    window_end: datetime
    concurrent_viewers: int
    avg_bitrate_kbps: float
    rebuffer_rate: float
    error_rate: float
    p95_buffer_duration: float
    quality_distribution: dict
    bitrate_by_region: dict
    bitrate_by_device: dict
    bitrate_by_isp: dict


class AlertEvent(BaseModel):
    alert_type: str
    severity: str
    message: str
    value: float
    threshold: float
    timestamp: datetime
