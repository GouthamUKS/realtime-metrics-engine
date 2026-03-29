import clsx from "clsx";
import { useMemo, useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  Legend,
  BarChart,
  Bar,
} from "recharts";
import Heatmap from "../components/Heatmap";
import {
  useBitrateTrends,
  useCohortAnalysis,
  useDeviceIspMatrix,
  useErrorBreakdown,
  useQualityTrends,
  useRca,
  useSessionTimeline,
} from "../hooks/useAnalytics";
import { format } from "date-fns";

const QUALITY_COLORS: Record<string, string> = {
  quality_4k: "#06b6d4",
  quality_1080p: "#3b82f6",
  quality_720p: "#8b5cf6",
  quality_480p: "#f59e0b",
  quality_low: "#ef4444",
};

const QUALITY_LABELS: Record<string, string> = {
  quality_4k: "4K",
  quality_1080p: "1080p",
  quality_720p: "720p",
  quality_480p: "480p",
  quality_low: "Low",
};

const REGION_COLORS = ["#3b82f6", "#06b6d4", "#10b981", "#8b5cf6", "#f59e0b", "#f97316"];

function LoadingBlock({ rows = 4 }: { rows?: number }) {
  return (
    <div className="flex flex-col gap-2">
      {Array.from({ length: rows }).map((_, i) => (
        <div
          key={i}
          className="h-8 rounded bg-gradient-to-r from-[#1a2236] via-[#1f2a40] to-[#1a2236] bg-[length:200%_100%] animate-shimmer"
        />
      ))}
    </div>
  );
}

function DateRangePicker({
  value,
  onChange,
}: {
  value: number;
  onChange: (v: number) => void;
}) {
  return (
    <div className="flex gap-1">
      {[7, 30, 90].map((d) => (
        <button
          key={d}
          onClick={() => onChange(d)}
          className={clsx(
            "px-3 py-1.5 rounded-lg text-xs font-medium transition-all duration-150",
            value === d
              ? "bg-blue-600 text-white"
              : "bg-[#1a2236] text-[#94a3b8] hover:text-[#f1f5f9] border border-[#1f2937]"
          )}
        >
          {d}d
        </button>
      ))}
    </div>
  );
}

function BitrateTrendsChart({ days }: { days: number }) {
  const [groupBy, setGroupBy] = useState<"region" | "device" | "isp">("region");
  const { data, loading } = useBitrateTrends(days, groupBy);

  const chartData = useMemo(() => {
    if (!data?.data) return [];
    const grouped: Record<string, Record<string, number>> = {};
    data.data.forEach((row) => {
      const key = row.hour;
      if (!grouped[key]) grouped[key] = {};
      const dim = (row as Record<string, string | number>)[groupBy] as string;
      grouped[key][dim] = parseFloat((row.avg_bitrate / 1000).toFixed(2));
    });
    return Object.entries(grouped).map(([hour, dims]) => ({
      hour: format(new Date(hour), "MM/dd HH:mm"),
      ...dims,
    }));
  }, [data, groupBy]);

  const dimensions = useMemo(
    () => Array.from(new Set(data?.data?.map((r) => (r as Record<string, string | number>)[groupBy] as string) ?? [])).sort(),
    [data, groupBy]
  );

  return (
    <div className="panel">
      <div className="panel-header">
        <span className="panel-title">Bitrate Trends</span>
        <div className="flex gap-1">
          {(["region", "device", "isp"] as const).map((g) => (
            <button
              key={g}
              onClick={() => setGroupBy(g)}
              className={clsx(
                "px-2.5 py-1 rounded text-xs font-medium transition-all",
                groupBy === g
                  ? "bg-[#1f2937] text-[#f1f5f9] border border-blue-500/40"
                  : "text-[#64748b] hover:text-[#94a3b8]"
              )}
            >
              {g}
            </button>
          ))}
        </div>
      </div>
      <div className="p-4">
        {loading ? (
          <div className="h-48 flex items-center justify-center text-[#64748b] text-sm">Loading...</div>
        ) : (
          <ResponsiveContainer width="100%" height={220}>
            <LineChart data={chartData} margin={{ top: 5, right: 20, left: 0, bottom: 5 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
              <XAxis
                dataKey="hour"
                tick={{ fill: "#64748b", fontSize: 10 }}
                tickLine={false}
                interval="preserveStartEnd"
              />
              <YAxis
                tick={{ fill: "#64748b", fontSize: 11 }}
                tickLine={false}
                axisLine={false}
                tickFormatter={(v) => `${v}M`}
              />
              <Tooltip
                formatter={(v: number) => [`${v} Mbps`, ""]}
                contentStyle={{
                  background: "#1a2236",
                  border: "1px solid #1f2937",
                  borderRadius: "8px",
                  color: "#f1f5f9",
                  fontSize: "12px",
                }}
              />
              <Legend wrapperStyle={{ fontSize: "11px", color: "#94a3b8" }} />
              {dimensions.map((dim, idx) => (
                <Line
                  key={dim}
                  type="monotone"
                  dataKey={dim}
                  stroke={REGION_COLORS[idx % REGION_COLORS.length]}
                  strokeWidth={2}
                  dot={false}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        )}
      </div>
    </div>
  );
}

function QualityDegradationChart({ days }: { days: number }) {
  const { data, loading } = useQualityTrends(days);

  const chartData = useMemo(
    () =>
      (data?.data ?? []).map((row) => ({
        hour: format(new Date(row.hour), "MM/dd HH:mm"),
        q4k: parseFloat(((row.quality_4k ?? 0) * 100).toFixed(1)),
        q1080: parseFloat(((row.quality_1080p ?? 0) * 100).toFixed(1)),
        q720: parseFloat(((row.quality_720p ?? 0) * 100).toFixed(1)),
        q480: parseFloat(((row.quality_480p ?? 0) * 100).toFixed(1)),
        qlow: parseFloat(((row.quality_low ?? 0) * 100).toFixed(1)),
      })),
    [data]
  );

  return (
    <div className="panel">
      <div className="panel-header">
        <span className="panel-title">Quality Distribution Over Time</span>
      </div>
      <div className="p-4">
        {loading ? (
          <div className="h-48 flex items-center justify-center text-[#64748b] text-sm">Loading...</div>
        ) : chartData.length > 0 ? (
          <ResponsiveContainer width="100%" height={220}>
            <AreaChart data={chartData} margin={{ top: 5, right: 20, left: 0, bottom: 5 }}>
              <defs>
                {["#06b6d4", "#3b82f6", "#8b5cf6", "#f59e0b", "#ef4444"].map((color, i) => (
                  <linearGradient key={i} id={`grad_${i}`} x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor={color} stopOpacity={0.3} />
                    <stop offset="95%" stopColor={color} stopOpacity={0.02} />
                  </linearGradient>
                ))}
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
              <XAxis dataKey="hour" tick={{ fill: "#64748b", fontSize: 10 }} tickLine={false} interval="preserveStartEnd" />
              <YAxis tick={{ fill: "#64748b", fontSize: 11 }} tickLine={false} axisLine={false} tickFormatter={(v) => `${v}%`} />
              <Tooltip
                formatter={(v: number) => [`${v}%`, ""]}
                contentStyle={{ background: "#1a2236", border: "1px solid #1f2937", borderRadius: "8px", color: "#f1f5f9", fontSize: "12px" }}
              />
              <Legend wrapperStyle={{ fontSize: "11px", color: "#94a3b8" }} />
              {[
                { key: "q4k", label: "4K", color: "#06b6d4" },
                { key: "q1080", label: "1080p", color: "#3b82f6" },
                { key: "q720", label: "720p", color: "#8b5cf6" },
                { key: "q480", label: "480p", color: "#f59e0b" },
                { key: "qlow", label: "Low", color: "#ef4444" },
              ].map(({ key, label, color }, i) => (
                <Area
                  key={key}
                  type="monotone"
                  dataKey={key}
                  name={label}
                  stackId="1"
                  stroke={color}
                  fill={`url(#grad_${i})`}
                  strokeWidth={1.5}
                />
              ))}
            </AreaChart>
          </ResponsiveContainer>
        ) : (
          <div className="h-48 flex items-center justify-center text-[#64748b] text-sm">
            Insufficient historical data. Data populates after first hourly archival cycle.
          </div>
        )}
      </div>
    </div>
  );
}

function RebufferCohorts({ days }: { days: number }) {
  const { data, loading } = useCohortAnalysis(days);

  const cohortColors: Record<string, string> = {
    "0 rebuffers": "#10b981",
    "1-3 rebuffers": "#f59e0b",
    "4+ rebuffers": "#ef4444",
  };

  function exportCsv() {
    if (!data?.data) return;
    const headers = ["Cohort", "Sessions", "Avg Bitrate (kbps)", "Avg Buffer (s)"];
    const rows = data.data.map((r) => [
      r.cohort,
      r.session_count,
      r.avg_bitrate?.toFixed(0) ?? 0,
      r.avg_buffer?.toFixed(2) ?? 0,
    ]);
    const csv = [headers, ...rows].map((r) => r.join(",")).join("\n");
    const blob = new Blob([csv], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `rebuffer_cohorts_${days}d.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="panel">
      <div className="panel-header">
        <span className="panel-title">Rebuffer Cohorts</span>
        <button onClick={exportCsv} className="btn-ghost text-xs">
          Export CSV
        </button>
      </div>
      <div className="p-4">
        {loading ? (
          <LoadingBlock rows={3} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[#1f2937]">
                  <th className="text-left py-2 px-3 text-[#64748b] font-medium text-xs uppercase tracking-wide">Cohort</th>
                  <th className="text-right py-2 px-3 text-[#64748b] font-medium text-xs uppercase tracking-wide">Sessions</th>
                  <th className="text-right py-2 px-3 text-[#64748b] font-medium text-xs uppercase tracking-wide">Avg Bitrate</th>
                  <th className="text-right py-2 px-3 text-[#64748b] font-medium text-xs uppercase tracking-wide">Avg Buffer</th>
                  <th className="text-right py-2 px-3 text-[#64748b] font-medium text-xs uppercase tracking-wide">Est. Churn Risk</th>
                </tr>
              </thead>
              <tbody>
                {(data?.data ?? []).map((row) => {
                  const churnRisk =
                    row.cohort === "0 rebuffers"
                      ? "Low"
                      : row.cohort === "1-3 rebuffers"
                      ? "Medium"
                      : "High";
                  const churnColor =
                    churnRisk === "Low"
                      ? "text-emerald-400"
                      : churnRisk === "Medium"
                      ? "text-yellow-400"
                      : "text-red-400";
                  return (
                    <tr key={row.cohort} className="border-b border-[#1f2937]/50 hover:bg-[#1a2236] transition-colors">
                      <td className="py-3 px-3">
                        <div className="flex items-center gap-2">
                          <span
                            className="w-2.5 h-2.5 rounded-full flex-shrink-0"
                            style={{ backgroundColor: cohortColors[row.cohort] ?? "#64748b" }}
                          />
                          <span className="text-[#f1f5f9] font-medium">{row.cohort}</span>
                        </div>
                      </td>
                      <td className="py-3 px-3 text-right font-mono text-[#94a3b8]">
                        {(row.session_count ?? 0).toLocaleString()}
                      </td>
                      <td className="py-3 px-3 text-right font-mono text-[#94a3b8]">
                        {row.avg_bitrate ? `${row.avg_bitrate.toFixed(0)} kbps` : "—"}
                      </td>
                      <td className="py-3 px-3 text-right font-mono text-[#94a3b8]">
                        {row.avg_buffer ? `${row.avg_buffer.toFixed(2)}s` : "—"}
                      </td>
                      <td className={clsx("py-3 px-3 text-right font-medium text-xs", churnColor)}>
                        {churnRisk}
                      </td>
                    </tr>
                  );
                })}
                {(!data?.data || data.data.length === 0) && (
                  <tr>
                    <td colSpan={5} className="py-8 text-center text-[#64748b] text-sm">
                      No cohort data yet. Populates after warm storage archival.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

function SessionTimelineModal({
  sessionId,
  onClose,
}: {
  sessionId: string;
  onClose: () => void;
}) {
  const { data, loading } = useSessionTimeline(sessionId);

  const chartData = useMemo(
    () =>
      (data?.events ?? []).map((e) => ({
        t: format(new Date(e.timestamp), "HH:mm:ss"),
        bitrate: e.bitrate_kbps,
        buffer: e.buffer_duration_sec,
        rebuffers: e.rebuffer_count,
        errors: e.errors.length,
      })),
    [data]
  );

  return (
    <div className="fixed inset-0 bg-black/70 backdrop-blur-sm z-50 flex items-center justify-center p-4" onClick={onClose}>
      <div
        className="panel w-full max-w-3xl max-h-[80vh] overflow-y-auto scrollbar-thin"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="panel-header">
          <div>
            <span className="panel-title">Session Timeline</span>
            <p className="text-xs text-[#64748b] font-mono mt-0.5 truncate max-w-[400px]">{sessionId}</p>
          </div>
          <button onClick={onClose} className="text-[#64748b] hover:text-[#f1f5f9] text-lg leading-none">
            &times;
          </button>
        </div>
        <div className="p-4">
          {loading ? (
            <LoadingBlock rows={4} />
          ) : chartData.length > 0 ? (
            <ResponsiveContainer width="100%" height={220}>
              <LineChart data={chartData} margin={{ top: 5, right: 20, left: 0, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                <XAxis dataKey="t" tick={{ fill: "#64748b", fontSize: 10 }} tickLine={false} interval="preserveStartEnd" />
                <YAxis tick={{ fill: "#64748b", fontSize: 11 }} tickLine={false} axisLine={false} />
                <Tooltip contentStyle={{ background: "#1a2236", border: "1px solid #1f2937", borderRadius: "8px", color: "#f1f5f9", fontSize: "12px" }} />
                <Legend wrapperStyle={{ fontSize: "11px" }} />
                <Line type="monotone" dataKey="bitrate" name="Bitrate (kbps)" stroke="#3b82f6" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="buffer" name="Buffer (s)" stroke="#10b981" strokeWidth={1.5} dot={false} />
                <Line type="monotone" dataKey="rebuffers" name="Rebuffers" stroke="#f59e0b" strokeWidth={1.5} dot={false} />
                <Line type="monotone" dataKey="errors" name="Errors" stroke="#ef4444" strokeWidth={1.5} dot={{ r: 3 }} />
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <div className="h-40 flex items-center justify-center text-[#64748b] text-sm">
              Session data not available in hot storage
            </div>
          )}
          {data?.events && data.events.length > 0 && (
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b border-[#1f2937]">
                    {["Time", "Bitrate", "Buffer", "Rebuffers", "Errors"].map((h) => (
                      <th key={h} className="text-left py-2 px-2 text-[#64748b] font-medium uppercase tracking-wide">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {data.events.slice(0, 50).map((e, i) => (
                    <tr key={i} className="border-b border-[#1f2937]/30 hover:bg-[#1a2236]">
                      <td className="py-1.5 px-2 font-mono text-[#64748b]">
                        {format(new Date(e.timestamp), "HH:mm:ss")}
                      </td>
                      <td className="py-1.5 px-2 font-mono text-[#94a3b8]">{e.bitrate_kbps} kbps</td>
                      <td className="py-1.5 px-2 font-mono text-[#94a3b8]">{e.buffer_duration_sec.toFixed(2)}s</td>
                      <td className="py-1.5 px-2 text-center">
                        {e.rebuffer_count > 0 && (
                          <span className="badge badge-yellow">{e.rebuffer_count}</span>
                        )}
                      </td>
                      <td className="py-1.5 px-2">
                        {e.errors.map((err) => (
                          <span key={err} className="badge badge-red mr-1">
                            {err}
                          </span>
                        ))}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function RcaTool() {
  const [device, setDevice] = useState("");
  const [isp, setIsp] = useState("");
  const [region, setRegion] = useState("");
  const [maxBitrate, setMaxBitrate] = useState("");
  const [hours, setHours] = useState(24);
  const [selectedSession, setSelectedSession] = useState<string | null>(null);
  const [applied, setApplied] = useState({ device: "", isp: "", region: "", max_bitrate: "", hours: 24 });

  const { data, loading } = useRca(applied);

  const inputClass = "w-full bg-[#0a0f1e] border border-[#1f2937] rounded-lg px-3 py-2 text-sm text-[#f1f5f9] placeholder-[#374151] focus:outline-none focus:border-blue-500/50 transition-colors";

  return (
    <>
      <div className="panel">
        <div className="panel-header">
          <span className="panel-title">Root Cause Analysis</span>
          <span className="badge badge-blue">{data?.data?.length ?? 0} sessions</span>
        </div>
        <div className="p-4 flex flex-col gap-4">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div>
              <label className="block text-xs text-[#64748b] mb-1.5 uppercase tracking-wide">Device</label>
              <input className={inputClass} placeholder="e.g. firetv" value={device} onChange={(e) => setDevice(e.target.value)} />
            </div>
            <div>
              <label className="block text-xs text-[#64748b] mb-1.5 uppercase tracking-wide">ISP</label>
              <input className={inputClass} placeholder="e.g. comcast" value={isp} onChange={(e) => setIsp(e.target.value)} />
            </div>
            <div>
              <label className="block text-xs text-[#64748b] mb-1.5 uppercase tracking-wide">Region</label>
              <input className={inputClass} placeholder="e.g. us-east-1" value={region} onChange={(e) => setRegion(e.target.value)} />
            </div>
            <div>
              <label className="block text-xs text-[#64748b] mb-1.5 uppercase tracking-wide">Max Bitrate (kbps)</label>
              <input className={inputClass} type="number" placeholder="e.g. 4000" value={maxBitrate} onChange={(e) => setMaxBitrate(e.target.value)} />
            </div>
          </div>
          <div className="flex items-center gap-3">
            <div className="flex gap-1">
              {[6, 24, 48, 168].map((h) => (
                <button
                  key={h}
                  onClick={() => setHours(h)}
                  className={clsx(
                    "px-2.5 py-1 rounded text-xs font-medium transition-all",
                    hours === h ? "bg-blue-600 text-white" : "bg-[#1a2236] text-[#94a3b8] border border-[#1f2937]"
                  )}
                >
                  {h}h
                </button>
              ))}
            </div>
            <button
              onClick={() => setApplied({ device, isp, region, max_bitrate: maxBitrate, hours })}
              className="btn-primary ml-auto"
            >
              Apply Filters
            </button>
          </div>
          <div className="overflow-x-auto">
            {loading ? (
              <LoadingBlock rows={5} />
            ) : (
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b border-[#1f2937]">
                    {["Session", "Client", "Device", "ISP", "Region", "Avg Bitrate", "Rebuffers", "Errors", ""].map((h) => (
                      <th key={h} className="text-left py-2 px-3 text-[#64748b] font-medium uppercase tracking-wide">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {(data?.data ?? []).slice(0, 50).map((s) => (
                    <tr key={s.session_id} className="border-b border-[#1f2937]/30 hover:bg-[#1a2236] transition-colors">
                      <td className="py-2 px-3 font-mono text-[#64748b] max-w-[120px] truncate">{s.session_id}</td>
                      <td className="py-2 px-3 font-mono text-[#94a3b8]">{s.client_id}</td>
                      <td className="py-2 px-3 text-[#94a3b8]">{s.device}</td>
                      <td className="py-2 px-3 text-[#94a3b8]">{s.isp}</td>
                      <td className="py-2 px-3 text-[#94a3b8]">{s.region}</td>
                      <td className="py-2 px-3 font-mono text-[#94a3b8]">{s.avg_bitrate?.toFixed(0)} kbps</td>
                      <td className="py-2 px-3 text-center">
                        {s.max_rebuffers > 0 && <span className="badge badge-yellow">{s.max_rebuffers}</span>}
                      </td>
                      <td className="py-2 px-3 text-center">
                        {s.error_events > 0 && <span className="badge badge-red">{s.error_events}</span>}
                      </td>
                      <td className="py-2 px-3">
                        <button
                          onClick={() => setSelectedSession(s.session_id)}
                          className="text-xs text-blue-400 hover:text-blue-300 underline"
                        >
                          Timeline
                        </button>
                      </td>
                    </tr>
                  ))}
                  {(!data?.data || data.data.length === 0) && !loading && (
                    <tr>
                      <td colSpan={9} className="py-8 text-center text-[#64748b]">
                        No sessions match the current filters
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            )}
          </div>
        </div>
      </div>
      {selectedSession && (
        <SessionTimelineModal sessionId={selectedSession} onClose={() => setSelectedSession(null)} />
      )}
    </>
  );
}

function ErrorAnalysis({ days }: { days: number }) {
  const { data, loading } = useErrorBreakdown(days);

  const chartData = useMemo(() => {
    if (!data?.data) return [];
    const grouped: Record<string, Record<string, number>> = {};
    data.data.forEach((row) => {
      const key = format(new Date(row.hour), "MM/dd HH:mm");
      if (!grouped[key]) grouped[key] = {};
      grouped[key][row.error_type] = (grouped[key][row.error_type] ?? 0) + row.error_count;
    });
    return Object.entries(grouped).map(([hour, types]) => ({ hour, ...types }));
  }, [data]);

  const errorTypes = useMemo(
    () => Array.from(new Set(data?.data?.map((r) => r.error_type) ?? [])).sort(),
    [data]
  );

  const ERROR_COLORS = ["#ef4444", "#f97316", "#f59e0b", "#eab308", "#84cc16", "#06b6d4"];

  return (
    <div className="panel">
      <div className="panel-header">
        <span className="panel-title">Error Analysis</span>
      </div>
      <div className="p-4">
        {loading ? (
          <div className="h-48 flex items-center justify-center text-[#64748b] text-sm">Loading...</div>
        ) : chartData.length > 0 ? (
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={chartData} margin={{ top: 5, right: 20, left: 0, bottom: 5 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
              <XAxis dataKey="hour" tick={{ fill: "#64748b", fontSize: 10 }} tickLine={false} interval="preserveStartEnd" />
              <YAxis tick={{ fill: "#64748b", fontSize: 11 }} tickLine={false} axisLine={false} />
              <Tooltip contentStyle={{ background: "#1a2236", border: "1px solid #1f2937", borderRadius: "8px", color: "#f1f5f9", fontSize: "12px" }} />
              <Legend wrapperStyle={{ fontSize: "11px", color: "#94a3b8" }} />
              {errorTypes.map((et, i) => (
                <Bar key={et} dataKey={et} stackId="errors" fill={ERROR_COLORS[i % ERROR_COLORS.length]} radius={i === errorTypes.length - 1 ? [2, 2, 0, 0] : [0, 0, 0, 0]} />
              ))}
            </BarChart>
          </ResponsiveContainer>
        ) : (
          <div className="h-48 flex items-center justify-center text-[#64748b] text-sm">
            Error breakdown populates after warm storage archival
          </div>
        )}
      </div>
    </div>
  );
}

export default function AnalyticsDashboard() {
  const [days, setDays] = useState(7);
  const { data: matrixData } = useDeviceIspMatrix(1440);

  return (
    <div className="flex flex-col gap-5 animate-[fadeIn_0.3s_ease-out]">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-[#f1f5f9]">Analytics Dashboard</h1>
          <p className="text-sm text-[#64748b] mt-0.5">Historical QoE analysis &mdash; PostgreSQL warm store</p>
        </div>
        <DateRangePicker value={days} onChange={setDays} />
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        <BitrateTrendsChart days={days} />
        <QualityDegradationChart days={days} />
      </div>

      <RebufferCohorts days={days} />

      <RcaTool />

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        <div className="panel">
          <div className="panel-header">
            <span className="panel-title">Device / ISP Matrix</span>
            <span className="text-xs text-[#64748b]">Last 24h &mdash; Avg bitrate</span>
          </div>
          <div className="p-4">
            <Heatmap data={matrixData?.data ?? []} />
          </div>
        </div>
        <ErrorAnalysis days={days} />
      </div>
    </div>
  );
}
