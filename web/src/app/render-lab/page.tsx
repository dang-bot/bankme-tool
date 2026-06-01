"use client";

import { useMemo, useState } from "react";
import { BadgeCheck, Captions, Clapperboard, Code2, Film, MonitorPlay, Smartphone, ToggleLeft, ToggleRight, Wand2, Check } from "lucide-react";

const presets = [
  { id: "tiktok", title: "TikTok / Reels", ratio: "9:16", size: "1080x1920", icon: Smartphone, desc: "Tối ưu khung hình dọc, chữ phụ đề nổi bật cho short-form." },
  { id: "shorts", title: "YouTube Shorts", ratio: "9:16", size: "1080x1920", icon: Smartphone, desc: "Giới hạn biên an toàn Shorts và tối ưu loudness mục tiêu." },
  { id: "youtube", title: "YouTube Landscape", ratio: "16:9", size: "1920x1080", icon: MonitorPlay, desc: "Khung hình ngang chuẩn điện ảnh với thanh phụ đề rõ ràng." },
  { id: "original", title: "Original Ratio", ratio: "source", size: "auto", icon: Film, desc: "Giữ nguyên tỷ lệ khung hình và tốc độ khung hình gốc." },
];

export default function RenderLabPage() {
  const [preset, setPreset] = useState("tiktok");
  const [subtitle, setSubtitle] = useState("kinetic");
  const [watermark, setWatermark] = useState(true);
  const [intro, setIntro] = useState(false);
  const [outro, setOutro] = useState(true);
  
  const current = presets.find((item) => item.id === preset) || presets[0];
  const command = useMemo(() => `ffmpeg -i input.mp4 -vf "scale=${current.size},subtitles=final.srt:style=${subtitle}" ${watermark ? "-i watermark.png" : ""} output_${preset}.mp4`, [current.size, preset, subtitle, watermark]);

  return (
    <div className="space-y-8 pb-16 font-sans text-slate-800 dark:text-slate-100 bg-transparent text-left">
      {/* Header Section */}
      <section className="premium-card p-8 bg-white dark:bg-zinc-900 border border-slate-200 dark:border-zinc-800 shadow-sm relative overflow-hidden">
        <div className="absolute right-12 top-6 h-40 w-40 rounded-full bg-blue-500/5 dark:bg-blue-600/10 blur-3xl" />
        <div className="flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between relative">
          <div className="text-left space-y-3">
            <div className="inline-flex items-center gap-2 rounded-full border border-blue-200 dark:border-blue-500/20 bg-blue-50 dark:bg-blue-500/5 px-3.5 py-1.5 text-xs font-bold text-blue-750 dark:text-blue-400 uppercase tracking-widest">
              <Clapperboard className="h-4 w-4 text-blue-600" />
              Render Lab
            </div>
            <h1 className="text-3xl font-extrabold tracking-tight text-slate-900 dark:text-white font-sans">
              Design Final Video Output
            </h1>
            <p className="max-w-2xl text-xs text-slate-500 dark:text-slate-400 leading-normal font-semibold">
              Thiết kế preset render, subtitle style, watermark và đóng gói package output cho từng nền tảng.
            </p>
          </div>
        </div>
      </section>

      {/* 2-Column Main Workbench */}
      <div className="grid gap-6 xl:grid-cols-[1fr_390px]">
        
        {/* Left Column Controls */}
        <main className="space-y-6">
          
          {/* Presets Grid */}
          <section className="grid gap-4 md:grid-cols-2">
            {presets.map((item) => {
              const isSelected = preset === item.id;
              return (
                <button 
                  key={item.id} 
                  onClick={() => setPreset(item.id)} 
                  className={`premium-card p-5 text-left transition relative flex flex-col justify-between h-52 bg-white dark:bg-zinc-900 border ${
                    isSelected 
                      ? "border-blue-600 dark:border-blue-500 shadow-sm ring-1 ring-blue-500/25" 
                      : "border-slate-200 dark:border-zinc-800 hover:border-slate-300"
                  }`}
                >
                  <div>
                    <div className="flex items-center justify-between mb-4">
                      <item.icon className={`h-6.5 w-6.5 ${isSelected ? "text-blue-600" : "text-slate-400"}`} />
                      {isSelected && (
                        <span className="h-5 w-5 rounded-full bg-blue-600 flex items-center justify-center text-white">
                          <Check className="h-3 w-3" />
                        </span>
                      )}
                    </div>
                    <h2 className="text-sm font-extrabold text-slate-900 dark:text-white">{item.title}</h2>
                    <p className="mt-1.5 text-xs text-slate-500 dark:text-slate-400 leading-relaxed font-semibold">{item.desc}</p>
                  </div>
                  <div className="flex gap-2 mt-4.5">
                    <span className="rounded-full bg-slate-100 dark:bg-zinc-800 border border-slate-200 dark:border-zinc-700 px-2.5 py-0.5 text-[10px] font-extrabold text-slate-550 dark:text-slate-400 uppercase">{item.ratio}</span>
                    <span className="rounded-full bg-slate-100 dark:bg-zinc-800 border border-slate-200 dark:border-zinc-700 px-2.5 py-0.5 text-[10px] font-extrabold text-slate-550 dark:text-slate-400 uppercase">{item.size}</span>
                  </div>
                </button>
              );
            })}
          </section>

          {/* Subtitle Style Segmented control */}
          <section className="premium-card p-6.5 bg-white dark:bg-zinc-900 border border-slate-200 dark:border-zinc-800 shadow-sm">
            <h2 className="flex items-center gap-2 text-sm font-bold text-slate-800 dark:text-slate-350 uppercase tracking-wider border-b border-slate-100 dark:border-zinc-800/60 pb-3">
              <Captions className="h-4.5 w-4.5 text-blue-600" />
              Subtitle Font Style
            </h2>
            <div className="mt-5 grid gap-3.5 md:grid-cols-4">
              {["kinetic", "bold", "cinematic", "minimal"].map((item) => {
                const isSelected = subtitle === item;
                return (
                  <button 
                    key={item} 
                    onClick={() => setSubtitle(item)} 
                    className={`rounded-xl border p-3.5 text-xs font-bold capitalize transition ${
                      isSelected 
                        ? "border-blue-600 bg-blue-500/[0.02] text-blue-650 shadow-sm" 
                        : "border-slate-250 bg-white hover:bg-slate-50 text-slate-500 dark:border-zinc-800 dark:bg-zinc-950/20 dark:text-slate-400"
                    }`}
                  >
                    {item}
                  </button>
                );
              })}
            </div>
          </section>

          {/* Packaging Toggles */}
          <section className="premium-card p-6.5 bg-white dark:bg-zinc-900 border border-slate-200 dark:border-zinc-800 shadow-sm">
            <h2 className="flex items-center gap-2 text-sm font-bold text-slate-800 dark:text-slate-350 uppercase tracking-wider border-b border-slate-100 dark:border-zinc-800/60 pb-3">
              <Wand2 className="h-4.5 w-4.5 text-blue-600" />
              Video Packaging Controls
            </h2>
            <div className="mt-5 grid gap-3.5 md:grid-cols-3">
              <Toggle label="Watermark" value={watermark} onChange={setWatermark} />
              <Toggle label="Intro Clip" value={intro} onChange={setIntro} />
              <Toggle label="Outro Credit" value={outro} onChange={setOutro} />
            </div>
          </section>
        </main>

        {/* Right Column Preview */}
        <aside className="space-y-6">
          
          {/* Live Phone Mock Preview */}
          <div className="premium-card p-5.5 bg-white dark:bg-zinc-900 border border-slate-200 dark:border-zinc-800 shadow-sm">
            <h2 className="flex items-center gap-2 text-xs font-bold text-slate-700 dark:text-slate-350 uppercase tracking-wider border-b border-slate-100 dark:border-zinc-800/60 pb-3">
              <BadgeCheck className="h-4.5 w-4.5 text-emerald-500" />
              Live Output Preview
            </h2>
            <div className="mt-5 aspect-[9/16] max-h-[460px] rounded-[32px] border border-slate-300 dark:border-zinc-800 bg-[#020617] p-4 mx-auto relative overflow-hidden">
              <div className="absolute right-0 top-0 h-full w-full bg-[radial-gradient(circle_at_30%_20%,rgba(34,211,238,.12),transparent_40%),radial-gradient(circle_at_80%_70%,rgba(168,85,247,.15),transparent_40%)] pointer-events-none" />
              <div className="flex h-full flex-col justify-end rounded-[22px] border border-white/5 bg-black/10 p-4 relative z-10">
                <div className="rounded-2xl bg-black/80 px-4 py-3 text-center text-sm font-bold text-white shadow-2xl tracking-wide uppercase">
                  Subtitle style: <span className="text-yellow-450">{subtitle}</span>
                </div>
              </div>
            </div>
          </div>

          {/* Command Code Preview */}
          <div className="premium-card p-5.5 bg-white dark:bg-zinc-900 border border-slate-200 dark:border-zinc-800 shadow-sm">
            <h2 className="flex items-center gap-2 text-xs font-bold text-slate-700 dark:text-slate-350 uppercase tracking-wider border-b border-slate-100 dark:border-zinc-800/60 pb-3">
              <Code2 className="h-4.5 w-4.5 text-blue-600" />
              Composite FFmpeg Command
            </h2>
            <pre className="mt-4 overflow-auto rounded-xl bg-slate-900 p-4 text-[10px] leading-5 text-emerald-450 font-mono text-left select-all border border-slate-950">
              {command}
            </pre>
          </div>
        </aside>
      </div>
    </div>
  );
}

function Toggle({ label, value, onChange }: { label: string; value: boolean; onChange: (value: boolean) => void }) {
  return (
    <button 
      onClick={() => onChange(!value)} 
      className={`flex items-center justify-between rounded-xl border p-3.5 text-xs font-bold transition duration-150 ${
        value 
          ? "border-emerald-600 bg-emerald-500/[0.02] text-emerald-700 dark:border-emerald-500/20 dark:text-emerald-400" 
          : "border-slate-250 bg-white hover:bg-slate-50 text-slate-500 dark:border-zinc-800 dark:bg-zinc-950/20 dark:text-slate-400"
      }`}
    >
      <span>{label}</span>
      {value ? <ToggleRight className="h-5 w-5 text-emerald-600" /> : <ToggleLeft className="h-5 w-5 text-slate-400" />}
    </button>
  );
}
