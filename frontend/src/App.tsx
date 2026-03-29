import { BrowserRouter, Link, Navigate, Route, Routes, useLocation } from "react-router-dom";
import OpsDashboard from "./pages/OpsDashboard";
import AnalyticsDashboard from "./pages/AnalyticsDashboard";
import clsx from "clsx";

function NavBar() {
  const loc = useLocation();
  return (
    <header className="border-b border-[#1f2937] bg-[#0d1424] sticky top-0 z-50">
      <div className="max-w-screen-2xl mx-auto px-6 h-14 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-7 h-7 rounded-lg bg-gradient-to-br from-blue-500 to-cyan-400 flex items-center justify-center">
            <span className="text-xs font-bold text-white">SM</span>
          </div>
          <span className="text-sm font-semibold text-[#f1f5f9] tracking-tight">StreamMetrics</span>
          <span className="text-[#2d3f5a] mx-1">|</span>
          <span className="text-xs text-[#64748b]">QoE Engine</span>
        </div>
        <nav className="flex items-center gap-1">
          <Link
            to="/ops"
            className={clsx(
              "px-4 py-1.5 rounded-lg text-sm font-medium transition-all duration-150",
              loc.pathname === "/ops"
                ? "bg-[#1f2937] text-[#f1f5f9] border border-[#3b82f6]/40"
                : "text-[#94a3b8] hover:text-[#f1f5f9] hover:bg-[#1a2236]"
            )}
          >
            Operations
          </Link>
          <Link
            to="/analytics"
            className={clsx(
              "px-4 py-1.5 rounded-lg text-sm font-medium transition-all duration-150",
              loc.pathname === "/analytics"
                ? "bg-[#1f2937] text-[#f1f5f9] border border-[#8b5cf6]/40"
                : "text-[#94a3b8] hover:text-[#f1f5f9] hover:bg-[#1a2236]"
            )}
          >
            Analytics
          </Link>
        </nav>
        <div className="flex items-center gap-2">
          <span className="text-xs text-[#64748b] font-mono">ClickHouse + PostgreSQL</span>
          <span className="w-2 h-2 rounded-full bg-emerald-400 live-indicator" />
        </div>
      </div>
    </header>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <div className="min-h-screen bg-[#0a0f1e]">
        <NavBar />
        <main className="max-w-screen-2xl mx-auto px-6 py-6">
          <Routes>
            <Route path="/" element={<Navigate to="/ops" replace />} />
            <Route path="/ops" element={<OpsDashboard />} />
            <Route path="/analytics" element={<AnalyticsDashboard />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  );
}
