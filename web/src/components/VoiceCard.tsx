"use client";

import { Play, Pause, Star, Check } from "lucide-react";
import React from "react";

export interface VoicePreset {
  id: string;
  name: string;
  gender: string;
  style: string;
  useCase: string;
  quality: number;
}

interface VoiceCardProps {
  voice: VoicePreset;
  isSelected: boolean;
  isFavorite: boolean;
  isPlaying: boolean;
  onSelect: () => void;
  onPlayToggle: (e: React.MouseEvent) => void;
  onFavoriteToggle: (e: React.MouseEvent) => void;
  getEngineBadge: (id: string) => { label: string; class: string };
}

export function VoiceCard({
  voice,
  isSelected,
  isFavorite,
  isPlaying,
  onSelect,
  onPlayToggle,
  onFavoriteToggle,
  getEngineBadge,
}: VoiceCardProps) {
  const engine = getEngineBadge(voice.id);

  return (
    <div
      onClick={onSelect}
      className={`premium-card p-5 space-y-4 cursor-pointer transition-all duration-200 relative group text-left ${
        isSelected
          ? "border-blue-600 dark:border-blue-500 bg-blue-500/[0.01] dark:bg-blue-500/[0.02] ring-2 ring-blue-500/20 shadow-md"
          : "border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900"
      }`}
    >
      {/* Top Header Actions */}
      <div className="flex items-center justify-between">
        <button
          onClick={(e) => {
            e.stopPropagation();
            onPlayToggle(e);
          }}
          className={`h-9 w-9 rounded-xl flex items-center justify-center border transition-all duration-150 ${
            isPlaying
              ? "bg-blue-600 border-blue-500 text-white shadow-md animate-pulse"
              : "bg-slate-50 dark:bg-zinc-800 border-slate-200 dark:border-zinc-700 text-slate-500 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-zinc-700"
          }`}
          title={isPlaying ? "Dừng nghe thử" : "Nghe thử giọng này"}
        >
          {isPlaying ? <Pause className="h-4.5 w-4.5" fill="currentColor" /> : <Play className="h-4.5 w-4.5 ml-0.5" fill="currentColor" />}
        </button>
        
        <button
          onClick={(e) => {
            e.stopPropagation();
            onFavoriteToggle(e);
          }}
          className={`p-2 rounded-xl transition-all duration-150 ${
            isFavorite ? "text-amber-500" : "text-slate-300 dark:text-zinc-650 hover:text-amber-500"
          }`}
          title={isFavorite ? "Bỏ yêu thích" : "Yêu thích"}
        >
          <Star className="h-4.5 w-4.5" fill={isFavorite ? "currentColor" : "none"} />
        </button>
      </div>

      {/* Voice Name, Gender & Engine Category Badges */}
      <div className="space-y-2">
        <div className="flex items-center gap-2 flex-wrap">
          <h3 className="text-sm font-bold text-slate-800 dark:text-white uppercase tracking-wide">
            {voice.name}
          </h3>
          <span className="text-[10px] font-extrabold text-slate-500 dark:text-slate-400 bg-slate-100 dark:bg-zinc-800 px-2 py-0.5 rounded border border-slate-200 dark:border-zinc-700 uppercase tracking-wide">
            {voice.gender === "female" ? "Nữ" : "Nam"}
          </span>
        </div>
        <span className={`inline-block rounded px-2 py-0.5 text-[9px] font-extrabold uppercase border tracking-wider ${engine.class}`}>
          {engine.label}
        </span>
      </div>

      {/* Description & lip-sync matching score */}
      <div className="space-y-3 pt-3.5 border-t border-slate-100 dark:border-zinc-800/60 text-xs text-slate-500 dark:text-slate-400 leading-relaxed font-medium">
        <p className="line-clamp-2">
          {voice.style} · {voice.useCase}
        </p>

        {/* Matching score progress bar */}
        <div className="space-y-1.5 pt-0.5">
          <div className="flex items-center justify-between text-[10px] font-extrabold uppercase tracking-wider text-slate-450 dark:text-slate-500">
            <span>Độ khớp môi</span>
            <span className="text-blue-600 dark:text-blue-400 font-extrabold">{voice.quality}%</span>
          </div>
          <div className="h-1.5 w-full bg-slate-100 dark:bg-zinc-800 rounded-full overflow-hidden">
            <div
              className="h-full bg-gradient-to-r from-blue-600 to-purple-600 rounded-full transition-all duration-300"
              style={{ width: `${voice.quality}%` }}
            />
          </div>
        </div>
      </div>

      {/* Selected check mark badge top right */}
      {isSelected && (
        <span className="absolute -right-1 -top-1 h-5 w-5 rounded-full bg-blue-600 text-white flex items-center justify-center shadow-md">
          <Check className="w-3.5 h-3.5" strokeWidth={3} />
        </span>
      )}
    </div>
  );
}
