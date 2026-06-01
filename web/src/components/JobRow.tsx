"use client";

import Link from "next/link";
import { Play, Clock, Wand2, Trash2, CheckCircle2, Loader2, AlertCircle, Sparkles } from "lucide-react";

export interface Job {
  id: string;
  url?: string;
  status: "running" | "done" | "error";
  step: number;
  stepName: string;
  startedAt: string;
  completedAt?: string;
  voice: string;
}

interface JobRowProps {
  job: Job;
  pipelineLength: number;
  onCancel: (jobId: string, event: React.MouseEvent) => void;
  onRetry: (job: Job) => void;
  onDelete: (jobId: string, event: React.MouseEvent) => void;
  getTimeAgo: (dateStr: string) => string;
}

const statusConfig = {
  done: {
    icon: CheckCircle2,
    label: "Hoàn tất",
    color: "text-emerald-700 bg-emerald-50 border-emerald-200 dark:text-emerald-400 dark:bg-emerald-500/10 dark:border-emerald-500/20",
  },
  running: {
    icon: Loader2,
    label: "Đang chạy",
    color: "text-blue-700 bg-blue-50 border-blue-200 dark:text-blue-400 dark:bg-blue-500/10 dark:border-blue-500/20",
  },
  error: {
    icon: AlertCircle,
    label: "Lỗi",
    color: "text-rose-700 bg-rose-50 border-rose-200 dark:text-rose-400 dark:bg-rose-500/10 dark:border-rose-500/20",
  },
};

export function JobRow({
  job,
  pipelineLength,
  onCancel,
  onRetry,
  onDelete,
  getTimeAgo,
}: JobRowProps) {
  const config = statusConfig[job.status] || {
    icon: CirclePlaceholder,
    label: "Chờ",
    color: "text-slate-600 bg-slate-100 border-slate-200 dark:text-slate-400 dark:bg-zinc-800 dark:border-zinc-700",
  };
  const StatusIcon = config.icon;
  const rowProgress = Math.min(100, Math.round((job.step / pipelineLength) * 100));

  return (
    <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-6 p-5 hover:bg-slate-50 dark:hover:bg-zinc-800/40 border-b border-slate-100 dark:border-zinc-800/60 transition duration-150">
      <div className="flex items-center gap-4.5 min-w-0 flex-1 text-left">
        {/* Play thumbnail square */}
        <div className="h-14 w-14 overflow-hidden rounded-xl border border-slate-200 dark:border-zinc-700 bg-slate-100 dark:bg-zinc-800 flex-shrink-0 relative flex items-center justify-center">
          {job.status === "running" ? (
            <Loader2 className="h-5 w-5 text-blue-600 dark:text-blue-400 animate-spin" />
          ) : (
            <Play className="h-5 w-5 text-slate-400 dark:text-zinc-500 group-hover:text-blue-600 transition duration-150" fill="currentColor" />
          )}
        </div>

        {/* Middle Info: Link & Details */}
        <div className="min-w-0 flex-1 space-y-1.5">
          <p className="truncate text-sm font-bold text-slate-800 dark:text-slate-100" title={job.url}>
            {job.url || `Video job #${job.id.slice(0, 8)}`}
          </p>

          {job.status === "running" ? (
            <div className="w-full max-w-xs space-y-1.5">
              <div className="h-1.5 w-full bg-slate-100 dark:bg-zinc-800 rounded-full overflow-hidden">
                <div
                  className="h-full bg-gradient-to-r from-blue-600 to-purple-500 rounded-full transition-all duration-500"
                  style={{ width: `${rowProgress}%` }}
                />
              </div>
              <span className="text-[10px] text-blue-600 dark:text-blue-400 font-extrabold flex items-center gap-1.5 uppercase tracking-wide">
                <Sparkles className="h-3 w-3 animate-spin" />
                Bước {job.step}/{pipelineLength} · {job.stepName}
              </span>
            </div>
          ) : (
            <div className="flex flex-wrap items-center gap-2.5 text-xs text-slate-500 dark:text-slate-400 font-semibold">
              <span className="inline-flex items-center gap-1">
                <Clock className="h-3.5 w-3.5 text-slate-400" /> {getTimeAgo(job.startedAt)}
              </span>
              <span className="text-slate-350 dark:text-zinc-700">•</span>
              <span className="inline-flex items-center gap-1">
                <Wand2 className="h-3.5 w-3.5 text-slate-400" /> {job.voice}
              </span>
              <span className="text-slate-350 dark:text-zinc-700">•</span>
              <span className="font-mono text-[10px] text-slate-500 bg-slate-100 dark:bg-zinc-800 px-2 py-0.5 rounded border border-slate-200 dark:border-zinc-700">
                {job.id.slice(0, 8)}
              </span>
            </div>
          )}
        </div>
      </div>

      {/* Right Side Actions & Status */}
      <div className="flex items-center gap-4.5 w-full md:w-auto justify-between md:justify-end">
        <div
          className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-bold ${config.color}`}
        >
          <StatusIcon className={`h-3.5 w-3.5 ${job.status === "running" ? "animate-spin" : ""}`} />
          {config.label}
        </div>

        <div className="flex items-center gap-2.5">
          <Link
            href={`/job/${job.id}`}
            className="rounded-xl bg-white dark:bg-zinc-800 border border-slate-200 dark:border-zinc-700 px-4 py-2 text-xs font-extrabold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-zinc-700 hover:text-slate-900 dark:hover:text-white transition duration-150 shadow-sm"
          >
            Chi tiết
          </Link>
          {job.status === "running" && (
            <button
              onClick={(e) => onCancel(job.id, e)}
              className="rounded-xl bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/20 px-3.5 py-2 text-xs font-extrabold text-rose-600 dark:text-rose-400 hover:bg-rose-100 dark:hover:bg-rose-500/20 transition duration-150"
            >
              Dừng
            </button>
          )}
          {job.status === "error" && (
            <button
              onClick={() => onRetry(job)}
              className="rounded-xl bg-blue-50 dark:bg-blue-500/10 border border-blue-200 dark:border-blue-500/20 px-3.5 py-2 text-xs font-extrabold text-blue-600 dark:text-blue-450 hover:bg-blue-100 dark:hover:bg-blue-500/20 transition duration-150"
            >
              Chạy lại
            </button>
          )}
          <button
            onClick={(e) => onDelete(job.id, e)}
            className="p-2.5 rounded-xl bg-white dark:bg-zinc-850 border border-slate-200 dark:border-zinc-700 text-slate-400 dark:text-zinc-500 hover:bg-rose-50 dark:hover:bg-rose-500/15 hover:text-rose-600 dark:hover:text-rose-400 hover:border-rose-200 dark:hover:border-rose-500/30 transition duration-150"
            title="Xóa job"
          >
            <Trash2 className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  );
}

function CirclePlaceholder(props: any) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" {...props}>
      <circle cx="12" cy="12" r="10" />
    </svg>
  );
}
