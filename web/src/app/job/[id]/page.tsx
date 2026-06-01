"use client";

import { useCallback, useEffect, useMemo, useState, useRef } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import {
  Archive,
  CheckCircle2,
  Copy,
  Download,
  FileText,
  Gauge,
  Loader2,
  Play,
  RefreshCw,
  RotateCcw,
  Sparkles,
  Terminal,
  Wand2,
  Save,
  Rocket,
  ArrowLeft,
  X,
  Volume2,
  Scissors,
  Languages,
  Mic2,
  Check,
  Video,
  Search,
  Cpu,
  Info,
  Tv,
} from "lucide-react";

import { PipelineStatus, PipelineStep } from "@/components/PipelineStatus";

interface Job {
  id: string;
  url?: string | null;
  status: "running" | "done" | "error";
  step: number;
  stepName: string;
  startedAt: string;
  completedAt?: string;
  voice?: string;
  bgmVolume?: string;
  voiceVolume?: string;
  exitCode?: number;
}

interface SubtitleSegment {
  index: number;
  start: string;
  end: string;
  text: string;
}

const pipelineSteps = [
  { label: "Download", desc: "Tải video gốc với Proxy rotation", icon: Download },
  { label: "Audio Split", desc: "Tách giọng nói & nhạc nền (Demucs)", icon: Scissors },
  { label: "STT Transcription", desc: "Chuyển giọng nói -> text (Whisper)", icon: Mic2 },
  { label: "Translate", desc: "Dịch AI (9Router + Gemini fallback)", icon: Languages },
  { label: "TTS Synthesis", desc: "Tổng hợp giọng nói (Edge/Piper/XTTS)", icon: Wand2 },
  { label: "Audio Mix", desc: "Mix lồng tiếng mới với BGM gốc", icon: Volume2 },
  { label: "Render", desc: "Đóng gói video hoàn thiện (FFmpeg)", icon: Play },
];

export default function JobDetailPage() {
  const params = useParams();
  const jobId = params.id as string;
  const [job, setJob] = useState<Job | null>(null);
  const [log, setLog] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  // Subtitle Studio States
  const [subtitles, setSubtitles] = useState<SubtitleSegment[]>([]);
  const [dirtyIndexes, setDirtyIndexes] = useState<number[]>([]);
  const [subtitlesLoading, setSubtitlesLoading] = useState(true);
  const [subtitlesSaving, setSubtitlesSaving] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  
  const consoleEndRef = useRef<HTMLPreElement>(null);

  const fetchJob = useCallback(() => {
    fetch(`/api/jobs/${jobId}`)
      .then(async (res) => {
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "Không tìm thấy thông tin Job");
        setJob(data.job);
        setLog(data.log || "");
        setError(null);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Lỗi khi tải thông tin Job"))
      .finally(() => setLoading(false));
  }, [jobId]);

  const fetchSubtitles = useCallback(() => {
    fetch(`/api/jobs/${jobId}/subtitles`)
      .then((res) => res.json())
      .then((data) => {
        setSubtitles(data.segments || []);
      })
      .catch(() => {})
      .finally(() => setSubtitlesLoading(false));
  }, [jobId]);

  const runJobAction = async (action: "retry" | "mark-done" | "archive") => {
    const res = await fetch(`/api/jobs/${jobId}/actions`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action }),
    });
    const data = await res.json();
    if (!res.ok) {
      setError(data.error || "Thao tác thất bại");
      return;
    }
    setJob(data.job);
    fetchJob();
  };

  const cancelRunningJob = async () => {
    if (!confirm("Bạn có chắc chắn muốn hủy quy trình xử lý của job này?")) return;
    try {
      const res = await fetch(`/api/jobs/${jobId}/cancel`, { method: "POST" });
      if (res.ok) {
        setToast("Đang dừng pipeline...");
        fetchJob();
      }
    } catch {
      setError("Lỗi khi gửi yêu cầu hủy.");
    }
  };

  const saveSubtitles = async (triggerAction?: "redub") => {
    setSubtitlesSaving(true);
    try {
      const res = await fetch(`/api/jobs/${jobId}/subtitles`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ segments: subtitles, triggerAction }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Gặp lỗi khi lưu phụ đề");
      
      setDirtyIndexes([]);
      setToast(triggerAction === "redub" ? "Đã lưu phụ đề & Kích hoạt lồng tiếng lại!" : "Đã lưu phụ đề thành công.");
      if (triggerAction === "redub") {
        fetchJob();
      }
    } catch (err) {
      setToast(err instanceof Error ? err.message : "Có lỗi xảy ra khi lưu phụ đề");
    } finally {
      setSubtitlesSaving(false);
    }
  };

  const updateSubtitleText = (index: number, newText: string) => {
    setSubtitles((prev) =>
      prev.map((sub) => (sub.index === index ? { ...sub, text: newText } : sub))
    );
    if (!dirtyIndexes.includes(index)) {
      setDirtyIndexes((prev) => [...prev, index]);
    }
  };

  useEffect(() => {
    fetchJob();
    fetchSubtitles();
    
    // Set up real-time status update loop
    const interval = setInterval(() => {
      fetchJob();
    }, 4000);
    
    return () => clearInterval(interval);
  }, [fetchJob, fetchSubtitles]);

  // Scroll logs console to bottom on update
  useEffect(() => {
    if (consoleEndRef.current) {
      consoleEndRef.current.scrollTop = consoleEndRef.current.scrollHeight;
    }
  }, [log]);

  const elapsed = useMemo(() => {
    if (!job) return "0s";
    return getElapsed(job.startedAt, job.completedAt);
  }, [job]);

  const progress = useMemo(() => {
    if (!job) return 0;
    if (job.status === "done") return 100;
    const currentStep = job.step || 1;
    return Math.min(95, Math.round(((currentStep - 0.5) / 7) * 100));
  }, [job]);

  const estRemaining = useMemo(() => {
    if (!job || job.status === "done") return "Đã hoàn thành";
    if (job.status === "error") return "Dừng do lỗi";
    
    const currentStep = job.step || 1;
    const avgSecsPerStep: { [key: number]: number } = {
      1: 20, // Download
      2: 25, // Audio splitting
      3: 35, // Whisper STT
      4: 15, // Translation
      5: 30, // Voice Synthesis
      6: 10, // Audio mix
      7: 15, // FFmpeg render
    };
    
    let totalSecs = 0;
    for (let s = currentStep; s <= 7; s++) {
      totalSecs += avgSecsPerStep[s] || 15;
    }
    
    if (totalSecs < 60) return `~${totalSecs} giây`;
    return `~${Math.round(totalSecs / 60)} phút`;
  }, [job]);

  // Convert pipeline steps to PipelineStatus format
  const pipelineStepsData = useMemo<PipelineStep[]>(() => {
    return pipelineSteps.map((step, index) => {
      const stepNum = index + 1;
      let status: "completed" | "running" | "pending" | "failed" = "pending";
      
      if (job?.status === "error" && job?.step === stepNum) {
        status = "failed";
      } else if (job?.status === "done" || (job?.step && job.step > stepNum)) {
        status = "completed";
      } else if (job?.status === "running" && job?.step === stepNum) {
        status = "running";
      }
      
      return {
        name: step.label,
        status,
        description: step.desc,
      };
    });
  }, [job]);

  // Filter subtitles by search query
  const filteredSubtitles = useMemo(() => {
    if (!searchQuery.trim()) return subtitles;
    const query = searchQuery.toLowerCase();
    return subtitles.filter(
      (sub) => 
        sub.text.toLowerCase().includes(query) || 
        sub.index.toString() === query
    );
  }, [subtitles, searchQuery]);

  if (loading) {
    return (
      <div className="flex h-screen items-center justify-center bg-transparent text-slate-900 dark:text-slate-100">
        <div className="text-center space-y-4">
          <Loader2 className="mx-auto h-12 w-12 animate-spin text-blue-600" />
          <p className="text-sm font-semibold text-slate-500 uppercase tracking-widest">Đang khởi tạo studio...</p>
        </div>
      </div>
    );
  }

  // Circular progress stroke calculation
  const radius = 64;
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset = circumference - (progress / 100) * circumference;

  return (
    <div className="min-h-screen bg-transparent text-slate-800 dark:text-slate-100 pb-16 font-sans">
      {/* Top Premium Nav header */}
      <header className="sticky top-0 z-40 border-b border-slate-200 dark:border-zinc-800 bg-white/85 dark:bg-zinc-900/60 backdrop-blur-md px-8 py-5">
        <div className="max-w-7xl mx-auto flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-4">
            <Link href="/" className="flex items-center justify-center h-11 w-11 rounded-2xl bg-slate-100 dark:bg-zinc-800 border border-slate-200 dark:border-zinc-700 hover:bg-slate-200 transition text-slate-500 dark:text-slate-300 shadow-sm">
              <ArrowLeft className="h-5 w-5" />
            </Link>
            <div className="text-left">
              <div className="flex items-center gap-3">
                <h1 className="text-2xl font-black tracking-tight text-slate-900 dark:text-white font-sans">Pipeline Studio</h1>
                <span className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-extrabold border transition ${
                  job?.status === "done" ? "bg-emerald-50 text-emerald-700 border-emerald-250 dark:bg-emerald-500/10 dark:text-emerald-400 dark:border-emerald-500/20" :
                  job?.status === "error" ? "bg-rose-50 text-rose-700 border-rose-250 dark:bg-rose-500/10 dark:text-rose-400 dark:border-rose-500/20" :
                  "bg-blue-50 text-blue-700 border-blue-200 dark:bg-blue-500/10 dark:text-blue-400 dark:border-blue-500/20 animate-glow"
                }`}>
                  {job?.status === "running" ? <span className="h-1.5 w-1.5 rounded-full bg-blue-600 animate-ping" /> : null}
                  {job?.status === "running" ? "Đang xử lý" : job?.status === "done" ? "Hoàn tất" : "Lỗi"}
                </span>
              </div>
              <p className="text-[10px] text-slate-450 dark:text-slate-500 mt-1.5 break-all font-mono font-bold">Job ID: {jobId}</p>
            </div>
          </div>

          <div className="flex flex-wrap gap-2.5">
            <button onClick={fetchJob} className="inline-flex items-center gap-2 rounded-xl bg-white dark:bg-zinc-800 border border-slate-200 dark:border-zinc-700 px-4 py-2.5 text-xs font-bold text-slate-600 dark:text-slate-200 hover:bg-slate-50 transition shadow-sm"><RefreshCw className="h-3.5 w-3.5" />Cập nhật</button>
            <button onClick={() => { navigator.clipboard.writeText(jobId); setCopied(true); setTimeout(() => setCopied(false), 1200); }} className="inline-flex items-center gap-2 rounded-xl bg-blue-50 dark:bg-blue-500/10 border border-blue-200 dark:border-blue-500/20 px-4 py-2.5 text-xs font-bold text-blue-600 dark:text-blue-400 hover:bg-blue-100 transition shadow-sm">
              {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
              {copied ? "Đã copy" : "Copy ID"}
            </button>
            
            {job?.status === "running" ? (
              <button onClick={cancelRunningJob} className="inline-flex items-center gap-2 rounded-xl bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/20 px-4 py-2.5 text-xs font-bold text-rose-600 dark:text-rose-400 hover:bg-rose-100 transition">Hủy Job</button>
            ) : (
              <button onClick={() => runJobAction("retry")} className="inline-flex items-center gap-2 rounded-xl bg-amber-50 dark:bg-amber-500/10 border border-amber-200 dark:border-amber-500/20 px-4 py-2.5 text-xs font-bold text-amber-600 dark:text-amber-400 hover:bg-amber-100 transition"><RotateCcw className="h-3.5 w-3.5" />Chạy lại</button>
            )}

            <button onClick={() => runJobAction("mark-done")} className="inline-flex items-center gap-2 rounded-xl bg-emerald-50 dark:bg-emerald-500/10 border border-emerald-200 dark:border-emerald-500/20 px-4 py-2.5 text-xs font-bold text-emerald-600 dark:text-emerald-300 hover:bg-emerald-100 transition">Hoàn thành</button>
            <button onClick={() => runJobAction("archive")} className="inline-flex items-center gap-2 rounded-xl bg-white dark:bg-zinc-800 border border-slate-200 dark:border-zinc-700 px-4 py-2.5 text-xs font-bold text-slate-600 dark:text-slate-300 hover:bg-slate-50 transition shadow-sm"><Archive className="h-3.5 w-3.5" />Lưu trữ</button>
          </div>
        </div>
      </header>

      {/* Main Grid Layout */}
      <main className="max-w-7xl mx-auto px-8 mt-8 grid gap-8 lg:grid-cols-[380px_1fr]">
        
        {/* LEFT COLUMN: Metric / Details & Real-time Timeline */}
        <div className="space-y-8 text-left">
          
          {/* Circular Progress & Detail Card */}
          <div className="premium-card p-6 flex flex-col items-center text-center relative overflow-hidden shadow-sm bg-white dark:bg-zinc-900 border border-slate-200 dark:border-zinc-800">
            {/* Mesh background glow */}
            <div className="absolute top-0 right-0 h-32 w-32 bg-gradient-to-br from-blue-500/5 to-indigo-500/5 blur-3xl rounded-full" />
            
            <div className="relative flex items-center justify-center mt-6">
              <svg className="w-40 h-40 transform -rotate-90">
                <circle cx="80" cy="80" r={radius} className="text-slate-100 dark:text-zinc-800" strokeWidth="10" stroke="currentColor" fill="transparent" />
                <circle 
                  cx="80" cy="80" r={radius} 
                  className="text-blue-600 dark:text-blue-400 transition-all duration-700" 
                  strokeWidth="10" 
                  stroke="currentColor" 
                  fill="transparent" 
                  strokeDasharray={circumference}
                  strokeDashoffset={strokeDashoffset}
                  strokeLinecap="round"
                  style={{ filter: "drop-shadow(0px 0px 8px rgba(37, 99, 235, 0.2))" }}
                />
              </svg>
              <div className="absolute text-center">
                <p className="text-4xl font-black text-slate-800 dark:text-white tracking-tighter font-sans">{progress}%</p>
                <p className="text-[10px] text-slate-400 dark:text-slate-500 uppercase tracking-widest mt-1.5 font-extrabold">Tiến độ</p>
              </div>
            </div>

            <div className="mt-8 w-full space-y-4 text-left">
              <div className="rounded-2xl bg-slate-50/50 dark:bg-zinc-950/20 border border-slate-200 dark:border-zinc-800 p-4">
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-450 dark:text-slate-500">Tiến trình xử lý</h3>
                <p className="text-sm font-bold text-slate-850 dark:text-white mt-1.5 flex items-center gap-2">
                  <span className="h-2.5 w-2.5 rounded-full bg-blue-600 animate-pulse" />
                  {job?.stepName} (Bước {job?.step || 1}/7)
                </p>
              </div>
              
              <div className="grid grid-cols-2 gap-4 pt-2 text-xs">
                <div className="rounded-2xl bg-slate-50/50 dark:bg-zinc-950/20 border border-slate-200 dark:border-zinc-800 p-3">
                  <span className="text-slate-450 dark:text-slate-500 uppercase tracking-wider text-[9px] font-bold block">Đã chạy</span>
                  <span className="text-slate-800 dark:text-white font-extrabold block mt-1.5 font-mono">{elapsed}</span>
                </div>
                <div className="rounded-2xl bg-slate-50/50 dark:bg-zinc-950/20 border border-slate-200 dark:border-zinc-800 p-3">
                  <span className="text-slate-450 dark:text-slate-500 uppercase tracking-wider text-[9px] font-bold block">Ước tính còn</span>
                  <span className="text-blue-600 dark:text-blue-400 font-extrabold block mt-1.5">{estRemaining}</span>
                </div>
              </div>
              
              <div className="rounded-2xl bg-slate-50/50 dark:bg-zinc-950/20 border border-slate-200 dark:border-zinc-800 p-4 flex items-center justify-between text-xs font-bold">
                <div className="flex items-center gap-2">
                  <Cpu className="h-4.5 w-4.5 text-blue-650" />
                  <span className="text-slate-500 dark:text-slate-350">Model Engine:</span>
                </div>
                <span className="text-slate-850 dark:text-white font-mono uppercase">{job?.voice ? job.voice.split(":")[0] : "Edge-TTS"}</span>
              </div>
            </div>
          </div>

          {/* Vertical Pipeline Steps Visualizer */}
          <div className="premium-card p-6 bg-white dark:bg-zinc-900 border border-slate-200 dark:border-zinc-800 shadow-sm">
            <h2 className="text-xs font-bold uppercase tracking-wider text-slate-800 dark:text-slate-300 mb-6 flex items-center gap-2">
              <Gauge className="h-4.5 w-4.5 text-blue-600" />
              Tiến trình Pipeline
            </h2>
            <PipelineStatus steps={pipelineStepsData} />
          </div>

        </div>

        {/* RIGHT COLUMN: Output Preview & Subtitles Editor */}
        <div className="space-y-8 text-left">
          
          {/* Dynamic Video Player */}
          <div className="premium-card p-6 bg-white dark:bg-zinc-900 border border-slate-200 dark:border-zinc-800 shadow-sm">
            <h2 className="text-xs font-bold uppercase tracking-wider text-slate-800 dark:text-slate-300 mb-5 flex items-center gap-2">
              <Video className="h-4.5 w-4.5 text-blue-600" />
              Preview & Output
            </h2>
            <div className="aspect-video w-full rounded-[24px] border border-slate-200 dark:border-zinc-800 overflow-hidden bg-slate-100 dark:bg-[#030308] relative flex items-center justify-center shadow-inner">
              <video 
                src={`/api/videos/${jobId}/stream`} 
                controls 
                className="w-full h-full object-contain"
              />
              {job?.status !== "done" && (
                <div className="absolute top-4 left-4 z-10 rounded-xl bg-slate-900/90 dark:bg-slate-950/80 border border-blue-500/20 px-3 py-1.5 text-[10px] font-extrabold uppercase tracking-widest text-blue-400 dark:text-cyan-300 animate-pulse flex items-center gap-1.5 backdrop-blur-md">
                  <span className="h-1.5 w-1.5 rounded-full bg-blue-600 animate-ping" />
                  Đang xử lý · Preview tạm thời
                </div>
              )}
            </div>

            {/* Video metadata specs */}
            <div className="mt-6 grid grid-cols-1 md:grid-cols-3 gap-4 text-xs font-bold">
              <div className="rounded-2xl bg-slate-50/50 dark:bg-zinc-950/20 border border-slate-200 dark:border-zinc-800 p-4">
                <span className="text-[10px] font-extrabold uppercase tracking-widest text-slate-450 dark:text-slate-500 block">Link nguồn video</span>
                <span className="text-slate-650 dark:text-slate-350 truncate block mt-2">{job?.url || "Video tải lên từ thiết bị / Local file"}</span>
              </div>
              <div className="rounded-2xl bg-slate-50/50 dark:bg-zinc-950/20 border border-slate-200 dark:border-zinc-800 p-4">
                <span className="text-[10px] font-extrabold uppercase tracking-widest text-slate-450 dark:text-slate-500 block">Thư mục kết xuất</span>
                <span className="text-slate-650 dark:text-slate-350 block mt-2 font-mono text-[10px]">data/output/{jobId}_FINAL.mp4</span>
              </div>
              <div className="rounded-2xl bg-slate-50/50 dark:bg-zinc-950/20 border border-slate-200 dark:border-zinc-800 p-4">
                <span className="text-[10px] font-extrabold uppercase tracking-widest text-slate-450 dark:text-slate-500 block">Tỷ lệ trộn âm thanh (Mixer)</span>
                <span className="text-slate-650 dark:text-slate-350 block mt-2">Giọng nói {job?.voiceVolume || "1.6"}x / Nhạc nền {job?.bgmVolume || "0.15"}x</span>
              </div>
            </div>
            
            {/* Specs badge analyzer */}
            <div className="mt-4 flex flex-wrap gap-2 pt-4 border-t border-slate-100 dark:border-zinc-800/60 text-[10px] text-slate-500 dark:text-slate-400">
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-xl bg-slate-50 dark:bg-zinc-800/50 border border-slate-200 dark:border-zinc-800 font-extrabold"><Tv className="h-3.5 w-3.5 text-blue-600" /> MP4 (H.264 / AAC)</span>
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-xl bg-slate-50 dark:bg-zinc-800/50 border border-slate-200 dark:border-zinc-800 font-extrabold"><Cpu className="h-3.5 w-3.5 text-purple-600" /> Hardware Encoding Compositor</span>
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-xl bg-slate-50 dark:bg-zinc-800/50 border border-slate-200 dark:border-zinc-800 font-extrabold"><Sparkles className="h-3.5 w-3.5 text-pink-500" /> VIP Viral Anti-Fingerprint Active</span>
            </div>
          </div>

          {/* Transcript Studio: Subtitles Grid Editor */}
          <div className="premium-card flex flex-col h-[650px] overflow-hidden border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 shadow-sm">
            <div className="border-b border-slate-150 dark:border-zinc-850 p-5 bg-slate-50/50 dark:bg-zinc-950/20 flex flex-col gap-4">
              
              <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <h2 className="text-xs font-bold uppercase tracking-wider text-slate-800 dark:text-slate-300 flex items-center gap-2">
                    <FileText className="h-4.5 w-4.5 text-blue-600" />
                    Subtitle Studio
                  </h2>
                  <p className="text-xs text-slate-500 dark:text-slate-450 mt-1 font-semibold">Chỉnh sửa văn bản và đồng bộ thời gian trực tiếp.</p>
                </div>
                
                <div className="flex gap-2">
                  <button 
                    onClick={() => saveSubtitles()} 
                    disabled={subtitlesSaving || subtitlesLoading}
                    className="inline-flex h-10 items-center gap-2 rounded-xl bg-slate-50 dark:bg-zinc-800 border border-slate-200 dark:border-zinc-700 px-4 text-xs font-bold text-slate-700 dark:text-slate-200 hover:bg-slate-100 transition disabled:opacity-50 shadow-sm cursor-pointer"
                  >
                    {subtitlesSaving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
                    Lưu phụ đề
                  </button>
                  <button 
                    onClick={() => saveSubtitles("redub")} 
                    disabled={subtitlesSaving || subtitlesLoading}
                    className="inline-flex h-10 items-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-purple-650 px-4 text-xs font-bold text-white shadow-sm hover:brightness-110 hover:-translate-y-[1px] active:scale-[0.98] transition disabled:opacity-50 cursor-pointer"
                  >
                    <Rocket className="h-3.5 w-3.5" />
                    Dub & Render lại
                  </button>
                </div>
              </div>
              
              {/* Search Bar filter */}
              <div className="relative w-full">
                <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400 dark:text-slate-500" />
                <input 
                  type="text"
                  placeholder="Tìm kiếm phân đoạn, số thứ tự hoặc từ khóa..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="w-full pl-10 pr-4 py-2.5 rounded-xl border border-slate-200 dark:border-zinc-800 bg-slate-50/50 dark:bg-zinc-950/30 text-xs text-slate-800 dark:text-slate-200 outline-none focus:border-blue-600 transition font-medium"
                />
                {searchQuery && (
                  <button onClick={() => setSearchQuery("")} className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-800"><X className="h-3.5 w-3.5" /></button>
                )}
              </div>

            </div>

            {/* Subtitles scrollable container */}
            <div className="flex-1 overflow-y-auto p-6 space-y-4 bg-slate-50/20 dark:bg-zinc-950/20">
              {subtitlesLoading ? (
                <div className="flex h-60 items-center justify-center">
                  <div className="text-center space-y-2">
                    <Loader2 className="mx-auto h-6 w-6 animate-spin text-blue-600" />
                    <p className="text-xs text-slate-500">Đang đồng bộ danh sách phụ đề...</p>
                  </div>
                </div>
              ) : filteredSubtitles.length === 0 ? (
                <div className="text-center text-slate-450 dark:text-slate-500 text-xs py-16 flex flex-col items-center justify-center gap-3">
                  <Info className="h-8 w-8 text-slate-300 dark:text-slate-700" />
                  <p>Không tìm thấy phụ đề phù hợp.</p>
                </div>
              ) : (
                filteredSubtitles.map((row) => {
                  const charCount = row.text.length;
                  const isDirty = dirtyIndexes.includes(row.index);
                  
                  return (
                    <div key={row.index} className={`grid gap-4 p-4 rounded-2xl border transition duration-150 md:grid-cols-[130px_1fr] text-left ${
                      isDirty 
                        ? "bg-amber-500/[0.01] border-amber-500/20 hover:border-amber-500/30" 
                        : "bg-white dark:bg-zinc-900 border-slate-200 dark:border-zinc-800 hover:border-blue-500 hover:bg-slate-50 dark:hover:bg-zinc-800/40"
                    }`}>
                      <div className="space-y-2.5 flex flex-col justify-center">
                        <div className="flex items-center gap-2">
                          <span className="inline-flex px-2.5 py-0.5 rounded-full bg-blue-500/10 dark:bg-blue-400/10 text-blue-650 dark:text-blue-400 font-extrabold text-[9px] uppercase tracking-widest">
                            Phân đoạn #{row.index}
                          </span>
                          {isDirty && (
                            <span className="inline-flex px-2 py-0.5 rounded-full bg-amber-400/10 text-amber-600 dark:text-amber-300 font-extrabold text-[8px] uppercase tracking-wider border border-amber-500/20 animate-pulse">
                              Chưa lưu
                            </span>
                          )}
                        </div>
                        <p className="font-mono text-[10px] text-slate-500 dark:text-slate-400 leading-4">{row.start} <span className="text-blue-600 font-bold">→</span> {row.end}</p>
                      </div>
                      
                      <div className="relative">
                        <textarea 
                          value={row.text} 
                          onChange={(e) => updateSubtitleText(row.index, e.target.value)}
                          className={`min-h-16 w-full rounded-xl border p-3.5 pr-14 text-xs outline-none transition duration-150 font-medium ${
                            charCount > 40
                              ? "border-rose-500/30 focus:border-rose-500/60 bg-rose-500/[0.02] text-rose-700 dark:text-rose-350"
                              : charCount >= 32
                              ? "border-amber-500/25 focus:border-amber-500/50 bg-amber-500/[0.015] text-amber-700 dark:text-amber-350"
                              : "border-slate-250 dark:border-zinc-800 bg-white dark:bg-zinc-950/30 focus:border-blue-600 text-slate-800 dark:text-slate-100"
                          }`} 
                        />
                        {/* Subtitle character count badge */}
                        <span className={`absolute right-3.5 bottom-3 text-[9px] font-bold px-2 py-0.5 rounded-md border transition duration-150 ${
                          charCount > 40
                            ? "bg-rose-500/15 border-rose-500/20 text-rose-600 dark:text-rose-450 animate-pulse"
                            : charCount >= 32
                            ? "bg-amber-500/15 border-amber-500/20 text-amber-600 dark:text-amber-450"
                            : "bg-slate-100 dark:bg-zinc-800 border-slate-200 dark:border-zinc-700 text-slate-450"
                        }`} title={charCount > 40 ? "Phụ đề dài hơn 40 ký tự, dòng chữ có thể bị tràn!" : charCount >= 32 ? "Gần đạt giới hạn khuyên dùng!" : "Số ký tự"}>
                          {charCount} ký tự
                        </span>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>

          {/* Real-time Streaming Log Console */}
          <div className="premium-card overflow-hidden flex flex-col h-[300px] border border-slate-200 dark:border-zinc-800 shadow-sm bg-white dark:bg-zinc-900">
            <div className="border-b border-slate-200 dark:border-zinc-800 px-5 py-4 flex items-center justify-between bg-slate-50/50 dark:bg-zinc-950/40">
              <div className="flex items-center gap-2">
                <Terminal className="h-4.5 w-4.5 text-blue-600" />
                <h2 className="text-xs font-bold uppercase tracking-wider text-slate-800 dark:text-slate-350">Live Terminal Logs</h2>
              </div>
              <button 
                onClick={() => { navigator.clipboard.writeText(log); setToast("Đã copy toàn bộ logs!"); }}
                className="text-[10px] text-slate-500 dark:text-slate-400 hover:text-slate-900 transition font-bold"
              >
                Copy
              </button>
            </div>
            <pre 
              ref={consoleEndRef}
              className="flex-1 p-5 text-[11px] leading-6 text-slate-800 dark:text-slate-200 overflow-y-auto font-mono bg-slate-950 dark:bg-[#020205] text-left"
            >
              {log || "Đang đợi tiến trình ghi nhận log..."}
            </pre>
          </div>

        </div>

      </main>
      
      {/* Toast Notification */}
      {toast && (
        <div className="fixed right-6 top-6 z-[80] flex max-w-sm items-center gap-3 rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 px-4.5 py-3 text-sm text-slate-900 dark:text-white shadow-lg backdrop-blur-xl animate-in fade-in slide-in-from-top-4">
          <Sparkles className="h-4.5 w-4.5 text-blue-600 animate-pulse" />
          <span className="flex-1 font-bold">{toast}</span>
          <button onClick={() => setToast(null)} className="text-slate-400 hover:text-slate-900 transition">✕</button>
        </div>
      )}
    </div>
  );
}

function getElapsed(startedAt: string, completedAt?: string) {
  const diff = new Date(completedAt || Date.now()).getTime() - new Date(startedAt).getTime();
  const mins = Math.max(0, Math.floor(diff / 60000));
  const secs = Math.max(0, Math.floor((diff % 60000) / 1000));
  if (mins < 60) return `${mins}m ${secs}s`;
  return `${Math.floor(mins / 60)}h ${mins % 60}m`;
}
