import { useCallback, useEffect, useState } from "react";

const API_BASE = `http://${typeof window !== "undefined" ? window.location.hostname : "localhost"}:8003`;

async function apiFetch<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

export function useAnalyticsQuery<T>(path: string, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetch_ = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await apiFetch<T>(path);
      setData(result);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  }, [path]);

  useEffect(() => {
    fetch_();
  }, [fetch_, ...deps]);

  return { data, loading, error, refetch: fetch_ };
}

export interface BitrateTrendsResponse {
  data: Array<{ hour: string; region?: string; device?: string; isp?: string; avg_bitrate: number }>;
  days: number;
  group_by: string;
}

export interface QualityTrendsResponse {
  data: Array<{
    hour: string;
    quality_4k: number;
    quality_1080p: number;
    quality_720p: number;
    quality_480p: number;
    quality_low: number;
  }>;
}

export interface CohortResponse {
  data: Array<{
    cohort: string;
    session_count: number;
    avg_bitrate: number;
    avg_buffer: number;
  }>;
}

export interface RcaResponse {
  data: Array<{
    session_id: string;
    client_id: string;
    device: string;
    isp: string;
    region: string;
    session_start: string;
    session_end: string;
    avg_bitrate: number;
    max_rebuffers: number;
    error_events: number;
  }>;
  filters: Record<string, string | number | null>;
}

export interface SessionTimelineResponse {
  session_id: string;
  events: Array<{
    timestamp: string;
    bitrate_kbps: number;
    buffer_duration_sec: number;
    rebuffer_count: number;
    errors: string[];
    playback_position_sec: number;
  }>;
}

export interface ErrorBreakdownResponse {
  data: Array<{ hour: string; error_type: string; error_count: number }>;
}

export interface DeviceIspMatrixResponse {
  data: Array<{ device: string; isp: string; avg_bitrate: number; event_count: number }>;
}

export function useBitrateTrends(days: number, groupBy: string) {
  return useAnalyticsQuery<BitrateTrendsResponse>(
    `/api/hourly/bitrate_trends?days=${days}&group_by=${groupBy}`,
    [days, groupBy]
  );
}

export function useQualityTrends(days: number) {
  return useAnalyticsQuery<QualityTrendsResponse>(`/api/hourly/quality_trends?days=${days}`, [days]);
}

export function useCohortAnalysis(days: number) {
  return useAnalyticsQuery<CohortResponse>(`/api/analytics/cohort_analysis?days=${days}`, [days]);
}

export function useRca(params: {
  device?: string;
  isp?: string;
  region?: string;
  max_bitrate?: string;
  hours: number;
}) {
  const qs = new URLSearchParams();
  if (params.device) qs.set("device", params.device);
  if (params.isp) qs.set("isp", params.isp);
  if (params.region) qs.set("region", params.region);
  if (params.max_bitrate) qs.set("max_bitrate", params.max_bitrate);
  qs.set("hours", String(params.hours));
  return useAnalyticsQuery<RcaResponse>(`/api/analytics/rca?${qs.toString()}`, [JSON.stringify(params)]);
}

export function useSessionTimeline(sessionId: string | null) {
  return useAnalyticsQuery<SessionTimelineResponse | null>(
    sessionId ? `/api/analytics/session/${sessionId}` : "",
    [sessionId]
  );
}

export function useErrorBreakdown(days: number) {
  return useAnalyticsQuery<ErrorBreakdownResponse>(`/api/analytics/error_breakdown?days=${days}`, [days]);
}

export function useDeviceIspMatrix(windowMinutes: number) {
  return useAnalyticsQuery<DeviceIspMatrixResponse>(
    `/api/analytics/device_isp_matrix?window_minutes=${windowMinutes}`,
    [windowMinutes]
  );
}
