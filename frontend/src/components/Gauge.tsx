import { useEffect, useRef, useState } from "react";

interface GaugeProps {
  value: number;
  min?: number;
  max?: number;
  label: string;
  unit?: string;
  thresholds?: { warn: number; crit: number };
  size?: number;
}

function getColor(value: number, thresholds: { warn: number; crit: number }, max: number): string {
  const pct = value / max;
  const warnPct = thresholds.warn / max;
  const critPct = thresholds.crit / max;
  if (pct >= critPct) return "#ef4444";
  if (pct >= warnPct) return "#f59e0b";
  return "#10b981";
}

export default function Gauge({
  value,
  min = 0,
  max = 100,
  label,
  unit = "",
  thresholds = { warn: 60, crit: 80 },
  size = 120,
}: GaugeProps) {
  const [animated, setAnimated] = useState(min);
  const rafRef = useRef<number | null>(null);
  const startRef = useRef<number | null>(null);
  const fromRef = useRef(min);

  useEffect(() => {
    const from = fromRef.current;
    const to = Math.max(min, Math.min(max, value));
    const duration = 700;

    const animate = (ts: number) => {
      if (!startRef.current) startRef.current = ts;
      const elapsed = ts - startRef.current;
      const progress = Math.min(elapsed / duration, 1);
      const eased = 1 - Math.pow(1 - progress, 3);
      const current = from + (to - from) * eased;
      setAnimated(current);
      fromRef.current = current;
      if (progress < 1) {
        rafRef.current = requestAnimationFrame(animate);
      } else {
        startRef.current = null;
        fromRef.current = to;
      }
    };

    if (rafRef.current) cancelAnimationFrame(rafRef.current);
    startRef.current = null;
    rafRef.current = requestAnimationFrame(animate);

    return () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
    };
  }, [value, min, max]);

  const radius = size * 0.38;
  const cx = size / 2;
  const cy = size / 2;
  const strokeWidth = size * 0.09;
  const startAngle = -210;
  const totalAngle = 240;

  function polarToXY(angle: number, r: number) {
    const rad = ((angle - 90) * Math.PI) / 180;
    return { x: cx + r * Math.cos(rad), y: cy + r * Math.sin(rad) };
  }

  function describeArc(start: number, end: number, r: number) {
    const s = polarToXY(start, r);
    const e = polarToXY(end, r);
    const large = end - start > 180 ? 1 : 0;
    return `M ${s.x} ${s.y} A ${r} ${r} 0 ${large} 1 ${e.x} ${e.y}`;
  }

  const pct = (animated - min) / (max - min);
  const fillAngle = startAngle + totalAngle * pct;
  const color = getColor(animated, thresholds, max);

  const trackPath = describeArc(startAngle, startAngle + totalAngle, radius);
  const fillPath = pct > 0 ? describeArc(startAngle, fillAngle, radius) : "";

  return (
    <div className="flex flex-col items-center gap-1">
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`}>
        <path
          d={trackPath}
          fill="none"
          stroke="#1f2937"
          strokeWidth={strokeWidth}
          strokeLinecap="round"
        />
        {fillPath && (
          <path
            d={fillPath}
            fill="none"
            stroke={color}
            strokeWidth={strokeWidth}
            strokeLinecap="round"
            style={{ filter: `drop-shadow(0 0 4px ${color}60)` }}
          />
        )}
        <text
          x={cx}
          y={cy - 2}
          textAnchor="middle"
          dominantBaseline="middle"
          fill={color}
          fontSize={size * 0.18}
          fontWeight="700"
          fontFamily="Inter, sans-serif"
        >
          {typeof value === "number" ? value.toFixed(1) : value}
        </text>
        <text
          x={cx}
          y={cy + size * 0.14}
          textAnchor="middle"
          fill="#64748b"
          fontSize={size * 0.1}
          fontFamily="Inter, sans-serif"
        >
          {unit}
        </text>
      </svg>
      <span className="text-xs text-[#94a3b8] text-center leading-tight">{label}</span>
    </div>
  );
}
