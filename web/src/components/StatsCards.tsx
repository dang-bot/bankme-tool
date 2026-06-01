"use client";

import { Film, CheckCircle2, Loader2, HardDrive, ArrowUpRight, TrendingUp } from "lucide-react";

interface StatsCardsProps {
  total?: number;
  done?: number;
  running?: number;
}

export function StatsCards({ total = 0, done = 0, running = 0 }: StatsCardsProps) {
  const stats = [
    {
      label: "Tổng Video",
      value: String(total),
      icon: Film,
      bgClass: "bg-gradient-to-tr from-blue-500/10 to-indigo-500/5 border-blue-500/20 dark:from-blue-500/15 dark:to-indigo-500/5 dark:border-blue-500/10",
      iconColor: "text-blue-600 dark:text-blue-400",
      trend: "+12.4% tháng này",
      trendColor: "text-emerald-600 dark:text-emerald-400",
    },
    {
      label: "Hoàn Thành",
      value: String(done),
      icon: CheckCircle2,
      bgClass: "bg-gradient-to-tr from-emerald-500/10 to-teal-500/5 border-emerald-500/20 dark:from-emerald-500/15 dark:to-teal-500/5 dark:border-emerald-500/10",
      iconColor: "text-emerald-600 dark:text-emerald-400",
      trend: "Tỷ lệ 98.6%",
      trendColor: "text-emerald-600 dark:text-emerald-400",
    },
    {
      label: "Đang Xử Lý",
      value: String(running),
      icon: Loader2,
      bgClass: "bg-gradient-to-tr from-purple-500/10 to-indigo-500/5 border-purple-500/20 dark:from-purple-500/15 dark:to-indigo-500/5 dark:border-purple-500/10",
      iconColor: "text-purple-600 dark:text-purple-400",
      trend: running > 0 ? "Đang xử lý..." : "Hàng chờ trống",
      trendColor: running > 0 ? "text-blue-600 dark:text-blue-400 animate-pulse" : "text-slate-400 dark:text-slate-500",
      spinning: running > 0,
    },
    {
      label: "Bộ Nhớ Hệ Thống",
      value: "92.4%",
      icon: HardDrive,
      bgClass: "bg-gradient-to-tr from-amber-500/10 to-orange-500/5 border-amber-500/20 dark:from-amber-500/15 dark:to-orange-500/5 dark:border-amber-500/10",
      iconColor: "text-amber-600 dark:text-amber-400",
      trend: "Ổn định (SSD NVMe)",
      trendColor: "text-slate-500 dark:text-slate-400",
    },
  ];

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
      {stats.map((stat) => {
        const Icon = stat.icon;
        return (
          <div
            key={stat.label}
            className="premium-card group p-6 flex flex-col justify-between text-left"
          >
            <div className="flex items-start justify-between">
              <div className="space-y-2">
                <p className="text-[11px] font-extrabold text-slate-400 dark:text-slate-500 uppercase tracking-widest">
                  {stat.label}
                </p>
                <h3 className="text-3xl font-extrabold tracking-tight text-slate-900 dark:text-white font-sans">
                  {stat.value}
                </h3>
              </div>
              <div className={`w-11 h-11 rounded-2xl flex items-center justify-center border transition-all duration-300 group-hover:scale-110 ${stat.bgClass}`}>
                <Icon className={`w-5 h-5 ${stat.iconColor} ${stat.spinning ? "animate-spin" : ""}`} />
              </div>
            </div>
            
            <div className="mt-5 pt-4 border-t border-slate-100 dark:border-zinc-800/60 flex items-center justify-between">
              <span className={`text-xs font-bold tracking-wide flex items-center gap-1.5 ${stat.trendColor}`}>
                <TrendingUp className="w-4 h-4" />
                {stat.trend}
              </span>
              <ArrowUpRight className="w-4 h-4 text-slate-350 dark:text-slate-650 opacity-0 group-hover:opacity-100 transition-opacity duration-300" />
            </div>
          </div>
        );
      })}
    </div>
  );
}
