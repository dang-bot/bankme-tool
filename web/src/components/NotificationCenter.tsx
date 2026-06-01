"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, Bell, CheckCircle2, Loader2, X } from "lucide-react";
import Link from "next/link";

interface StatsResponse {
  jobs: { running: number; error: number; done: number; total: number };
  recent: { id: string; status?: string; stepName?: string; url?: string | null }[];
}

interface HealthResponse {
  score: number;
  items: { key: string; label: string; status: string }[];
}

export function NotificationCenter() {
  const [open, setOpen] = useState(false);
  const [stats, setStats] = useState<StatsResponse | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);

  useEffect(() => {
    Promise.all([
      fetch("/api/stats").then((res) => res.json()).catch(() => null),
      fetch("/api/health").then((res) => res.json()).catch(() => null),
    ]).then(([statsData, healthData]) => {
      setStats(statsData);
      setHealth(healthData);
    });
  }, []);

  const warnings = health?.items.filter((item) => item.status !== "ok") || [];
  const count = (stats?.jobs.error || 0) + warnings.length;

  return (
    <div className="fixed right-5 top-5 z-[75]">
      <button 
        onClick={() => setOpen((value) => !value)} 
        className="relative flex h-12 w-12 items-center justify-center rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 text-slate-700 dark:text-slate-200 shadow-lg hover:border-slate-350 dark:hover:border-zinc-700 transition"
      >
        <Bell className="h-5 w-5" />
        {count > 0 && (
          <span className="absolute -right-1 -top-1 flex h-5 min-w-5 items-center justify-center rounded-full bg-rose-500 px-1.5 text-[9px] font-extrabold text-white">
            {count}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 mt-3 w-[360px] overflow-hidden rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 shadow-premium animate-in fade-in slide-in-from-top-2 duration-150">
          <div className="flex items-center justify-between border-b border-slate-100 dark:border-zinc-850 p-4.5">
            <h2 className="font-extrabold text-xs text-slate-800 dark:text-white uppercase tracking-wider">Notifications</h2>
            <button 
              onClick={() => setOpen(false)} 
              className="rounded-full bg-slate-100 dark:bg-zinc-800 p-1.5 text-slate-500 hover:text-slate-900 dark:hover:text-white transition"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          <div className="max-h-96 overflow-auto p-3.5 space-y-2">
            {!stats && !health && (
              <div className="flex items-center gap-2 p-4 text-xs font-bold text-slate-500 justify-center">
                <Loader2 className="h-4 w-4 animate-spin text-blue-600" />
                Loading notifications...
              </div>
            )}
            
            {stats && (
              <div className="rounded-xl border border-blue-100 dark:border-blue-500/10 bg-blue-50/50 dark:bg-blue-500/5 p-4 text-left">
                <div className="flex items-center gap-2 text-xs font-bold text-blue-700 dark:text-blue-400">
                  <CheckCircle2 className="h-4.5 w-4.5" />
                  Queue Summary
                </div>
                <p className="mt-2 text-xs text-slate-500 dark:text-slate-400 font-semibold">
                  {stats.jobs.running} đang chạy · {stats.jobs.error} lỗi · {stats.jobs.done} hoàn thành
                </p>
              </div>
            )}
            
            {warnings.map((item) => (
              <Link 
                key={item.key} 
                href="/settings" 
                className="block rounded-xl border border-amber-200 dark:border-amber-500/20 bg-amber-50 dark:bg-amber-500/5 p-4 text-xs text-amber-700 dark:text-amber-400 font-bold hover:bg-amber-100/50 transition text-left"
              >
                <AlertTriangle className="mr-2 inline h-4 w-4 text-amber-500" />
                {item.label}: {item.status}
              </Link>
            ))}
            
            {stats?.recent?.slice(0, 4).map((job) => (
              <Link 
                key={job.id} 
                href={`/job/${job.id}`} 
                className="block rounded-xl border border-slate-150 dark:border-zinc-800 bg-slate-50/30 dark:bg-zinc-950/20 p-4 text-xs text-slate-700 dark:text-slate-300 hover:bg-slate-100/50 dark:hover:bg-zinc-800/50 transition text-left"
              >
                <span className="font-extrabold uppercase text-[10px] text-blue-650 dark:text-blue-400">{job.status || "unknown"}</span>
                <p className="mt-1.5 truncate font-semibold text-slate-500 dark:text-slate-400">{job.stepName || job.url || job.id}</p>
              </Link>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
