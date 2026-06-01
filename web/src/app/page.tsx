"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  CheckCircle2,
  Download,
  Loader2,
  Mic2,
  Play,
  Rocket,
  Sparkles,
  Wand2,
  X,
  Plus,
  Settings,
  HelpCircle,
} from "lucide-react";

import { StatsCards } from "@/components/StatsCards";
import { JobRow, Job } from "@/components/JobRow";
import { VideoCard, Video } from "@/components/VideoCard";

interface Preset {
  label: string;
  voice: string;
  bgm: string;
  voiceVolume: string;
}

const pipeline = [
  { label: "Download", desc: "Tải video gốc với Proxy rotation" },
  { label: "Extract", desc: "Tách giọng nói & nhạc nền (Demucs)" },
  { label: "Transcribe", desc: "Chuyển giọng nói -> text (Whisper)" },
  { label: "Translate", desc: "Dịch AI ngữ cảnh cao" },
  { label: "Voice", desc: "Tổng hợp giọng nói (Edge/Piper/XTTS)" },
  { label: "Render", desc: "Đóng gói video hoàn thiện (FFmpeg)" },
  { label: "Publish", desc: "Xuất bản đa kênh tự động" },
];

export default function DashboardPage() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [videoCount, setVideoCount] = useState(0);
  const [quickUrl, setQuickUrl] = useState("");
  
  // Completed Video Assets Preview state
  const [recentVideos, setRecentVideos] = useState<Video[]>([]);
  const [previewVideoUrl, setPreviewVideoUrl] = useState<string | null>(null);
  const [previewVideoTitle, setPreviewVideoTitle] = useState<string | null>(null);
  
  // Custom Preset Management
  const [presets, setPresets] = useState<Preset[]>([]);
  const [selectedPresetLabel, setSelectedPresetLabel] = useState("");
  const [isEditingPresets, setIsEditingPresets] = useState(false);
  const [presetEditorLabel, setPresetEditorLabel] = useState("");
  const [presetEditorVoice, setPresetEditorVoice] = useState("auto");
  const [presetEditorBgm, setPresetEditorBgm] = useState("0.15");
  const [presetEditorVoiceVolume, setPresetEditorVoiceVolume] = useState("1.6");

  const [isStarting, setIsStarting] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const [jobFilter, setJobFilter] = useState<"all" | "running" | "done" | "error">("all");

  const fetchData = () => {
    fetch("/api/jobs")
      .then((r) => r.json())
      .then((data) => setJobs(data.jobs || []))
      .catch(() => {});

    fetch("/api/videos")
      .then((r) => r.json())
      .then((data) => {
        setVideoCount(data.videos?.length || 0);
        setRecentVideos(data.videos?.slice(0, 3) || []);
      })
      .catch(() => {});
  };

  const fetchPresets = () => {
    fetch("/api/presets")
      .then((r) => r.json())
      .then((data) => {
        const loadedPresets = data.presets || [];
        setPresets(loadedPresets);
        if (loadedPresets.length > 0 && !selectedPresetLabel) {
          setSelectedPresetLabel(loadedPresets[0].label);
        }
      })
      .catch(() => {});
  };

  useEffect(() => {
    fetchData();
    fetchPresets();
    const interval = setInterval(fetchData, 3000);
    return () => clearInterval(interval);
  }, []);

  const saveCustomPresets = async (newPresets: Preset[]) => {
    try {
      const res = await fetch("/api/presets", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ presets: newPresets }),
      });
      if (res.ok) {
        setPresets(newPresets);
        setToast("Cập nhật preset thành công!");
      }
    } catch {
      setToast("Lỗi khi lưu preset.");
    }
  };

  const addPreset = () => {
    if (!presetEditorLabel.trim()) return;
    const newPreset: Preset = {
      label: presetEditorLabel.trim(),
      voice: presetEditorVoice,
      bgm: presetEditorBgm,
      voiceVolume: presetEditorVoiceVolume,
    };
    const updated = [...presets.filter((p) => p.label !== newPreset.label), newPreset];
    saveCustomPresets(updated);
    setSelectedPresetLabel(newPreset.label);
    setPresetEditorLabel("");
    setIsEditingPresets(false);
  };

  const deletePreset = (label: string) => {
    const updated = presets.filter((p) => p.label !== label);
    saveCustomPresets(updated);
    if (selectedPresetLabel === label && updated.length > 0) {
      setSelectedPresetLabel(updated[0].label);
    }
  };

  const startQuickJob = async () => {
    if (!quickUrl.trim()) {
      setToast("Bạn cần dán URL video trước.");
      return;
    }

    const selectedPreset = presets.find((item) => item.label === selectedPresetLabel) || presets[0];
    const formData = new FormData();
    formData.append("url", quickUrl.trim());
    formData.append("voice", selectedPreset?.voice || "auto");
    formData.append("bgm_volume", selectedPreset?.bgm || "0.15");
    formData.append("voice_volume", selectedPreset?.voiceVolume || "1.6");

    setIsStarting(true);
    setToast("Đang tạo job pipeline...");
    try {
      const res = await fetch("/api/process", { method: "POST", body: formData });
      const data = await res.json();
      if (!res.ok || !data.job_id) throw new Error(data.error || "Không tạo được job");
      setToast("Đã tạo job, đang chuyển sang trang theo dõi...");
      window.location.href = `/job/${data.job_id}`;
    } catch (error) {
      setToast(error instanceof Error ? error.message : "Có lỗi khi tạo job");
      setIsStarting(false);
    }
  };

  const deleteJob = async (jobId: string, event: React.MouseEvent) => {
    event.preventDefault();
    event.stopPropagation();
    if (!confirm("Bạn có chắc chắn muốn xóa job này khỏi hệ thống?")) return;

    try {
      const res = await fetch(`/api/jobs/${jobId}/actions`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "delete" }),
      });
      if (res.ok) {
        setJobs((prev) => prev.filter((j) => j.id !== jobId));
        setToast("Đã xóa job thành công.");
      }
    } catch {
      setToast("Lỗi khi xóa job.");
    }
  };

  const cancelJob = async (jobId: string, event: React.MouseEvent) => {
    event.preventDefault();
    event.stopPropagation();
    if (!confirm("Bạn có chắc muốn hủy quy trình xử lý của job này?")) return;

    try {
      const res = await fetch(`/api/jobs/${jobId}/cancel`, { method: "POST" });
      if (res.ok) {
        setToast("Đang gửi yêu cầu hủy bỏ...");
        fetchData();
      }
    } catch {
      setToast("Lỗi khi hủy job.");
    }
  };

  const retryJob = (job: Job) => {
    if (!job.url) {
      setToast("Job upload chưa hỗ trợ retry nhanh từ dashboard.");
      return;
    }
    setQuickUrl(job.url);
    if (presets.length > 0) {
      setSelectedPresetLabel(presets[0].label);
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
    setToast("Đã đưa URL lên Quick Start. Bấm Start Pipeline để chạy lại.");
  };

  const doneCount = jobs.filter((j) => j.status === "done").length;
  const runningCount = jobs.filter((j) => j.status === "running").length;
  const activeJob = jobs.find((j) => j.status === "running") || jobs[0];
  const activeStep = activeJob?.step ?? 4;
  const filteredJobs = (jobs.length ? jobs : demoJobs).filter((job) => jobFilter === "all" || job.status === jobFilter);
  const completionRate = useMemo(() => {
    if (!jobs.length) return 92;
    return Math.round((doneCount / jobs.length) * 100);
  }, [doneCount, jobs.length]);

  return (
    <div className="space-y-8 pb-16 font-sans text-slate-800 dark:text-slate-100 bg-transparent">
      {toast && (
        <div className="fixed right-6 top-6 z-[80] flex max-w-sm items-center gap-3 rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 px-4.5 py-3 text-sm text-slate-900 dark:text-white shadow-lg backdrop-blur-xl animate-in fade-in slide-in-from-top-4">
          <Sparkles className="h-4.5 w-4.5 text-blue-600 dark:text-blue-400" />
          <span className="flex-1 font-bold">{toast}</span>
          <button id="dismiss-toast" onClick={() => setToast(null)} className="ml-1 text-slate-400 hover:text-slate-800 dark:hover:text-white transition">✕</button>
        </div>
      )}

      {/* Premium Dashboard Hero Section & Pipeline Activities */}
      <div className="grid gap-8 xl:grid-cols-[1.2fr_0.8fr] items-start text-left">
        {/* Left Hero Card */}
        <section className="relative overflow-hidden rounded-[20px] border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-8 md:p-10 shadow-[0_12px_30px_rgba(15,23,42,0.06)]">
          <div className="absolute right-10 top-10 hidden h-44 w-44 rounded-full bg-blue-500/5 dark:bg-blue-500/10 blur-3xl lg:block animate-pulse" />
          <div className="absolute bottom-0 left-10 hidden h-44 w-44 rounded-full bg-purple-500/5 dark:bg-purple-500/10 blur-3xl lg:block" />

          <div className="relative space-y-6">
            <div className="inline-flex items-center gap-2 rounded-full border border-blue-200 dark:border-blue-500/20 bg-blue-50 dark:bg-blue-500/5 px-3.5 py-1.5 text-xs font-bold text-blue-750 dark:text-blue-400 uppercase tracking-widest font-sans">
              <Sparkles className="h-4 w-4 text-blue-600 dark:text-blue-400 animate-pulse" />
              AI Video Dubbing Studio
            </div>

            <div>
              <h1 className="max-w-4xl text-3.5xl font-extrabold tracking-tight text-slate-950 dark:text-white md:text-5xl font-sans leading-[1.05]">
                Lồng tiếng Việt cho video nước ngoài trong vài phút
              </h1>
              <p className="mt-4 max-w-2xl text-xs text-slate-500 dark:text-slate-400 leading-relaxed font-semibold">
                Dán link TikTok, YouTube Shorts hoặc Reels. Bankme Studio tự động tải video, tách tiếng, dịch thoại, tạo giọng Việt và render bản hoàn chỉnh sẵn đăng.
              </p>
            </div>

            {/* Glowing Unified Action Input Bar */}
            <div className="p-2 border border-slate-200 dark:border-zinc-800 rounded-2xl bg-slate-50 dark:bg-zinc-950/60 shadow-sm space-y-3 lg:space-y-0 lg:flex lg:items-center lg:gap-3">
              <input
                id="quick-video-url"
                value={quickUrl}
                onChange={(event) => setQuickUrl(event.target.value)}
                onKeyDown={(event) => event.key === "Enter" && startQuickJob()}
                className="min-h-12 flex-1 rounded-xl border border-slate-250 dark:border-zinc-800 bg-white dark:bg-zinc-900 px-4 text-xs text-slate-800 dark:text-white outline-none focus:border-blue-600 dark:focus:border-blue-500 transition font-semibold w-full shadow-sm"
                placeholder="Dán liên kết TikTok, YouTube Shorts, Reels..."
              />
              
              <div className="flex items-center gap-2 w-full lg:w-auto">
                <select
                  id="quick-workflow-preset"
                  value={selectedPresetLabel}
                  onChange={(event) => setSelectedPresetLabel(event.target.value)}
                  className="min-h-12 flex-1 lg:flex-none rounded-xl border border-slate-250 dark:border-zinc-800 bg-white dark:bg-zinc-900 px-3.5 text-xs font-bold text-slate-700 dark:text-white outline-none focus:border-blue-600 dark:focus:border-blue-500 shadow-sm"
                >
                  {presets.map((item) => (
                    <option key={item.label} value={item.label}>{item.label}</option>
                  ))}
                </select>
                
                <button 
                  onClick={() => setIsEditingPresets(!isEditingPresets)}
                  className="flex min-h-12 w-12 items-center justify-center rounded-xl border border-slate-250 dark:border-zinc-800 bg-white dark:bg-zinc-900 text-slate-500 dark:text-slate-350 hover:bg-slate-100 dark:hover:bg-zinc-800 transition shadow-sm"
                  title="Cấu hình Presets"
                >
                  <Settings className="h-4.5 w-4.5" />
                </button>
              </div>

              <button
                id="start-quick-job-button"
                onClick={startQuickJob}
                disabled={isStarting}
                className="group w-full lg:w-auto inline-flex min-h-12 items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 via-violet-600 to-cyan-500 px-7 text-xs font-extrabold text-white shadow-md hover:brightness-110 hover:-translate-y-[1px] active:scale-[0.98] transition-all duration-150 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {isStarting ? <Loader2 className="h-4 w-4 animate-spin" /> : <ArrowRight className="h-4 w-4 transition group-hover:translate-x-1" />}
                Tạo bản lồng tiếng
              </button>
            </div>

            {/* Quick stats in Hero */}
            <div className="flex gap-4.5 pt-2 text-xs font-bold text-slate-500 dark:text-slate-400">
              <span className="flex items-center gap-1.5"><CheckCircle2 className="w-4 h-4 text-emerald-500" /> Tốc độ xử lý: Fast (~{runningCount > 0 ? 6 : 8} phút)</span>
              <span>•</span>
              <span>Khả dụng: 99.9%</span>
            </div>

            {/* Dynamic Preset Editor Card */}
            {isEditingPresets && (
              <div className="p-5 space-y-4 border border-slate-200 dark:border-zinc-800 bg-slate-50 dark:bg-zinc-950 rounded-2xl animate-in fade-in duration-200">
                <div className="flex items-center justify-between border-b border-slate-200 dark:border-zinc-800 pb-2">
                  <h3 className="text-xs font-extrabold uppercase tracking-wider text-slate-800 dark:text-white">Quản lý Workflow Presets</h3>
                  <button onClick={() => setIsEditingPresets(false)} className="text-slate-400 hover:text-slate-800 dark:hover:text-white transition"><X className="h-4.5 w-4.5" /></button>
                </div>
                <div className="grid gap-4 md:grid-cols-4">
                  <div className="space-y-1">
                    <label className="text-[10px] font-extrabold text-slate-450 dark:text-slate-500 uppercase tracking-widest block">Tên preset</label>
                    <input 
                      placeholder="Ví dụ: TikTok Fast..." 
                      value={presetEditorLabel}
                      onChange={(e) => setPresetEditorLabel(e.target.value)}
                      className="w-full rounded-xl border border-slate-250 dark:border-zinc-800 bg-white dark:bg-zinc-900 px-3.5 py-2.5 text-xs text-slate-800 dark:text-white outline-none focus:border-blue-600 dark:focus:border-blue-500 font-semibold"
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="text-[10px] font-extrabold text-slate-450 dark:text-slate-500 uppercase tracking-widest block">Giọng lồng tiếng</label>
                    <select 
                      value={presetEditorVoice}
                      onChange={(e) => setPresetEditorVoice(e.target.value)}
                      className="w-full rounded-xl border border-slate-250 dark:border-zinc-800 bg-white dark:bg-zinc-900 px-3 py-2.5 text-xs font-bold text-slate-700 dark:text-white outline-none focus:border-blue-600"
                    >
                      <option value="auto">Auto Diarize (Đa giọng)</option>
                      <option value="vi-VN-NamMinhNeural">Nam Minh Neural (Nam)</option>
                      <option value="vi-VN-HoaiMyNeural">Hoài My Neural (Nữ)</option>
                      <option value="piper:my_tam">Piper local: Mỹ Tâm</option>
                      <option value="piper:tran_thanh">Piper local: Trấn Thành</option>
                    </select>
                  </div>
                  <div className="space-y-1">
                    <label className="text-[10px] font-extrabold text-slate-450 dark:text-slate-500 uppercase tracking-widest block">Âm lượng nhạc nền</label>
                    <input 
                      placeholder="Mặc định: 0.15" 
                      value={presetEditorBgm}
                      onChange={(e) => setPresetEditorBgm(e.target.value)}
                      className="w-full rounded-xl border border-slate-250 dark:border-zinc-800 bg-white dark:bg-zinc-900 px-3 py-2.5 text-xs text-slate-800 dark:text-white outline-none focus:border-blue-600 font-semibold"
                    />
                  </div>
                  <div className="flex items-end">
                    <button onClick={addPreset} className="w-full h-11 inline-flex items-center justify-center gap-1.5 rounded-xl bg-blue-600 text-white text-xs font-bold hover:bg-blue-700 transition duration-150 shadow-sm">
                      <Plus className="h-4 w-4" /> Lưu Preset
                    </button>
                  </div>
                </div>
                {presets.length > 0 && (
                  <div className="flex flex-wrap gap-2 pt-3 border-t border-slate-200 dark:border-zinc-800">
                    {presets.map((p) => (
                      <span key={p.label} className="inline-flex items-center gap-2 rounded-full bg-white dark:bg-zinc-800 border border-slate-200 dark:border-zinc-700 pl-3 pr-2 py-1 text-xs text-slate-750 dark:text-slate-300 font-bold shadow-sm">
                        {p.label} ({p.voice.includes(":") ? p.voice.split(":")[1] : p.voice})
                        <button onClick={() => deletePreset(p.label)} className="text-slate-400 hover:text-rose-600 transition"><X className="h-3.5 w-3.5" /></button>
                      </span>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        </section>

        {/* Right Pipeline Step Timeline */}
        <section className="premium-card p-6.5 text-left relative overflow-hidden bg-white dark:bg-zinc-900 flex flex-col justify-between shadow-[0_12px_30px_rgba(15,23,42,0.06)]">
          <div className="flex items-center justify-between border-b border-slate-100 dark:border-zinc-800/60 pb-4">
            <div className="text-left">
              <p className="text-[10px] font-extrabold uppercase tracking-widest text-slate-450 dark:text-slate-500">Pipeline hoạt động</p>
              <h2 className="mt-1 text-sm font-bold text-slate-900 dark:text-white truncate max-w-[150px]">{activeJob ? activeJob.stepName : "Sẵn sàng khởi động"}</h2>
            </div>
            <div className="rounded-full bg-blue-50 dark:bg-blue-500/10 border border-blue-200 dark:border-blue-500/20 px-3 py-1.5 text-[10px] font-extrabold uppercase tracking-widest text-blue-750 dark:text-blue-400">System Live</div>
          </div>

          {/* Premium Vertical Timeline with connection line */}
          <div className="mt-6 pl-4.5 relative border-l border-slate-200 dark:border-zinc-800 space-y-4 flex-1">
            {pipeline.map((step, index) => {
              const isDone = index + 1 < activeStep;
              const isActive = index + 1 === activeStep;
              return (
                <div key={step.label} className="relative flex items-center justify-between py-1">
                  {/* Circle Node */}
                  <div className={`absolute -left-[24.5px] flex h-4 w-4 items-center justify-center rounded-full border bg-white transition ${
                    isActive ? "border-blue-600 ring-4 ring-blue-500/10" :
                    isDone ? "border-emerald-500 bg-emerald-500" :
                    "border-slate-300 dark:border-zinc-700 bg-white"
                  }`}>
                    {isDone ? (
                      <CheckCircle2 className="h-3 w-3 text-white fill-current" />
                    ) : isActive ? (
                      <div className="h-1.5 w-1.5 rounded-full bg-blue-600 animate-ping" />
                    ) : null}
                  </div>
                  
                  {/* Step Metadata */}
                  <div className="text-left">
                    <p className={`text-xs font-bold leading-tight ${isActive ? "text-blue-650" : isDone ? "text-emerald-700" : "text-slate-500"}`}>
                      {step.label}
                    </p>
                    <p className="text-[10px] text-slate-450 dark:text-slate-500 leading-normal font-semibold">
                      {step.desc}
                    </p>
                  </div>

                  {/* Status Indicator */}
                  {isActive && (
                    <span className="text-[9px] font-extrabold uppercase tracking-widest text-blue-650 dark:text-blue-450 animate-pulse bg-blue-50 dark:bg-blue-900/40 px-2 py-0.5 rounded-full">
                      Running
                    </span>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      </div>

      {/* 4 Stat Cards */}
      <StatsCards total={videoCount} done={doneCount} running={runningCount} />

      {/* Recent Outputs grid */}
      {recentVideos.length > 0 && (
        <section className="space-y-5 text-left">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-xl font-bold tracking-tight text-slate-900 dark:text-white font-sans">Thành phẩm gần đây</h2>
              <p className="text-xs text-slate-500 dark:text-slate-400 font-semibold">Các video lồng tiếng đã hoàn thành, sẵn sàng tải xuống hoặc xuất bản.</p>
            </div>
            <Link href="/library" className="text-xs font-extrabold text-blue-600 dark:text-blue-400 hover:underline transition flex items-center gap-1">
              Xem toàn bộ Library <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
            {recentVideos.map((video) => (
              <VideoCard
                key={video.id}
                video={video}
                onPreview={(url, title) => {
                  setPreviewVideoUrl(url);
                  setPreviewVideoTitle(title);
                }}
                onCopyFeedback={(msg) => setToast(msg)}
              />
            ))}
          </div>
        </section>
      )}

      {/* Main Grid: Job queue list & Side controls */}
      <section className="grid gap-8 xl:grid-cols-[1fr_360px]">
        
        {/* Queue card */}
        <div className="premium-card overflow-hidden border border-slate-200 dark:border-zinc-800">
          <div className="flex flex-col gap-4 border-b border-slate-100 dark:border-zinc-800/60 p-6 md:flex-row md:items-center md:justify-between bg-slate-50/50 dark:bg-zinc-850/20">
            <div className="text-left space-y-1">
              <h2 className="text-base font-bold text-slate-900 dark:text-white uppercase tracking-wide">Danh sách luồng công việc</h2>
              <p className="text-xs text-slate-500 dark:text-slate-400 font-semibold">Xem tiến trình, tải thành phẩm, hoặc xóa luồng xử lý video.</p>
            </div>
            <div className="flex flex-wrap gap-2">
              {(["all", "running", "done", "error"] as const).map((filter) => (
                <button 
                  key={filter} 
                  onClick={() => setJobFilter(filter)} 
                  className={`rounded-xl px-4 py-2 text-xs font-bold capitalize transition-all duration-150 ${
                    jobFilter === filter 
                      ? "bg-blue-600 text-white shadow-sm border border-blue-600" 
                      : "bg-white dark:bg-zinc-800 border border-slate-200 dark:border-zinc-700 text-slate-500 dark:text-slate-450 hover:bg-slate-50 dark:hover:bg-zinc-700"
                  }`}
                >
                  {filter === "all" ? "Tất cả" : filter === "running" ? "Đang chạy" : filter === "done" ? "Đã xong" : "Lỗi"}
                </button>
              ))}
            </div>
          </div>

          {/* Job Rows Scroll area */}
          <div className="divide-y divide-slate-100 dark:divide-zinc-800/65 bg-transparent">
            {filteredSubtitlesJobs(filteredJobs).length === 0 ? (
              <div className="text-center py-20 text-slate-450 dark:text-slate-500 text-xs flex flex-col items-center justify-center gap-3 font-semibold">
                <HelpCircle className="h-8 w-8 text-slate-300 dark:text-zinc-700 animate-bounce" />
                Không tìm thấy job nào phù hợp.
              </div>
            ) : (
              filteredSubtitlesJobs(filteredJobs).map((job) => (
                <JobRow
                  key={job.id}
                  job={job}
                  pipelineLength={pipeline.length}
                  onCancel={cancelJob}
                  onRetry={retryJob}
                  onDelete={deleteJob}
                  getTimeAgo={getTimeAgo}
                />
              ))
            )}
          </div>
        </div>

        {/* SIDE COLUMN: Quick Studio Control Panels */}
        <div className="space-y-6 text-left">
          
          <div className="premium-card p-6 border border-slate-200 dark:border-zinc-800">
            <h2 className="text-xs font-extrabold uppercase tracking-widest text-slate-800 dark:text-slate-300 flex items-center gap-2">
              <Mic2 className="h-4.5 w-4.5 text-blue-600 dark:text-blue-400" />
              Voice Studio
            </h2>
            <p className="mt-2.5 text-xs leading-relaxed text-slate-500 dark:text-slate-400 font-semibold">Test nhanh và nghe thử các cấu hình giọng nói AI trước khi render hàng loạt.</p>
            <div className="mt-5 grid grid-cols-2 gap-3">
              {['Nam review', 'Nữ kể chuyện', 'TikTok nhanh', 'Documentary'].map((voice) => (
                <button 
                  key={voice} 
                  onClick={() => setToast(`Preset ${voice} đã sẵn sàng cho Voice Studio.`)} 
                  className="rounded-2xl border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-800/40 px-3.5 py-4 text-left text-xs font-bold text-slate-700 dark:text-slate-200 transition-all duration-150 hover:border-blue-500 hover:bg-blue-500/[0.02]"
                >
                  <Mic2 className="mb-2.5 h-4.5 w-4.5 text-blue-600 dark:text-blue-450" />
                  {voice}
                </button>
              ))}
            </div>
          </div>

          <div className="premium-card p-6 border border-slate-200 dark:border-zinc-800">
            <div className="flex items-center gap-3">
              <div className="rounded-2xl bg-blue-50 dark:bg-blue-500/10 border border-blue-200 dark:border-blue-500/20 p-3 text-blue-600 dark:text-violet-300">
                <Rocket className="h-5 w-5 animate-bounce" />
              </div>
              <div className="text-left">
                <h2 className="text-xs font-extrabold text-slate-850 dark:text-white uppercase tracking-widest leading-none">Quick Actions</h2>
                <p className="text-[10px] font-extrabold text-slate-400 dark:text-slate-500 uppercase mt-2 leading-none">Tiện ích tối ưu</p>
              </div>
            </div>
            <div className="mt-5 space-y-3 text-xs text-slate-650 dark:text-slate-350">
              <ChecklistItem text="Cấu hình Preset động & Lưu bền vững" />
              <ChecklistItem text="Theo dõi phần trăm tiến trình tại Dashboard" />
              <ChecklistItem text="Hủy chạy tiến trình và Xóa Job nhanh" />
            </div>
          </div>
          
        </div>
      </section>

      {/* Lightbox Video Player Modal */}
      {previewVideoUrl && (
        <div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/60 dark:bg-black/80 backdrop-blur-md p-4 animate-in fade-in duration-200">
          <div className="premium-card w-full max-w-3xl overflow-hidden shadow-2xl relative bg-white dark:bg-zinc-900 border-slate-200 dark:border-zinc-800">
            <div className="flex items-center justify-between border-b border-slate-100 dark:border-zinc-800/60 p-4 bg-slate-50/50 dark:bg-zinc-950/40">
              <h3 className="text-xs font-extrabold text-slate-800 dark:text-white truncate max-w-md uppercase tracking-wider">{previewVideoTitle || "Xem trước Video"}</h3>
              <button 
                onClick={() => {
                  setPreviewVideoUrl(null);
                  setPreviewVideoTitle(null);
                }} 
                className="rounded-xl bg-slate-100 dark:bg-zinc-800 border border-slate-200 dark:border-zinc-700 p-2 text-slate-500 hover:text-slate-900 transition shadow-sm"
              >
                <X className="h-4.5 w-4.5" />
              </button>
            </div>
            <div className="aspect-video w-full bg-black relative flex items-center justify-center">
              <video 
                src={previewVideoUrl} 
                controls 
                autoPlay 
                className="w-full h-full object-contain"
              />
            </div>
            <div className="p-4 bg-slate-50 dark:bg-zinc-950/20 text-center flex items-center justify-between text-xs text-slate-400 font-semibold border-t border-slate-150 dark:border-zinc-800/60">
              <span>Đang phát từ luồng lưu trữ cục bộ</span>
              <a 
                href={previewVideoUrl} 
                download 
                className="inline-flex h-10 items-center gap-1.5 rounded-xl bg-gradient-to-r from-blue-600 to-purple-600 px-4 text-white font-extrabold hover:brightness-110 hover:-translate-y-[1px] active:scale-[0.98] transition shadow-sm"
              >
                <Download className="h-3.5 w-3.5" /> Tải về thiết bị
              </a>
            </div>
          </div>
        </div>
      )}

    </div>
  );
}

function ChecklistItem({ text }: { text: string }) {
  return (
    <div className="flex items-center gap-3 rounded-2xl bg-slate-50 dark:bg-zinc-950/40 border border-slate-200 dark:border-zinc-800/60 p-3.5 text-left shadow-sm">
      <CheckCircle2 className="h-4.5 w-4.5 text-emerald-500 flex-shrink-0" />
      <span className="font-extrabold leading-normal text-slate-700 dark:text-slate-300 text-xs">{text}</span>
    </div>
  );
}

// Helper to filter items and guarantee they are valid
function filteredSubtitlesJobs(jobList: Job[]): Job[] {
  return jobList.filter(j => j && j.id);
}

const demoJobs: Job[] = [
  { id: "demo-1", status: "running", step: 5, stepName: "Generating Vietnamese voice", startedAt: new Date(Date.now() - 8 * 60000).toISOString(), voice: "Nam review", url: "https://tiktok.com/@creator/video/7392..." },
  { id: "demo-2", status: "done", step: 7, stepName: "Published", startedAt: new Date(Date.now() - 42 * 60000).toISOString(), voice: "Nữ kể chuyện", url: "YouTube Shorts - travel recap" },
  { id: "demo-3", status: "error", step: 4, stepName: "Translation needs retry", startedAt: new Date(Date.now() - 2 * 3600000).toISOString(), voice: "Documentary", url: "Facebook Reel - product demo" },
];

function getTimeAgo(dateStr: string): string {
  const diff = Date.now() - new Date(dateStr).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return "Vừa xong";
  if (mins < 60) return `${mins} phút trước`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours} giờ trước`;
  return `${Math.floor(hours / 24)} ngày trước`;
}
