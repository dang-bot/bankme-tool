"use client";

import { Check } from "lucide-react";

interface StepperProps {
  steps: string[];
  currentStep: number;
  onChangeStep?: (stepIndex: number) => void;
  className?: string;
}

export function Stepper({ steps, currentStep, onChangeStep, className = "" }: StepperProps) {
  return (
    <div className={`relative flex items-center justify-between w-full max-w-3xl mx-auto py-6 px-8 ${className}`}>
      {/* Background connector line */}
      <div className="absolute left-[10%] right-[10%] top-[42px] h-[2px] bg-slate-200 dark:bg-zinc-800 z-0" />
      
      {/* Foreground active connector line */}
      <div 
        className="absolute left-[10%] top-[42px] h-[2px] bg-gradient-to-r from-blue-600 to-purple-600 z-0 transition-all duration-300" 
        style={{ 
          width: `${currentStep === 0 ? "0%" : currentStep === 1 ? "40%" : "80%"}` 
        }}
      />

      {steps.map((label, index) => {
        const isActive = currentStep === index;
        const isPast = currentStep > index;

        return (
          <button
            key={label}
            onClick={() => onChangeStep?.(index)}
            className="relative z-10 flex flex-col items-center gap-3.5 focus:outline-none group cursor-pointer"
          >
            {/* Connected Step Circle */}
            <span
              className={`flex h-10 w-10 items-center justify-center rounded-full font-extrabold text-sm transition-all duration-200 ${
                isPast
                  ? "bg-emerald-500 text-white shadow-md shadow-emerald-500/10 border-0"
                  : isActive
                  ? "bg-gradient-to-tr from-blue-600 to-purple-600 text-white ring-4 ring-blue-500/10 shadow-lg scale-105"
                  : "bg-white dark:bg-zinc-800 border-2 border-slate-200 dark:border-zinc-700 text-slate-400 dark:text-zinc-500 group-hover:border-slate-350"
              }`}
            >
              {isPast ? <Check className="h-4.5 w-4.5" strokeWidth={3} /> : index + 1}
            </span>
            
            {/* Label */}
            <span 
              className={`text-xs font-bold tracking-wide uppercase ${
                isActive
                  ? "text-blue-600 dark:text-blue-400"
                  : isPast
                  ? "text-slate-800 dark:text-slate-200"
                  : "text-slate-450 dark:text-slate-500"
              }`}
            >
              {label}
            </span>
          </button>
        );
      })}
    </div>
  );
}
