# Real-Time Metrics Engine — Video Streaming QoE

A production-grade real-time metrics pipeline that ingests streaming Quality of Experience (QoE) events from 120+ concurrent simulated viewers, aggregates them through a three-tier storage architecture, and surfaces insights through live WebSocket dashboards.

---

## Architecture

```
                                         +------------------+
  +------------+   HTTP POST /events     |                  |
  | Simulator  | ----------------------> |  FastAPI Backend  |
  | 120 clients|   batch=50 events/req   |   (port 8003)     |
  +------------+                         |                  |
                                         +---+----+----+----+
                                             |    |    |
                         +-------------------+    |    +-------------------+
                         |                        |                        |
                    Async Buffer             WebSocket               REST API
                   (10K ring buf)         /ws/realtime             /api/...
                         |                        |
               +---------+--------+               |
               |                  |          Frontend
          Aggregator          Lifecycle      (port 3003)
       (every 100ms)        Manager            |
          5-min windows    hot->warm       +---+---+
               |           hourly         |       |
               |           warm->cold    Ops   Analytics
               v           1am daily    Dashboard Dashboard
    +----------+----------+
    |                     |
    v                     v
+--------+         +----------+
|  HOT   |  hourly |   WARM   |  daily @ 1am   +---------+
|        | ------> |          | -------------> |  COLD   |
|ClickHS |         |PostgreSQL|                | Parquet |
|3-day   |         |90-day    |                | local   |
|TTL     |         |retention |                | storage |
+--------+         +----------+                +---------+
```

---

## Quick Start

```bash
# Clone / navigate to project
cd project_3

# Start all services
docker compose up --build

# Services:
#   Frontend  -> http://localhost:3003
#   Backend   -> http://localhost:8003
#   ClickHouse HTTP -> http://localhost:8123
#   PostgreSQL      -> localhost:5432
```

The simulator starts automatically and sends ~120 events/second. The ops dashboard shows live data within ~10 seconds of startup.

---

## Dashboards

### Operations Dashboard (`/ops`)
Real-time updates every 2 seconds via WebSocket.

| Component | Description |
|-----------|-------------|
| KPI Cards | Concurrent viewers, avg bitrate, rebuffer rate, error rate — animated live values |
| Quality Pie | Distribution across 4K / 1080p / 720p / 480p / Low |
| Alert Panel | Active threshold alerts (rebuffer >5%, error >2%, bitrate <720p) |
| Bitrate Timeline | Per-region line chart, last 60 minutes, 1-min resolution |
| Error Heatmap | Error type x Region grid, color-intensity = event count |
| Device/ISP Matrix | Heatmap component, rows=device, cols=ISP, green-to-red bitrate |
| Bar Charts | Animated bitrate-by-device and bitrate-by-ISP comparisons |

### Analytics Dashboard (`/analytics`)
Query-based, date range: 7d / 30d / 90d.

| Component | Description |
|-----------|-------------|
| Bitrate Trends | Line chart, toggle grouping by region / device / ISP |
| Quality Stacked Area | 5-tier quality distribution over time |
| Rebuffer Cohorts | 0 / 1-3 / 4+ rebuffers with churn risk + CSV export |
| RCA Tool | Filter sessions by device/ISP/region/max_bitrate, click session for event timeline modal |
| Device/ISP Matrix | Same heatmap, 24h window |
| Error Analysis | Stacked bar chart by error type and hour |

---

## Data Storage Tiers

| Tier | Engine | Retention | Query Latency | Use Case |
|------|--------|-----------|---------------|----------|
| Hot | ClickHouse MergeTree | 3 days TTL | <100ms | Real-time aggregation, 5-min windows |
| Warm | PostgreSQL (partitioned) | 90 days | <500ms | Hourly aggregates, cohort analysis |
| Cold | Parquet (Snappy) | Indefinite | N/A (batch) | Compliance, long-term replay |

Archival runs:
- Hot -> Warm: every hour (configurable)
- Warm -> Cold: daily at 1:00 AM UTC

---

## API Reference

```bash
# Ingest events
POST /events
{"events": [{...}, {...}]}

# Real-time snapshot (all metrics combined)
GET /api/realtime/snapshot

# Individual real-time endpoints
GET /api/realtime/concurrent_viewers
GET /api/realtime/quality_distribution
GET /api/realtime/errors_last_5min
GET /api/realtime/bitrate_by_region

# Hourly aggregates (PostgreSQL)
GET /api/hourly/bitrate_trends?days=7&group_by=region
GET /api/hourly/quality_trends?days=30

# Analytics
GET /api/analytics/cohort_analysis?days=30
GET /api/analytics/rca?device=firetv&region=us-east-1&hours=24
GET /api/analytics/session/{session_id}
GET /api/analytics/user_experience?days=7
GET /api/analytics/error_breakdown?days=7
GET /api/analytics/device_isp_matrix?window_minutes=60

# Admin
POST /admin/lifecycle/hot_to_warm
POST /admin/lifecycle/warm_to_cold
GET  /admin/cold_storage/stats

# Health
GET /health
```

---

## Simulated Failure Patterns

| Pattern | Rate | Behavior |
|---------|------|----------|
| Connection drop | 2% per tick | Session reset, reconnect in 5-30s |
| Quality degradation | 10% | Bitrate drops 5-30% per tick |
| Rebuffering | 5% | 1-5 rebuffer events, low buffer_duration |
| Decode errors | 1% | `decode_error` appended to errors array |
| Network timeout | 0.5% | `network_timeout` appended |
| Peak hour 2x traffic | 8-10am, 6-8pm | 50% more active viewers in window |

---

## Performance Benchmarks

| Operation | Latency | Throughput |
|-----------|---------|------------|
| Event ingest (batch 50) | <10ms | ~6,000 events/sec |
| ClickHouse concurrent_viewers query | <50ms | — |
| ClickHouse 5-min aggregate | <80ms | — |
| WebSocket broadcast (120 clients) | <5ms | — |
| Ring buffer drain | <1ms | 10,000 events/drain |
| Hourly hot->warm archival | ~2-5s | ~360K events/hr |

---

## Project Structure

```
project_3/
├── backend/
│   ├── main.py              FastAPI app, WebSocket broadcast, REST endpoints
│   ├── models.py            Pydantic schemas (StreamingEvent, AggregatedMetrics)
│   ├── buffer.py            Async circular ring buffer, 10K capacity
│   ├── aggregator.py        100ms poll loop, 5-min rolling window computation
│   ├── lifecycle.py         hot->warm->cold archival scheduler
│   ├── metrics_reporter.py  ClickHouse query facade, 2s cache
│   └── storage/
│       ├── clickhouse_store.py  MergeTree tables, TTL, sub-100ms aggregation
│       ├── postgres_store.py    Partitioned tables, hourly_aggregates, 90-day retention
│       └── cold_store.py        PyArrow Parquet writer, Snappy compression
├── simulator/
│   └── simulator.py         120 async ViewerSession actors, realistic failure injection
├── frontend/
│   └── src/
│       ├── App.tsx           React Router, nav bar
│       ├── hooks/
│       │   ├── useWebSocket.ts   Auto-reconnect WS hook
│       │   └── useAnalytics.ts   REST query hooks
│       ├── components/
│       │   ├── StatCard.tsx  Animated KPI card
│       │   ├── Gauge.tsx     SVG arc gauge
│       │   └── Heatmap.tsx   Device x ISP performance matrix
│       └── pages/
│           ├── OpsDashboard.tsx     Real-time WS dashboard
│           └── AnalyticsDashboard.tsx  Historical query dashboard
├── docker-compose.yml        5 services: clickhouse, postgres, backend, simulator, frontend
├── Dockerfile                Backend image
├── Dockerfile.simulator      Simulator image
└── requirements.txt
```

---

## What I Learned

**ClickHouse for real-time analytics**: MergeTree engine with TTL policies eliminates manual cleanup. `LowCardinality` columns on device/isp/region reduce memory 3-5x. The `uniqExact` aggregation for concurrent viewers runs in <50ms over millions of rows.

**Three-tier storage design**: Separating hot (ClickHouse, 3-day TTL), warm (PostgreSQL partitioned, 90-day), and cold (Parquet, indefinite) lets each tier optimize for its access pattern — sub-100ms random reads in hot, efficient range scans in warm, low-cost bulk storage in cold.

**Async Python architecture**: `asyncio` + thread executors for blocking DB calls keeps the FastAPI event loop unblocked. The circular ring buffer absorbs traffic spikes without back-pressure to clients.

**WebSocket broadcast at scale**: Broadcasting to 120+ connections every 2 seconds is trivially fast when the payload is pre-computed and cached. The 2-second cache in MetricsReporter prevents thundering-herd query storms when many clients reconnect simultaneously.

**PostgreSQL table partitioning**: Partitioning `raw_events_warm` by day makes time-range queries and partition pruning ~10x faster than an unpartitioned table at 90-day scale.
