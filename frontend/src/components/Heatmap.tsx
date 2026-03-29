import clsx from "clsx";

interface HeatmapCell {
  device: string;
  isp: string;
  avg_bitrate: number;
  event_count: number;
}

interface HeatmapProps {
  data: HeatmapCell[];
  minBitrate?: number;
  maxBitrate?: number;
}

function interpolateColor(t: number): string {
  const stops = [
    { t: 0, r: 239, g: 68, b: 68 },
    { t: 0.3, r: 245, g: 158, b: 11 },
    { t: 0.6, r: 234, g: 179, b: 8 },
    { t: 1, r: 16, g: 185, b: 129 },
  ];

  let lower = stops[0];
  let upper = stops[stops.length - 1];
  for (let i = 0; i < stops.length - 1; i++) {
    if (t >= stops[i].t && t <= stops[i + 1].t) {
      lower = stops[i];
      upper = stops[i + 1];
      break;
    }
  }

  const range = upper.t - lower.t;
  const progress = range === 0 ? 0 : (t - lower.t) / range;
  const r = Math.round(lower.r + (upper.r - lower.r) * progress);
  const g = Math.round(lower.g + (upper.g - lower.g) * progress);
  const b = Math.round(lower.b + (upper.b - lower.b) * progress);
  return `rgb(${r},${g},${b})`;
}

function formatBitrate(kbps: number): string {
  if (kbps >= 1000) return `${(kbps / 1000).toFixed(1)}M`;
  return `${Math.round(kbps)}K`;
}

export default function Heatmap({ data, minBitrate, maxBitrate }: HeatmapProps) {
  if (!data || data.length === 0) {
    return (
      <div className="flex items-center justify-center h-32 text-[#64748b] text-sm">
        No data available
      </div>
    );
  }

  const devices = Array.from(new Set(data.map((d) => d.device))).sort();
  const isps = Array.from(new Set(data.map((d) => d.isp))).sort();

  const allBitrates = data.map((d) => d.avg_bitrate).filter((b) => b > 0);
  const globalMin = minBitrate ?? Math.min(...allBitrates);
  const globalMax = maxBitrate ?? Math.max(...allBitrates);

  const cellMap = new Map<string, HeatmapCell>();
  data.forEach((cell) => {
    cellMap.set(`${cell.device}|${cell.isp}`, cell);
  });

  return (
    <div className="overflow-x-auto scrollbar-thin">
      <table className="w-full text-xs border-collapse">
        <thead>
          <tr>
            <th className="text-left px-3 py-2 text-[#64748b] font-medium w-28 min-w-[7rem]">
              Device / ISP
            </th>
            {isps.map((isp) => (
              <th
                key={isp}
                className="px-2 py-2 text-[#94a3b8] font-medium text-center min-w-[80px] truncate max-w-[90px]"
              >
                {isp}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {devices.map((device) => (
            <tr key={device}>
              <td className="px-3 py-1.5 text-[#94a3b8] font-medium border-r border-[#1f2937]">
                {device}
              </td>
              {isps.map((isp) => {
                const cell = cellMap.get(`${device}|${isp}`);
                if (!cell) {
                  return (
                    <td key={isp} className="px-2 py-1.5 text-center">
                      <div className="w-full h-8 rounded bg-[#1a2236] flex items-center justify-center text-[#374151]">
                        —
                      </div>
                    </td>
                  );
                }
                const t =
                  globalMax === globalMin
                    ? 0.5
                    : Math.max(0, Math.min(1, (cell.avg_bitrate - globalMin) / (globalMax - globalMin)));
                const color = interpolateColor(t);
                return (
                  <td key={isp} className="px-2 py-1.5 text-center">
                    <div
                      className="w-full h-8 rounded flex items-center justify-center font-mono font-medium transition-all duration-300"
                      style={{
                        backgroundColor: `${color}20`,
                        color,
                        border: `1px solid ${color}40`,
                      }}
                      title={`${device} / ${isp}: ${cell.avg_bitrate.toFixed(0)} kbps (${cell.event_count} events)`}
                    >
                      {formatBitrate(cell.avg_bitrate)}
                    </div>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <div className="flex items-center gap-3 mt-3 px-3">
        <span className="text-xs text-[#64748b]">Bitrate:</span>
        <div
          className="h-2 w-32 rounded-full"
          style={{
            background: "linear-gradient(to right, #ef4444, #f59e0b, #eab308, #10b981)",
          }}
        />
        <span className="text-xs text-[#64748b]">
          {formatBitrate(globalMin)} — {formatBitrate(globalMax)}
        </span>
      </div>
    </div>
  );
}
