import { useCallback, useEffect, useRef, useState } from "react";

export type WsStatus = "connecting" | "connected" | "disconnected" | "error";

export interface RealtimeMetrics {
  timestamp: string;
  concurrent_viewers: number;
  avg_bitrate_kbps: number;
  rebuffer_rate: number;
  error_rate: number;
  p95_buffer_duration: number;
  quality_distribution: Record<string, number>;
  bitrate_by_region: Record<string, number>;
  bitrate_by_device: Record<string, number>;
  bitrate_by_isp: Record<string, number>;
  errors_last_5min: Array<{ error_type: string; region: string; count: number }>;
  bitrate_timeline: Array<{ minute: string; region: string; avg_bitrate: number }>;
  device_isp_matrix: Array<{ device: string; isp: string; avg_bitrate: number; event_count: number }>;
  alerts: Array<{
    alert_type: string;
    severity: string;
    message: string;
    value: number;
    threshold: number;
    timestamp: string;
  }>;
}

const WS_URL =
  typeof window !== "undefined"
    ? `ws://${window.location.hostname}:8003/ws/realtime`
    : "ws://localhost:8003/ws/realtime";

export function useWebSocket() {
  const [status, setStatus] = useState<WsStatus>("disconnected");
  const [data, setData] = useState<RealtimeMetrics | null>(null);
  const [lastUpdate, setLastUpdate] = useState<Date | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const mountedRef = useRef(true);

  const connect = useCallback(() => {
    if (!mountedRef.current) return;
    setStatus("connecting");

    const ws = new WebSocket(WS_URL);
    wsRef.current = ws;

    ws.onopen = () => {
      if (!mountedRef.current) return;
      setStatus("connected");
    };

    ws.onmessage = (evt) => {
      if (!mountedRef.current) return;
      try {
        const msg = JSON.parse(evt.data);
        if (msg.type === "metrics_update" && msg.data) {
          setData(msg.data as RealtimeMetrics);
          setLastUpdate(new Date());
        }
      } catch {
      }
    };

    ws.onerror = () => {
      if (!mountedRef.current) return;
      setStatus("error");
    };

    ws.onclose = () => {
      if (!mountedRef.current) return;
      setStatus("disconnected");
      reconnectRef.current = setTimeout(() => {
        if (mountedRef.current) connect();
      }, 3000);
    };
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    connect();
    return () => {
      mountedRef.current = false;
      if (reconnectRef.current) clearTimeout(reconnectRef.current);
      if (wsRef.current) wsRef.current.close();
    };
  }, [connect]);

  return { status, data, lastUpdate };
}
