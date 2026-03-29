import clsx from "clsx";
import { useEffect, useRef, useState } from "react";

interface StatCardProps {
  label: string;
  value: string | number;
  unit?: string;
  trend?: "up" | "down" | "neutral";
  trendValue?: string;
  color?: "blue" | "cyan" | "green" | "yellow" | "red" | "purple";
  live?: boolean;
  subtext?: string;
}

const colorMap = {
  blue: {
    text: "text-blue-400",
    bg: "bg-blue-500/10",
    border: "border-blue-500/20",
    dot: "bg-blue-400",
    glow: "shadow-blue-500/10",
  },
  cyan: {
    text: "text-cyan-400",
    bg: "bg-cyan-500/10",
    border: "border-cyan-500/20",
    dot: "bg-cyan-400",
    glow: "shadow-cyan-500/10",
  },
  green: {
    text: "text-emerald-400",
    bg: "bg-emerald-500/10",
    border: "border-emerald-500/20",
    dot: "bg-emerald-400",
    glow: "shadow-emerald-500/10",
  },
  yellow: {
    text: "text-yellow-400",
    bg: "bg-yellow-500/10",
    border: "border-yellow-500/20",
    dot: "bg-yellow-400",
    glow: "shadow-yellow-500/10",
  },
  red: {
    text: "text-red-400",
    bg: "bg-red-500/10",
    border: "border-red-500/20",
    dot: "bg-red-400",
    glow: "shadow-red-500/10",
  },
  purple: {
    text: "text-purple-400",
    bg: "bg-purple-500/10",
    border: "border-purple-500/20",
    dot: "bg-purple-400",
    glow: "shadow-purple-500/10",
  },
};

function useAnimatedValue(target: number): number {
  const [current, setCurrent] = useState(target);
  const rafRef = useRef<number | null>(null);
  const startRef = useRef<number | null>(null);
  const fromRef = useRef(target);

  useEffect(() => {
    fromRef.current = current;
    const from = current;
    const to = target;
    const duration = 600;

    const animate = (ts: number) => {
      if (!startRef.current) startRef.current = ts;
      const elapsed = ts - startRef.current;
      const progress = Math.min(elapsed / duration, 1);
      const eased = 1 - Math.pow(1 - progress, 3);
      setCurrent(from + (to - from) * eased);
      if (progress < 1) {
        rafRef.current = requestAnimationFrame(animate);
      } else {
        startRef.current = null;
      }
    };

    if (rafRef.current) cancelAnimationFrame(rafRef.current);
    startRef.current = null;
    rafRef.current = requestAnimationFrame(animate);

    return () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
    };
  }, [target]);

  return current;
}

export default function StatCard({
  label,
  value,
  unit,
  trend,
  trendValue,
  color = "blue",
  live = false,
  subtext,
}: StatCardProps) {
  const numericValue = typeof value === "number" ? value : parseFloat(String(value)) || 0;
  const animated = useAnimatedValue(numericValue);
  const colors = colorMap[color];

  const displayValue =
    typeof value === "number"
      ? Number.isInteger(value)
        ? Math.round(animated).toLocaleString()
        : animated.toFixed(1)
      : value;

  return (
    <div
      className={clsx(
        "panel p-5 flex flex-col gap-3 relative overflow-hidden",
        `shadow-lg ${colors.glow}`
      )}
    >
      <div
        className={clsx(
          "absolute top-0 right-0 w-32 h-32 rounded-full opacity-5 blur-3xl pointer-events-none",
          colors.dot
        )}
      />
      <div className="flex items-center justify-between">
        <span className="metric-label">{label}</span>
        {live && (
          <div className="flex items-center gap-1.5">
            <span className={clsx("w-1.5 h-1.5 rounded-full live-indicator", colors.dot)} />
            <span className="text-xs text-[#64748b]">LIVE</span>
          </div>
        )}
      </div>
      <div className="flex items-end gap-2">
        <span className={clsx("metric-value", colors.text)}>{displayValue}</span>
        {unit && <span className="text-[#64748b] text-sm mb-0.5">{unit}</span>}
      </div>
      <div className="flex items-center justify-between">
        {subtext && <span className="text-xs text-[#64748b]">{subtext}</span>}
        {trend && trendValue && (
          <span
            className={clsx(
              "text-xs font-medium",
              trend === "up" ? "text-emerald-400" : trend === "down" ? "text-red-400" : "text-[#64748b]"
            )}
          >
            {trend === "up" ? "+" : trend === "down" ? "-" : ""}
            {trendValue}
          </span>
        )}
      </div>
    </div>
  );
}
