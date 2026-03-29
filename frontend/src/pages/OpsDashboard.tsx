import clsx from "clsx";
import { useMemo } from "react";
import {
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  Legend,
} from "recharts";
import Heatmap from "../components/Heatmap";
import StatCard from "../components/StatCard";
import { useWebSocket } from "../hooks/useWebSocket";
import { format } from "date-fns";

const QUALITY_COLORS: Record<string, string> = {
  "4K": "#06b6d4",
  "1080p": "#3b82f6",
  "720p": "#8b5cf6",
  "480p": "#f59e0b",
  Low: "#ef4444",
};

const REGION_COLORS = [
  "#3b82f6",
  "#06b6d4",
  "#10b981",
  "#8b5cf6",
  "#f59e0b",
  "#f97316",
];

function ConnectionBadge({ status }: { status: string }) {
  return (
    <div className="flex items-center gap-1.5">
      <span
        className={clsx("w-2 h-2 rounded-full", {
          "bg-emerald-400 live-indicator": status === "connected",
          "bg-yellow-400": status === "connecting",
          "bg-red-400": status === "disconnected" || status === "error",
        })}
      />
      <span className="text-xs text-[#64748b] capitalize">{status}</span>
    </div>
  );
}

function AlertPanel({
  alerts,
}: {
  alerts: Array<{ alert_type: string; severity: string; message: string; timestamp: string }>;
}) {
  if (alerts.length === 0) {
    return (
      <div className="flex items-center gap-2 px-4 py-3 rounded-lg bg-emerald-900/20 border border-emerald-800/30">
        <span className="w-2 h-2 rounded-full bg-emerald-400" />
        <span className="text-sm text-emerald-400">All systems nominal</span>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-2">
      {alerts.map((a, i) => (
        <div
          key={i}
          className={clsx("flex items-start gap-3 px-4 py-3 rounded-lg border", {
            "bg-red-900/20 border-red-800/40 text-red-400": a.severity === "critical",
            "bg-yellow-900/20 border-yellow-800/40 text-yellow-400": a.severity === "warning",
          })}
        >
          <span
            className={clsx("w-2 h-2 rounded-full mt-1 flex-shrink-0 live-indicator", {
              "bg-red-400": a.severity === "critical",
              "bg-yellow-400": a.severity === "warning",
            })}
          />
          <div className="flex flex-col gap-0.5 min-w-0">
            <span className="text-sm font-medium truncate">{a.message}</span>
            <span className="text-xs opacity-60">
              {a.alert_type.replaceAll("_", " ")} &middot;{" "}
              {format(new Date(a.timestamp), "HH:mm:ss")}
            </span>
          </div>
        </div>
      ))}
    </div>
  );
}

function ErrorHeatmapGrid({
  errors,
}: {
  errors: Array<{ error_type: string; region: string; count: number }>;
}) {
  const errorTypes = Array.from(new Set(errors.map((e) => e.error_type))).sort();
  const regions = Array.from(new Set(errors.map((e) => e.region))).sort();
  const maxCount = Math.max(...errors.map((e) => e.count), 1);

  const cellMap = new Map<string, number>();
  errors.forEach((e) => cellMap.set(`${e.error_type}|${e.region}`, e.count));

  if (errorTypes.length === 0) {
    return (
      <div className="flex items-center justify-center h-24 text-[#64748b] text-sm">
        No errors in last 5 minutes
      </div>
    );
  }

  return (
    <div className="overflow-x-auto scrollbar-thin">
      <table className="w-full text-xs border-collapse">
        <thead>
          <tr>
            <th className="text-left px-3 py-2 text-[#64748b] font-medium">Error Type</th>
            {regions.map((r) => (
              <th key={r} className="px-2 py-2 text-[#94a3b8] text-center min-w-[80px]">
                {r}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {errorTypes.map((et) => (
            <tr key={et}>
              <td className="px-3 py-1.5 text-[#94a3b8] border-r border-[#1f2937] font-mono">
                {et}
              </td>
              {regions.map((r) => {
                const count = cellMap.get(`${et}|${r}`) ?? 0;
                const intensity = count / maxCount;
                return (
                  <td key={r} className="px-2 py-1.5 text-center">
                    {count > 0 ? (
                      <div
                        className="w-full h-7 rounded flex items-center justify-center font-medium font-mono"
                        style={{
                          backgroundColor: `rgba(239,68,68,${intensity * 0.7 + 0.1})`,
                          color: intensity > 0.4 ? "#fca5a5" : "#ef4444",
                          border: "1px solid rgba(239,68,68,0.3)",
                        }}
                      >
                        {count}
                      </div>
                    ) : (
                      <div className="w-full h-7 rounded bg-[#1a2236] flex items-center justify-center text-[#374151]">
                        0
                      </div>
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function OpsDashboard() {
  const { status, data, lastUpdate } = useWebSocket();

  const qualityPieData = useMemo(() => {
    if (!data?.quality_distribution) return [];
    return Object.entries(data.quality_distribution).map(([name, value]) => ({
      name,
      value: parseFloat((value * 100).toFixed(1)),
    }));
  }, [data?.quality_distribution]);

  const bitrateTimelineData = useMemo(() => {
    if (!data?.bitrate_timeline) return [];
    const grouped: Record<string, Record<string, number>> = {};
    data.bitrate_timeline.forEach((row) => {
      const key = row.minute;
      if (!grouped[key]) grouped[key] = {};
      grouped[key][row.region] = row.avg_bitrate;
    });
    return Object.entries(grouped)
      .map(([minute, regions]) => ({ minute: format(new Date(minute), "HH:mm"), ...regions }))
      .slice(-60);
  }, [data?.bitrate_timeline]);

  const regions = useMemo(
    () => Array.from(new Set(data?.bitrate_timeline?.map((r) => r.region) ?? [])).sort(),
    [data?.bitrate_timeline]
  );

  return (
    <div className="flex flex-col gap-5 animate-[fadeIn_0.3s_ease-out]">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-[#f1f5f9]">Operations Dashboard</h1>
          <p className="text-sm text-[#64748b] mt-0.5">Real-time QoE monitoring &mdash; 5-min rolling window</p>
        </div>
        <div className="flex items-center gap-4">
          <ConnectionBadge status={status} />
          {lastUpdate && (
            <span className="text-xs text-[#64748b] font-mono">
              {format(lastUpdate, "HH:mm:ss")}
            </span>
          )}
        </div>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          label="Concurrent Viewers"
          value={data?.concurrent_viewers ?? 0}
          color="cyan"
          live
          subtext="5-min window"
        />
        <StatCard
          label="Avg Bitrate"
          value={data ? Math.round(data.avg_bitrate_kbps) : 0}
          unit="kbps"
          color="blue"
          live
          subtext={
            data?.avg_bitrate_kbps
              ? data.avg_bitrate_kbps >= 8000
                ? "1080p+"
                : data.avg_bitrate_kbps >= 4000
                ? "720p"
                : "Below 720p"
              : ""
          }
        />
        <StatCard
          label="Rebuffer Rate"
          value={data ? parseFloat((data.rebuffer_rate * 100).toFixed(1)) : 0}
          unit="%"
          color={!data || data.rebuffer_rate <= 0.05 ? "green" : "yellow"}
          live
          subtext="Threshold: 5%"
        />
        <StatCard
          label="Error Rate"
          value={data ? parseFloat((data.error_rate * 100).toFixed(2)) : 0}
          unit="%"
          color={!data || data.error_rate <= 0.02 ? "green" : "red"}
          live
          subtext="Threshold: 2%"
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="panel">
          <div className="panel-header">
            <span className="panel-title">Quality Distribution</span>
            <span className="text-xs text-[#64748b]">5-min</span>
          </div>
          <div className="p-4 flex flex-col items-center">
            {qualityPieData.length > 0 ? (
              <ResponsiveContainer width="100%" height={200}>
                <PieChart>
                  <Pie
                    data={qualityPieData}
                    cx="50%"
                    cy="50%"
                    innerRadius={55}
                    outerRadius={80}
                    paddingAngle={3}
                    dataKey="value"
                  >
                    {qualityPieData.map((entry) => (
                      <Cell
                        key={entry.name}
                        fill={QUALITY_COLORS[entry.name] ?? "#64748b"}
                        stroke="transparent"
                      />
                    ))}
                  </Pie>
                  <Tooltip
                    formatter={(v) => [`${v}%`, ""]}
                    contentStyle={{
                      background: "#1a2236",
                      border: "1px solid #1f2937",
                      borderRadius: "8px",
                      color: "#f1f5f9",
                      fontSize: "12px",
                    }}
                  />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <div className="h-48 flex items-center justify-center text-[#64748b] text-sm">
                Waiting for data...
              </div>
            )}
            <div className="flex flex-wrap justify-center gap-x-3 gap-y-1.5 mt-1">
              {qualityPieData.map((entry) => (
                <div key={entry.name} className="flex items-center gap-1.5">
                  <span
                    className="w-2.5 h-2.5 rounded-sm"
                    style={{ backgroundColor: QUALITY_COLORS[entry.name] }}
                  />
                  <span className="text-xs text-[#94a3b8]">
                    {entry.name} {entry.value}%
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>

        <div className="panel lg:col-span-2">
          <div className="panel-header">
            <span className="panel-title">Active Alerts</span>
            {data?.alerts && data.alerts.length > 0 && (
              <span className="badge badge-red">{data.alerts.length}</span>
            )}
          </div>
          <div className="p-4">
            <AlertPanel alerts={data?.alerts ?? []} />
          </div>
        </div>
      </div>

      <div className="panel">
        <div className="panel-header">
          <span className="panel-title">Bitrate by Region &mdash; Last Hour</span>
          <span className="text-xs text-[#64748b]">1-min resolution</span>
        </div>
        <div className="p-4">
          {bitrateTimelineData.length > 0 ? (
            <ResponsiveContainer width="100%" height={220}>
              <LineChart data={bitrateTimelineData} margin={{ top: 5, right: 20, left: 0, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                <XAxis
                  dataKey="minute"
                  tick={{ fill: "#64748b", fontSize: 11 }}
                  tickLine={false}
                  interval="preserveStartEnd"
                />
                <YAxis
                  tick={{ fill: "#64748b", fontSize: 11 }}
                  tickLine={false}
                  axisLine={false}
                  tickFormatter={(v) => `${(v / 1000).toFixed(0)}M`}
                />
                <Tooltip
                  formatter={(v: number) => [`${v.toFixed(0)} kbps`, ""]}
                  contentStyle={{
                    background: "#1a2236",
                    border: "1px solid #1f2937",
                    borderRadius: "8px",
                    color: "#f1f5f9",
                    fontSize: "12px",
                  }}
                />
                <Legend wrapperStyle={{ fontSize: "12px", color: "#94a3b8" }} />
                {regions.map((region, idx) => (
                  <Line
                    key={region}
                    type="monotone"
                    dataKey={region}
                    stroke={REGION_COLORS[idx % REGION_COLORS.length]}
                    strokeWidth={2}
                    dot={false}
                    activeDot={{ r: 3 }}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <div className="h-48 flex items-center justify-center text-[#64748b] text-sm">
              Collecting timeline data...
            </div>
          )}
        </div>
      </div>

      <div className="panel">
        <div className="panel-header">
          <span className="panel-title">Error Heatmap</span>
          <span className="text-xs text-[#64748b]">Error type x Region &mdash; Last 5 min</span>
        </div>
        <div className="p-4">
          <ErrorHeatmapGrid errors={data?.errors_last_5min ?? []} />
        </div>
      </div>

      <div className="panel">
        <div className="panel-header">
          <span className="panel-title">Device / ISP Performance Matrix</span>
          <span className="text-xs text-[#64748b]">Avg bitrate &mdash; Last 60 min</span>
        </div>
        <div className="p-4">
          <Heatmap data={data?.device_isp_matrix ?? []} />
        </div>
      </div>

      <div className="panel">
        <div className="panel-header">
          <span className="panel-title">Bitrate by Device & ISP</span>
        </div>
        <div className="p-4 grid grid-cols-1 md:grid-cols-2 gap-6">
          <div>
            <p className="text-xs text-[#64748b] uppercase tracking-widest mb-3">By Device</p>
            <div className="flex flex-col gap-2">
              {Object.entries(data?.bitrate_by_device ?? {})
                .sort((a, b) => b[1] - a[1])
                .map(([device, bitrate]) => (
                  <div key={device} className="flex items-center gap-3">
                    <span className="text-xs text-[#94a3b8] w-24 truncate">{device}</span>
                    <div className="flex-1 h-5 bg-[#1a2236] rounded-full overflow-hidden">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-blue-600 to-cyan-500 transition-all duration-500"
                        style={{
                          width: `${Math.min(100, (bitrate / 20000) * 100)}%`,
                        }}
                      />
                    </div>
                    <span className="text-xs font-mono text-[#f1f5f9] w-20 text-right">
                      {bitrate.toFixed(0)} kbps
                    </span>
                  </div>
                ))}
            </div>
          </div>
          <div>
            <p className="text-xs text-[#64748b] uppercase tracking-widest mb-3">By ISP</p>
            <div className="flex flex-col gap-2">
              {Object.entries(data?.bitrate_by_isp ?? {})
                .sort((a, b) => b[1] - a[1])
                .map(([isp, bitrate]) => (
                  <div key={isp} className="flex items-center gap-3">
                    <span className="text-xs text-[#94a3b8] w-24 truncate">{isp}</span>
                    <div className="flex-1 h-5 bg-[#1a2236] rounded-full overflow-hidden">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-purple-600 to-blue-500 transition-all duration-500"
                        style={{
                          width: `${Math.min(100, (bitrate / 20000) * 100)}%`,
                        }}
                      />
                    </div>
                    <span className="text-xs font-mono text-[#f1f5f9] w-20 text-right">
                      {bitrate.toFixed(0)} kbps
                    </span>
                  </div>
                ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
