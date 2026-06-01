"use client";

import { CheckCircle2, Loader2, Circle, AlertCircle } from "lucide-react";

export type StepStatus = "completed" | "running" | "pending" | "failed";

export interface PipelineStep {
  name: string;
  status: StepStatus;
  description?: string;
}

interface PipelineStatusProps {
  steps: PipelineStep[];
  className?: string;
}

export function PipelineStatus({ steps, className = "" }: PipelineStatusProps) {
  const getStatusConfig = (status: StepStatus) => {
    switch (status) {
      case "completed":
        return {
          icon: CheckCircle2,
          iconClass: "text-emerald-600 dark:text-emerald-400 bg-emerald-500/10 border-emerald-500/20 shadow-sm",
          cardClass: "border-slate-100 dark:border-zinc-800 bg-emerald-500/[0.01]",
          lineClass: "bg-emerald-500",
        };
      case "running":
        return {
          icon: Loader2,
          iconClass: "text-blue-600 dark:text-blue-400 bg-blue-500/10 border-blue-500/30 animate-spin shadow-md shadow-blue-500/10",
          cardClass: "border-blue-500/20 dark:border-blue-500/30 bg-blue-500/[0.02] shadow-sm",
          lineClass: "bg-gradient-to-b from-blue-500 to-slate-200 dark:to-zinc-800 animate-pulse",
        };
      case "failed":
        return {
          icon: AlertCircle,
          iconClass: "text-rose-600 dark:text-rose-400 bg-rose-500/10 border-rose-500/20 shadow-sm",
          cardClass: "border-rose-500/20 bg-rose-500/[0.01]",
          lineClass: "bg-rose-500/30",
        };
      default:
        return {
          icon: Circle,
          iconClass: "text-slate-350 dark:text-zinc-650 bg-slate-50 dark:bg-white/[0.02] border-slate-200 dark:border-white/[0.06]",
          cardClass: "border-slate-100 dark:border-zinc-800 bg-slate-50/20 dark:bg-white/[0.005] opacity-60",
          lineClass: "bg-slate-200 dark:bg-zinc-800",
        };
    }
  };

  return (
    <div className={`space-y-4 ${className}`}>
      <div className="flex flex-col gap-4">
        {steps.map((step, idx) => {
          const config = getStatusConfig(step.status);
          const Icon = config.icon;
          const isLast = idx === steps.length - 1;

          return (
            <div key={step.name} className="flex gap-4 relative group min-h-[48px]">
              {/* Connecting line */}
              {!isLast && (
                <div 
                  className={`absolute left-[18px] top-10 w-0.5 bottom-[-20px] z-0 rounded-full transition-all duration-500 ${config.lineClass}`} 
                />
              )}

              {/* Step marker */}
              <div className={`z-10 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border text-sm font-extrabold transition duration-300 ${config.iconClass}`}>
                <Icon className={`h-4.5 w-4.5 ${step.status === "running" ? "animate-spin" : ""}`} />
              </div>

              {/* Step info card */}
              <div 
                className={`flex-1 rounded-2xl border p-3.5 px-4 text-left transition duration-300 ${config.cardClass} group-hover:scale-[1.005]`}
              >
                <div className="flex items-center justify-between gap-3">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-800 dark:text-slate-200">
                    {step.name}
                  </h4>
                  {step.status === "running" && (
                    <span className="inline-flex h-2.5 w-2.5 rounded-full bg-blue-500 shadow-md animate-ping" />
                  )}
                  {step.status === "completed" && (
                    <span className="text-[10px] font-extrabold uppercase text-emerald-600 dark:text-emerald-400 tracking-wide">Done</span>
                  )}
                  {step.status === "failed" && (
                    <span className="text-[10px] font-extrabold uppercase text-rose-600 dark:text-rose-400 tracking-wide">Lỗi</span>
                  )}
                </div>
                {step.description && (
                  <p className="mt-1 text-[11px] text-slate-500 dark:text-slate-400 leading-relaxed font-semibold">
                    {step.status === "running" && step.name.toLowerCase().includes("publish") 
                      ? "Đang xuất bản video..." 
                      : step.description}
                  </p>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
