"use client";

import { useEffect, useMemo, useState } from "react";
import { 
  Activity, 
  AlertCircle, 
  BarChart3, 
  CheckCircle2, 
  Database, 
  Gauge, 
  HardDrive, 
  Loader2, 
  Radio, 
  TrendingUp, 
  Zap, 
  HelpCircle,
  Clock,
  Sparkles,
  ArrowRight,
  TrendingDown,
  LayoutDashboard
} from "lucide-react";
import Link from "next/link";

interface StatsData {
  jobs: { total: number; done: number; running: number; error: number; successRate: number };
  output: { count: number; totalBytes: number; totalSizeLabel: string };
  activity: { date: string; count: number; done: number; error: number }[];
  recent: { id: string; status?: string; step?: number; stepName?: string; startedAt?: string; voice?: string; url?: string | null }[];
  pipeline: { averageStep: number; queuePressure: string };
}

export default function StatsPage() {
  const [data, setData] = useState<StatsData | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch("/api/stats")
      .then((res) => res.json())
      .then(setData)
      .catch((err) => console.error("Error fetching stats:", err))
      .finally(() => setLoading(false));
  }, []);

  const maxActivity = useMemo(() => {
    if (!data?.activity?.length) return 1;
    return Math.max(1, ...data.activity.map((item) => item.count));
  }, [data]);

  if (loading) {
    return (
      <div className="flex h-96 items-center justify-center bg-transparent">
        <div className="text-center space-y-4">
          <Loader2 className="mx-auto h-12 w-12 animate-spin text-blue-600" />
          <p className="text-xs font-extrabold text-slate-500 uppercase tracking-widest">Đang tải phân tích hệ thống...</p>
        </div>
      </div>
    );
  }

  const stats = data || fallback;

  return (
    <div className="space-y-7 pb-16 font-sans text-slate-800 dark:text-slate-100 bg-transparent text-left animate-in fade-in duration-300">
      {/* Premium Header */}
      <section className="relative overflow-hidden rounded-[24px] border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-8 shadow-[0_12px_30px_rgba(15,23,42,0.06)]">
        <div className="absolute right-12 top-6 h-40 w-40 rounded-full bg-gradient-to-tr from-blue-500/10 via-violet-500/5 to-cyan-500/5 blur-3xl" />
        <div className="flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between relative">
          <div className="text-left space-y-3">
            <div className="inline-flex items-center gap-2 rounded-full border border-blue-200 dark:border-blue-500/20 bg-blue-50 dark:bg-blue-500/10 px-3.5 py-1.5 text-xs font-bold text-blue-700 dark:text-blue-400 uppercase tracking-widest">
              <BarChart3 className="h-4 w-4 text-blue-650" />
              Performance command center
            </div>
            <h1 className="text-3xl font-black tracking-tight text-slate-900 dark:text-white font-sans">
              Hiệu suất & Hoạt động
            </h1>
            <p className="max-w-2xl text-sm text-slate-650 dark:text-slate-350 leading-relaxed font-medium">
              Theo dõi thời gian thực lưu lượng hàng chờ, tỷ lệ thành công, đĩa lưu trữ đệm và chi tiết biên dịch của Studio.
            </p>
          </div>
          
          <div className="premium-card min-w-56 p-5 border border-slate-200 dark:border-zinc-800 text-left bg-white dark:bg-zinc-900 shadow-md flex-shrink-0">
            <span className="text-[10px] font-black uppercase tracking-widest text-slate-500 dark:text-slate-450 block">Queue Pressure</span>
            <span className="mt-2 text-3xl font-black capitalize text-slate-900 dark:text-white block font-sans tracking-tight">
              {stats.pipeline.queuePressure === "idle" ? "Nhẹ nhàng (Idle)" : stats.pipeline.queuePressure}
            </span>
            <span className="text-[9px] text-blue-650 dark:text-blue-400 font-extrabold block mt-1.5 uppercase tracking-wider">Hệ thống cân bằng</span>
          </div>
        </div>
      </section>

      {/* 4 Stat Cards */}
      <section className="grid gap-6 md:grid-cols-2 xl:grid-cols-4">
        <MetricCard 
          icon={Radio} 
          label="Tổng Số Video Đã Nhận" 
          value={stats.jobs.total} 
          subText="Tổng lượng link import"
          bgClass="from-blue-500/10 to-indigo-500/5 border-blue-500/20" 
          iconColor="text-blue-600" 
        />
        <MetricCard 
          icon={CheckCircle2} 
          label="Tỷ Lệ Thành Công" 
          value={`${stats.jobs.successRate}%`} 
          subText="Tách tiếng & render chuẩn"
          bgClass="from-emerald-500/10 to-teal-500/5 border-emerald-500/20" 
          iconColor="text-emerald-600" 
        />
        <MetricCard 
          icon={Activity} 
          label="Đang Xử Lý (Active)" 
          value={stats.jobs.running} 
          subText="Jobs chạy nền song song"
          bgClass="from-purple-500/10 to-indigo-500/5 border-purple-500/20" 
          iconColor="text-purple-650" 
        />
        <MetricCard 
          icon={HardDrive} 
          label="Ổ Đĩa Đã Sử Dụng" 
          value={stats.output.totalSizeLabel} 
          subText="Thư mục data/output cache"
          bgClass="from-amber-500/10 to-orange-500/5 border-amber-500/20" 
          iconColor="text-amber-600" 
        />
      </section>

      {/* Daily Activity Chart & Pipeline Efficiency */}
      <section className="grid gap-6 xl:grid-cols-[1fr_380px]">
        {/* Daily Activity */}
        <div className="premium-card p-6.5 bg-white dark:bg-zinc-900 border border-slate-200 dark:border-zinc-800 shadow-[0_12px_30px_rgba(15,23,42,0.06)]">
          <div className="mb-6 flex items-center justify-between border-b border-slate-100 dark:border-zinc-850 pb-4">
            <div>
              <h2 className="text-sm font-black uppercase tracking-wider text-slate-900 dark:text-white">Biểu đồ Hoạt Động Hằng Ngày</h2>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-450 font-semibold">Tần suất và phân bố video kết xuất lồng tiếng.</p>
            </div>
            <TrendingUp className="h-5 w-5 text-blue-600" />
          </div>
          
          <div className="space-y-4">
            {(stats.activity.length ? stats.activity : fallback.activity).map((day) => {
              const countVal = day.count;
              const percent = Math.max(12, Math.min(100, Math.round((countVal / maxActivity) * 100)));
              return (
                <div key={day.date} className="grid gap-4 md:grid-cols-[110px_1fr_160px] items-center text-xs font-semibold">
                  <span className="font-mono text-slate-500 dark:text-slate-400 text-left font-bold">{day.date}</span>
                  <div className="h-8 rounded-xl bg-slate-50 dark:bg-zinc-950 border border-slate-200 dark:border-zinc-800 overflow-hidden relative flex items-center">
                    <div 
                      className="h-full bg-gradient-to-r from-blue-600 via-violet-650 to-cyan-500 rounded-xl flex items-center px-4.5 text-[10px] font-black text-white transition-all duration-500" 
                      style={{ width: `${percent}%` }}
                    >
                      {countVal} video
                    </div>
                  </div>
                  <span className="text-slate-650 dark:text-slate-400 text-left font-bold">
                    <span className="text-emerald-600">{day.done} done</span>
                    {" · "}
                    <span className="text-rose-500">{day.error} error</span>
                  </span>
                </div>
              );
            })}
          </div>
        </div>

        {/* Side Efficiency column */}
        <div className="space-y-6">
          <div className="premium-card p-6 bg-white dark:bg-zinc-900 border border-slate-200 dark:border-zinc-800 shadow-[0_12px_30px_rgba(15,23,42,0.06)]">
            <h2 className="text-sm font-black uppercase tracking-wider text-slate-900 dark:text-white border-b border-slate-100 dark:border-zinc-850 pb-4">
              Pipeline Efficiency
            </h2>
            <div className="mt-5 space-y-5">
              <EfficiencyProgress 
                label="Số bước chạy trung bình" 
                value={stats.pipeline.averageStep} 
                max={7} 
                icon={Gauge} 
              />
              <EfficiencyProgress 
                label="Lồng tiếng thành công" 
                value={stats.jobs.done} 
                max={Math.max(1, stats.jobs.total)} 
                icon={CheckCircle2} 
                colorClass="bg-gradient-to-r from-emerald-500 to-teal-500"
              />
              <EfficiencyProgress 
                label="Lỗi ghi nhận (Fatal)" 
                value={stats.jobs.error} 
                max={Math.max(1, stats.jobs.total)} 
                icon={AlertCircle} 
                colorClass="bg-gradient-to-r from-rose-500 to-orange-500"
              />
            </div>
          </div>
          
          <div className="premium-card p-6 bg-white dark:bg-zinc-900 border border-slate-200 dark:border-zinc-800 shadow-[0_12px_30px_rgba(15,23,42,0.06)]">
            <h2 className="text-sm font-black uppercase tracking-wider text-slate-900 dark:text-white border-b border-slate-100 dark:border-zinc-850 pb-4">
              Tóm Tắt Lưu Trữ (Output Summary)
            </h2>
            <div className="mt-5 grid grid-cols-2 gap-4">
              <MiniStatCard label="Tổng tệp Video" value={stats.output.count} icon={Database} />
              <MiniStatCard label="Tổng dung lượng" value={stats.output.totalSizeLabel} icon={HardDrive} />
            </div>
          </div>
        </div>
      </section>

      {/* Recent Jobs in Queue list */}
      <section className="premium-card overflow-hidden border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 shadow-[0_12px_30px_rgba(15,23,42,0.06)]">
        <div className="border-b border-slate-100 dark:border-zinc-850 p-6 bg-slate-50/50 dark:bg-zinc-950/20 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <div className="text-left">
            <h2 className="text-base font-black text-slate-900 dark:text-white uppercase tracking-wide">Jobs Queue History</h2>
            <p className="text-xs text-slate-500 dark:text-slate-450 font-semibold mt-1">Lịch sử biên dịch và lồng tiếng gần nhất trong hệ thống.</p>
          </div>
          <Link 
            href="/"
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-250 dark:border-zinc-800 bg-white dark:bg-zinc-900 px-4 py-2 text-xs font-bold text-slate-700 dark:text-slate-300 hover:bg-slate-50 transition cursor-pointer shadow-sm"
          >
            Quản lý Queue
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
        
        <div className="divide-y divide-slate-100 dark:divide-zinc-850">
          {(stats.recent.length ? stats.recent : fallback.recent).map((job) => (
            <div key={job.id} className="flex flex-col gap-4 p-5 md:flex-row md:items-center text-left hover:bg-slate-50/50 dark:hover:bg-zinc-800/40 transition">
              <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-50 dark:bg-blue-950/30 border border-blue-100 dark:border-blue-900/50 text-blue-600 flex-shrink-0 shadow-sm">
                <Zap className="h-4.5 w-4.5" />
              </div>
              <div className="min-w-0 flex-1 space-y-1.5">
                <p className="truncate text-sm font-black text-slate-900 dark:text-white" title={job.url || `Job #${job.id}`}>
                  {job.url || `Video Upload / Thiết bị cục bộ`}
                </p>
                <div className="flex flex-wrap items-center gap-2.5 text-[10px] text-slate-500 dark:text-slate-400 font-bold">
                  <span className="font-mono">ID: {job.id.slice(0, 12)}</span>
                  <span>•</span>
                  <span>Bước {job.step || 1}/7 ({job.stepName || "Queued"})</span>
                  <span>•</span>
                  <span className="px-2 py-0.5 rounded bg-slate-100 dark:bg-zinc-800 text-slate-700 dark:text-slate-350">{job.voice || "auto"}</span>
                </div>
              </div>
              <div className="flex items-center gap-4.5 justify-between md:justify-end flex-shrink-0">
                <StatusBadge status={job.status || "unknown"} />
                <span className="text-xs text-slate-500 dark:text-slate-400 font-mono font-bold">
                  {job.startedAt ? new Date(job.startedAt).toLocaleString("vi-VN") : "demo"}
                </span>
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}

function MetricCard({ 
  icon: Icon, 
  label, 
  value, 
  subText, 
  bgClass, 
  iconColor 
}: { 
  icon: any; 
  label: string; 
  value: string | number; 
  subText: string; 
  bgClass: string; 
  iconColor: string 
}) {
  return (
    <div className="premium-card p-6 flex flex-col justify-between text-left bg-white dark:bg-zinc-900 border border-slate-200 dark:border-zinc-800 shadow-[0_12px_30px_rgba(15,23,42,0.06)]">
      <div className="flex items-start justify-between">
        <div className="space-y-2">
          <p className="text-[10px] font-black uppercase tracking-widest text-slate-500 dark:text-slate-450">{label}</p>
          <p className="text-3xl font-black text-slate-900 dark:text-white font-sans tracking-tight">{value}</p>
          <p className="text-[10px] text-slate-500 dark:text-slate-400 font-bold">{subText}</p>
        </div>
        <div className={`w-12 h-12 rounded-2xl flex items-center justify-center border bg-slate-50 dark:bg-zinc-950 ${bgClass} shadow-inner`}>
          <Icon className={`h-5.5 w-5.5 ${iconColor}`} />
        </div>
      </div>
    </div>
  );
}

function EfficiencyProgress({ 
  label, 
  value, 
  max, 
  icon: Icon,
  colorClass = "bg-gradient-to-r from-blue-600 to-purple-650"
}: { 
  label: string; 
  value: number; 
  max: number; 
  icon: any;
  colorClass?: string;
}) {
  const width = Math.min(100, Math.round((value / max) * 100));
  return (
    <div className="text-left font-semibold text-xs space-y-2.5">
      <div className="flex items-center justify-between">
        <span className="flex items-center gap-2 text-slate-700 dark:text-slate-300 font-bold">
          <Icon className="h-4.5 w-4.5 text-blue-600 dark:text-blue-450" />
          {label}
        </span>
        <span className="text-slate-900 dark:text-white font-black">{value}/{max}</span>
      </div>
      <div className="h-2.5 rounded-full bg-slate-100 dark:bg-zinc-950 border border-slate-250 dark:border-zinc-800 overflow-hidden">
        <div className={`h-full rounded-full ${colorClass}`} style={{ width: `${width}%` }} />
      </div>
    </div>
  );
}

function MiniStatCard({ label, value, icon: Icon }: { label: string; value: string | number; icon: any }) {
  return (
    <div className="rounded-2xl bg-slate-50/70 dark:bg-zinc-950/30 border border-slate-200 dark:border-zinc-850 p-4 text-left shadow-sm">
      <Icon className="mb-3 h-5 w-5 text-blue-600" />
      <p className="text-[9px] font-black uppercase tracking-widest text-slate-500 dark:text-slate-450">{label}</p>
      <p className="mt-1 text-lg font-black text-slate-900 dark:text-white font-sans">{value}</p>
    </div>
  );
}

function StatusBadge({ status }: { status: string }) {
  let cls = "bg-slate-100 text-slate-700 border-slate-200 dark:bg-zinc-800 dark:text-slate-300 dark:border-zinc-700";
  let VietnameseText = status;
  if (status === "done") {
    cls = "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/10 dark:text-emerald-400 dark:border-emerald-500/20";
    VietnameseText = "Hoàn thành";
  } else if (status === "error") {
    cls = "bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-500/10 dark:text-rose-450 dark:border-rose-500/20";
    VietnameseText = "Lỗi";
  } else if (status === "running") {
    cls = "bg-blue-50 text-blue-700 border-blue-200 dark:bg-blue-500/10 dark:text-blue-400 dark:border-blue-500/20 animate-pulse";
    VietnameseText = "Đang chạy";
  } else if (status === "queued" || status === "pending") {
    cls = "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-500/10 dark:text-amber-400 dark:border-amber-500/20";
    VietnameseText = "Hàng chờ";
  }

  return (
    <span className={`rounded-full px-2.5 py-1 text-[9px] font-black uppercase tracking-wider border ${cls}`}>
      {VietnameseText}
    </span>
  );
}

const fallback: StatsData = {
  jobs: { total: 0, done: 0, running: 0, error: 0, successRate: 0 },
  output: { count: 0, totalBytes: 0, totalSizeLabel: "0 B" },
  activity: [
    { date: "Thứ 2", count: 5, done: 4, error: 1 },
    { date: "Thứ 3", count: 3, done: 3, error: 0 },
  ],
  recent: [],
  pipeline: { averageStep: 0, queuePressure: "idle" },
};
