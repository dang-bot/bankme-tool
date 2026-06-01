"use client";

import { useMemo, useRef, useState } from "react";
import { ArrowLeft, ArrowRight, Clapperboard, Languages, Link2, Loader2, Mic, Music, Play, Send, Sparkles, Upload, Volume2, Wand2 } from "lucide-react";
import { VoiceSelect } from "@/components/VoiceSelect";
import { Stepper } from "@/components/Stepper";

type InputMode = "url" | "upload";
type VoiceOption = "auto" | "female" | "male";
type Step = 0 | 1 | 2 | 3;

const renderPresets = [
  { id: "tiktok", title: "TikTok/Reels 9:16", desc: "Crop dọc, subtitle lớn, tối ưu short-form", time: "Fast" },
  { id: "shorts", title: "YouTube Shorts", desc: "9:16, loudness chuẩn shorts", time: "Fast" },
  { id: "landscape", title: "YouTube 16:9", desc: "Giữ khung ngang, subtitle cinematic", time: "Normal" },
  { id: "original", title: "Original Ratio", desc: "Giữ nguyên tỷ lệ video gốc", time: "Normal" },
];

export default function NewVideoPage() {
  const [step, setStep] = useState<Step>(0);
  const [mode, setMode] = useState<InputMode>("url");
  const [url, setUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [voice, setVoice] = useState<VoiceOption>("auto");
  const [specificVoice, setSpecificVoice] = useState("vi-VN-HoaiMyNeural");
  const [translation, setTranslation] = useState("google");
  const [renderPreset, setRenderPreset] = useState("tiktok");
  const [subtitleStyle, setSubtitleStyle] = useState("bold");
  const [publishTarget, setPublishTarget] = useState("none");
  const [bgmVolume, setBgmVolume] = useState(0.15);
  const [voiceVolume, setVoiceVolume] = useState(1.6);
  const [isProcessing, setIsProcessing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const canContinue = step === 0 ? (mode === "url" ? url.trim().length > 5 : !!file) : true;
  const selectedRender = renderPresets.find((preset) => preset.id === renderPreset) || renderPresets[0];
  const estimate = useMemo(() => {
    const base = mode === "upload" && file ? Math.max(4, Math.round(file.size / 1024 / 1024 / 12)) : 8;
    const voiceFactor = voice === "auto" ? 4 : 2;
    return { minutes: base + voiceFactor, cost: translation === "gemini" ? "API Key" : "Free" };
  }, [file, mode, translation, voice]);

  const handleSubmit = async () => {
    setError(null);
    setIsProcessing(true);
    const formData = new FormData();
    if (mode === "url") formData.append("url", url.trim());
    else if (file) formData.append("video", file);
    formData.append("voice", voice === "auto" ? "auto" : specificVoice);
    formData.append("bgm_volume", bgmVolume.toString());
    formData.append("voice_volume", voiceVolume.toString());

    try {
      const res = await fetch("/api/process", { method: "POST", body: formData });
      const data = await res.json();
      if (!res.ok || !data.job_id) throw new Error(data.error || "Không tạo được job");
      window.location.href = `/job/${data.job_id}`;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Có lỗi khi tạo job");
      setIsProcessing(false);
    }
  };

  const handleDrop = (event: React.DragEvent) => {
    event.preventDefault();
    const droppedFile = event.dataTransfer.files[0];
    if (droppedFile && droppedFile.type.startsWith("video/")) {
      setFile(droppedFile);
      setMode("upload");
    }
  };

  return (
    <div className="space-y-8 pb-16 font-sans text-slate-800 dark:text-slate-100 bg-transparent text-left">
      {/* Hero Section */}
      <section className="relative overflow-hidden rounded-[20px] border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-8 shadow-[0_12px_30px_rgba(15,23,42,0.06)]">
        <div className="absolute right-12 top-6 h-40 w-40 rounded-full bg-blue-500/5 dark:bg-blue-600/10 blur-3xl animate-pulse" />
        <div className="flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between relative">
          <div className="text-left space-y-3 flex-1">
            <div className="inline-flex items-center gap-2 rounded-full border border-blue-200 dark:border-blue-500/20 bg-blue-50 dark:bg-blue-500/5 px-3.5 py-1.5 text-xs font-bold text-blue-750 dark:text-blue-400 uppercase tracking-widest font-sans">
              <Sparkles className="h-4 w-4 text-blue-600 dark:text-blue-400" />
              New Dub Studio
            </div>
            <h1 className="text-3xl font-extrabold tracking-tight text-slate-900 dark:text-white font-sans">Tạo quy trình lồng tiếng</h1>
            <p className="max-w-xl text-xs text-slate-500 dark:text-slate-400 leading-normal font-semibold">
              Dán liên kết URL hoặc tải lên tệp video cục bộ để khởi tạo toàn bộ quy trình AI dịch và lồng tiếng tự động.
            </p>
          </div>
          <div className="premium-card min-w-56 p-5 border border-slate-200 dark:border-zinc-800 text-left flex-shrink-0 bg-white dark:bg-zinc-900 shadow-sm">
            <p className="text-[10px] font-extrabold text-slate-400 dark:text-slate-500 uppercase tracking-widest block">Ước tính xử lý</p>
            <p className="mt-2 text-3.5xl font-black text-slate-950 dark:text-white font-sans">~{estimate.minutes} phút</p>
            <p className="text-[10px] text-blue-600 dark:text-blue-400 font-extrabold mt-1">Chi phí dịch: {estimate.cost}</p>
          </div>
        </div>
      </section>

      {/* Grid container */}
      <div className="grid gap-6 xl:grid-cols-[1fr_360px]">
        <main className="premium-card overflow-hidden border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 shadow-sm">
          
          {/* Stepper Inside Card */}
          <div className="border-b border-slate-200 dark:border-zinc-800 bg-slate-50/50 dark:bg-zinc-950/20">
            <Stepper
              steps={["Nguồn Video", "Dịch & Giọng Nói", "Style Video", "Review & Run"]}
              currentStep={step}
              onChangeStep={(stepIndex) => setStep(stepIndex as Step)}
            />
          </div>

          <div className="p-6">
            
            {/* Step 0: Input source */}
            {step === 0 && (
              <div className="space-y-6 text-left">
                {/* Segmented controls for URL and Upload */}
                <div className="p-1 rounded-2xl bg-slate-100 dark:bg-zinc-800/40 border border-slate-200 dark:border-zinc-800 flex gap-1 w-full max-w-sm">
                  <ModeButton active={mode === "url"} onClick={() => setMode("url")} icon={Link2} label="Paste Video URL" />
                  <ModeButton active={mode === "upload"} onClick={() => setMode("upload")} icon={Upload} label="Upload Local File" />
                </div>
                
                {mode === "url" ? (
                  <div className="space-y-3.5">
                    <label className="block text-xs font-bold text-slate-500 dark:text-slate-400 uppercase tracking-wider">Video URL Link</label>
                    <input 
                      id="new-job-url" 
                      type="url" 
                      value={url} 
                      onChange={(e) => setUrl(e.target.value)} 
                      placeholder="Dán liên kết TikTok, YouTube Shorts, Reels..." 
                      className="h-14 w-full rounded-2xl border border-slate-250 dark:border-zinc-800 bg-slate-50/50 dark:bg-zinc-950/30 px-4.5 text-xs text-slate-800 dark:text-white outline-none focus:border-blue-600 dark:focus:border-blue-500 transition duration-150 font-medium" 
                    />
                    <p className="text-[10px] text-slate-450 dark:text-slate-500 font-extrabold uppercase tracking-wide">Hỗ trợ tự động xoay vòng Proxy và tải đa nền tảng chất lượng cao qua yt-dlp.</p>
                  </div>
                ) : (
                  <div 
                    onDrop={handleDrop} 
                    onDragOver={(e) => { e.preventDefault(); setIsDragging(true); }} 
                    onDragLeave={() => setIsDragging(false)}
                    onClick={() => fileInputRef.current?.click()} 
                    className={`cursor-pointer rounded-[24px] border-2 border-dashed p-12 text-center transition-all duration-150 ${
                      isDragging 
                        ? "border-blue-500/50 bg-blue-500/5 dark:border-blue-500/50 dark:bg-blue-500/5 scale-[1.01]" 
                        : file 
                        ? "border-emerald-500/20 bg-emerald-500/5 text-slate-800 dark:text-white" 
                        : "border-slate-200 dark:border-zinc-800 bg-slate-50/20 dark:bg-zinc-950/15 hover:border-blue-500"
                    }`}
                  >
                    <input 
                      ref={fileInputRef} 
                      type="file" 
                      accept="video/*" 
                      className="hidden" 
                      onChange={(e) => setFile(e.target.files?.[0] || null)} 
                    />
                    {file ? (
                      <div className="space-y-2.5">
                        <div className="h-12 w-12 rounded-2xl bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-center mx-auto text-emerald-600 dark:text-emerald-400">
                          <Play className="h-5 w-5" />
                        </div>
                        <p className="text-xs font-extrabold text-slate-800 dark:text-white">{file.name}</p>
                        <p className="text-[10px] text-slate-450 dark:text-slate-500 font-extrabold uppercase">{(file.size / 1024 / 1024).toFixed(1)} MB · Sẵn sàng</p>
                      </div>
                    ) : (
                      <div className="space-y-2.5">
                        <div className="h-12 w-12 rounded-2xl bg-blue-500/10 border border-blue-500/20 flex items-center justify-center mx-auto text-blue-600">
                          <Upload className="h-5 w-5" />
                        </div>
                        <p className="text-xs font-extrabold text-slate-800 dark:text-white">Kéo thả tệp video của bạn vào đây</p>
                        <p className="text-[10px] text-slate-450 dark:text-slate-500 uppercase tracking-widest font-extrabold">Hoặc nhấp chuột để chọn (MP4, MOV, MKV, AVI)</p>
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}

            {/* Step 1: Voice & Translation */}
            {step === 1 && (
              <div className="space-y-6 text-left">
                <div>
                  <label className="mb-3 flex items-center gap-2 text-xs font-bold text-slate-500 dark:text-slate-400 uppercase tracking-wider"><Mic className="h-4 w-4" />Chế độ lồng tiếng (Voice Mode)</label>
                  <div className="grid gap-4 md:grid-cols-3">
                    {(["auto", "female", "male"] as VoiceOption[]).map((item) => (
                      <button 
                        key={item} 
                        onClick={() => setVoice(item)} 
                        className={`rounded-2xl border p-4.5 text-left transition-all duration-150 flex flex-col justify-between ${
                          voice === item 
                            ? "border-blue-600 dark:border-blue-500 bg-blue-500/[0.02] shadow-sm ring-1 ring-blue-500/25" 
                            : "border-slate-200 dark:border-zinc-800 bg-slate-50/20 dark:bg-zinc-950/15 hover:bg-slate-100"
                        }`}
                      >
                        <Wand2 className="mb-3 h-5 w-5 text-blue-600" />
                        <div>
                          <p className="text-xs font-extrabold capitalize text-slate-800 dark:text-white">{item === "auto" ? "Auto Diarize" : item === "female" ? "Giọng Nữ" : "Giọng Nam"}</p>
                          <p className="mt-1.5 text-[10px] text-slate-450 dark:text-slate-500 leading-relaxed font-semibold">{item === "auto" ? "Tách nhận diện đa giọng nói" : "Chọn giọng đơn cố định"}</p>
                        </div>
                      </button>
                    ))}
                  </div>
                  {voice !== "auto" && (
                    <div className="mt-4 animate-in fade-in slide-in-from-bottom-2">
                      <VoiceSelect value={specificVoice} onChange={setSpecificVoice} filterGender={voice === "female" ? "female" : "male"} />
                    </div>
                  )}
                </div>
                
                <div className="grid gap-5 md:grid-cols-2">
                  <Slider label="Âm lượng nhạc nền" icon={Music} value={bgmVolume} min={0} max={1} step={0.05} onChange={setBgmVolume} />
                  <Slider label="Âm lượng lồng tiếng" icon={Volume2} value={voiceVolume} min={0.5} max={3} step={0.1} onChange={setVoiceVolume} />
                </div>
                
                <label className="block">
                  <span className="mb-2 flex items-center gap-2 text-xs font-bold text-slate-550 dark:text-slate-400 uppercase tracking-wider"><Languages className="h-4.5 w-4.5 text-blue-600" />Công cụ dịch thuật (Translation Engine)</span>
                  <select 
                    value={translation} 
                    onChange={(e) => setTranslation(e.target.value)} 
                    className="h-12 w-full rounded-xl border border-slate-200 dark:border-zinc-800 bg-slate-50/50 dark:bg-zinc-950/30 px-4 text-xs font-bold text-slate-700 dark:text-slate-250 outline-none focus:border-blue-650"
                  >
                    <option value="google">Google Translate (Free)</option>
                    <option value="gemini">Gemini Advanced AI (Contextual)</option>
                    <option value="skip">Bỏ qua (Giữ nguyên phụ đề gốc hoặc không dịch)</option>
                  </select>
                </label>
              </div>
            )}

            {/* Step 2: Render Style */}
            {step === 2 && (
              <div className="space-y-6 text-left">
                <div>
                  <label className="mb-3 flex items-center gap-2 text-xs font-bold text-slate-500 dark:text-slate-400 uppercase tracking-wider"><Clapperboard className="h-4.5 w-4.5 text-blue-600" />Tỷ lệ xuất bản (Render Preset)</label>
                  <div className="grid gap-4 md:grid-cols-2">
                    {renderPresets.map((preset) => (
                      <button 
                        key={preset.id} 
                        onClick={() => setRenderPreset(preset.id)} 
                        className={`rounded-2xl border p-5 text-left transition-all duration-150 flex flex-col justify-between ${
                          renderPreset === preset.id 
                            ? "border-blue-600 dark:border-blue-500 bg-blue-500/[0.02] shadow-sm ring-1 ring-blue-500/25" 
                            : "border-slate-200 dark:border-zinc-800 bg-slate-50/20 dark:bg-zinc-950/15 hover:bg-slate-100"
                        }`}
                      >
                        <div>
                          <p className="text-xs font-extrabold text-slate-800 dark:text-white">{preset.title}</p>
                          <p className="mt-1.5 text-[10px] text-slate-450 dark:text-slate-500 leading-normal font-semibold">{preset.desc}</p>
                        </div>
                        <span className="mt-4 inline-block self-start rounded-full bg-slate-100 dark:bg-zinc-800 border border-slate-200 dark:border-zinc-700 px-2.5 py-0.5 text-[10px] font-extrabold text-slate-500 uppercase">
                          {preset.time === "Fast" ? "Xử lý Siêu nhanh" : "Xử lý Tiêu chuẩn"}
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
                
                <div className="grid gap-4 md:grid-cols-2">
                  <Select label="Phong cách Phụ đề" value={subtitleStyle} onChange={setSubtitleStyle} options={["bold", "cinematic", "minimal", "karaoke"]} />
                  <Select label="Mục tiêu Tự động Đăng" value={publishTarget} onChange={setPublishTarget} options={["none", "tiktok", "youtube", "facebook", "instagram"]} />
                </div>
              </div>
            )}

            {/* Step 3: Review & Run */}
            {step === 3 && (
              <div className="space-y-6 text-left">
                <div className="rounded-[24px] border border-blue-500/20 dark:border-blue-500/20 bg-blue-50 dark:bg-blue-500/5 p-6 space-y-3.5 relative overflow-hidden">
                  <div className="absolute right-0 top-0 h-16 w-16 bg-blue-500/10 blur-xl rounded-full pointer-events-none" />
                  <h3 className="text-xs font-extrabold text-blue-700 dark:text-blue-400 uppercase tracking-widest">Tổng quan quy trình tạo</h3>
                  <p className="text-xs text-slate-500 dark:text-slate-400 mt-2 font-semibold">Nguồn video: <span className="text-slate-850 dark:text-white font-extrabold">{mode === "url" ? url || "Chưa nhập URL" : file?.name || "Chưa chọn tệp"}</span></p>
                  <p className="text-xs text-slate-500 dark:text-slate-400 font-semibold">Giọng lồng tiếng: <span className="text-slate-850 dark:text-white font-extrabold">{voice === "auto" ? "Tách speakers đa giọng (Auto Diarize)" : specificVoice}</span></p>
                  <p className="text-xs text-slate-500 dark:text-slate-400 font-semibold">Công cụ dịch: <span className="text-slate-850 dark:text-white font-extrabold">{translation === "google" ? "Google Translate (Free)" : translation === "gemini" ? "Gemini Contextual AI" : "Bỏ qua"}</span></p>
                  <p className="text-xs text-slate-500 dark:text-slate-400 font-semibold">Cấu hình render: <span className="text-slate-850 dark:text-white font-extrabold">{selectedRender.title} · Sub {subtitleStyle}</span></p>
                </div>

                <div className="rounded-[24px] border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-950/20 p-6 space-y-3">
                  <h4 className="text-xs font-extrabold text-slate-700 dark:text-slate-350 uppercase tracking-wider">Ước tính hiệu năng & thời gian chạy</h4>
                  <div className="grid gap-4 grid-cols-2 pt-2">
                    <div className="p-3 bg-slate-50 dark:bg-zinc-900 border border-slate-150 rounded-xl">
                      <span className="text-[10px] text-slate-400 block uppercase font-bold">Thời gian render</span>
                      <span className="text-lg font-black text-slate-900 dark:text-white mt-1 block">~{estimate.minutes} phút</span>
                    </div>
                    <div className="p-3 bg-slate-50 dark:bg-zinc-900 border border-slate-150 rounded-xl">
                      <span className="text-[10px] text-slate-400 block uppercase font-bold">Chi phí phát sinh</span>
                      <span className="text-lg font-black text-slate-900 dark:text-white mt-1 block">{estimate.cost}</span>
                    </div>
                  </div>
                </div>
              </div>
            )}

            {error && (
              <div className="mt-5 rounded-xl border border-rose-500/25 bg-rose-500/10 p-4 text-xs font-bold text-rose-600 dark:text-rose-400 flex items-center gap-2">
                <Sparkles className="h-4.5 w-4.5 animate-spin" />
                {error}
              </div>
            )}

            {/* Bottom Actions */}
            <div className="mt-8 flex items-center justify-between border-t border-slate-200 dark:border-zinc-800 pt-6">
              <button 
                onClick={() => setStep(Math.max(0, step - 1) as Step)} 
                disabled={step === 0} 
                className="inline-flex h-11 items-center gap-2 rounded-xl bg-white dark:bg-zinc-800 border border-slate-200 dark:border-zinc-700 px-4.5 text-xs font-bold text-slate-650 dark:text-slate-350 hover:bg-slate-50 dark:hover:bg-zinc-700 hover:text-slate-900 dark:hover:text-white transition disabled:opacity-40 shadow-sm"
              >
                <ArrowLeft className="h-4 w-4" /> Quay lại
              </button>
              
              {step < 3 ? (
                <button 
                  onClick={() => canContinue ? setStep((step + 1) as Step) : setError("Bạn cần cấu hình nguồn video hợp lệ trước khi tiếp tục.")} 
                  className="inline-flex h-11 items-center gap-2 rounded-xl bg-blue-600 text-white px-5 text-xs font-bold hover:bg-blue-700 transition shadow-sm"
                >
                  Tiếp tục <ArrowRight className="h-4 w-4" />
                </button>
              ) : (
                <button 
                  onClick={handleSubmit} 
                  disabled={isProcessing || !canContinue} 
                  className="inline-flex h-11 items-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 via-violet-600 to-cyan-500 px-6 text-xs font-extrabold text-white shadow-sm hover:brightness-110 hover:-translate-y-[1px] active:scale-[0.98] transition disabled:opacity-50"
                >
                  {isProcessing ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
                  Bắt đầu tạo video
                </button>
              )}
            </div>
            
          </div>
        </main>

        {/* Sidebar Info column */}
        <aside className="space-y-6 text-left">
          
          <div className="premium-card p-6 border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 shadow-sm">
            <h2 className="text-xs font-extrabold uppercase tracking-widest text-slate-800 dark:text-slate-300 flex items-center gap-2">
              <Sparkles className="h-4.5 w-4.5 text-blue-600 dark:text-blue-400" />
              Sơ đồ xử lý tự động
            </h2>
            <p className="mt-2 text-[10px] text-slate-450 dark:text-slate-500 leading-normal font-bold">AI Creator sẽ tự động chạy qua các module khép kín:</p>
            <div className="mt-5 space-y-3">
              {["Download & Cache", "Audio Voice Separation", "STT Whisper Transcription", "Semantic Translation", "TTS Multi-Voice Cloning", "FFmpeg Final Composite"].map((item, index) => (
                <div key={item} className="flex items-center gap-3.5 rounded-xl bg-slate-50/50 dark:bg-zinc-950/20 border border-slate-200 dark:border-zinc-800 p-3.5 shadow-sm">
                  <span className="flex h-6 w-6 items-center justify-center rounded-lg bg-blue-500/10 text-[10px] font-extrabold text-blue-600 dark:text-blue-400 border border-blue-500/20">
                    {index + 1}
                  </span>
                  <span className="text-[11px] font-bold text-slate-650 dark:text-slate-300">{item}</span>
                </div>
              ))}
            </div>
          </div>
          
          <div className="premium-card p-6 border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 shadow-sm">
            <h2 className="text-xs font-extrabold uppercase tracking-widest text-slate-850 dark:text-slate-300">
              Preset Đã chọn
            </h2>
            <p className="mt-2 text-[10px] leading-relaxed text-slate-450 dark:text-slate-500 font-bold">{selectedRender.desc}</p>
            <div className="mt-4 rounded-xl bg-slate-50/50 dark:bg-zinc-950/20 border border-slate-200 dark:border-zinc-800 p-4 text-[10px] text-slate-600 dark:text-slate-300 font-extrabold space-y-2">
              <div className="flex justify-between">
                <span>Phong cách sub:</span>
                <span className="text-blue-600 dark:text-blue-400 font-mono capitalize">{subtitleStyle}</span>
              </div>
              <div className="flex justify-between">
                <span>Đăng tự động:</span>
                <span className="text-blue-600 dark:text-blue-400 font-mono capitalize">{publishTarget === "none" ? "Không đăng" : publishTarget}</span>
              </div>
            </div>
          </div>
          
        </aside>
      </div>
    </div>
  );
}

function ModeButton({ active, onClick, icon: Icon, label }: { active: boolean; onClick: () => void; icon: typeof Link2; label: string }) {
  return (
    <button 
      onClick={onClick} 
      className={`flex-1 inline-flex items-center justify-center gap-2 rounded-xl py-2 px-3 text-xs font-bold transition duration-150 shadow-sm border ${
        active 
          ? "border-white dark:border-zinc-700 bg-white dark:bg-zinc-800 text-slate-900 dark:text-white" 
          : "border-transparent text-slate-500 dark:text-slate-400 hover:text-slate-850 dark:hover:text-white"
      }`}
    >
      <Icon className="h-4 w-4" />
      {label}
    </button>
  );
}

function Slider({ label, icon: Icon, value, min, max, step, onChange }: { label: string; icon: typeof Music; value: number; min: number; max: number; step: number; onChange: (value: number) => void }) {
  return (
    <label className="block text-left">
      <span className="mb-2 flex items-center gap-2 text-xs font-bold text-slate-500 dark:text-slate-400 uppercase tracking-wider">
        <Icon className="h-4.5 w-4.5 text-blue-600 animate-pulse" />
        {label}: <span className="text-blue-650 dark:text-blue-400 font-mono font-bold">{value.toFixed(2)}x</span>
      </span>
      <input 
        type="range" 
        min={min} 
        max={max} 
        step={step} 
        value={value} 
        onChange={(e) => onChange(parseFloat(e.target.value))} 
        className="w-full accent-blue-600 cursor-pointer" 
      />
    </label>
  );
}

function Select({ label, value, onChange, options }: { label: string; value: string; onChange: (value: string) => void; options: string[] }) {
  return (
    <label className="block text-left">
      <span className="mb-2 block text-xs font-bold text-slate-550 dark:text-slate-400 uppercase tracking-wider">{label}</span>
      <select 
        value={value} 
        onChange={(e) => onChange(e.target.value)} 
        className="h-12 w-full rounded-xl border border-slate-200 dark:border-zinc-800 bg-slate-50/50 dark:bg-zinc-950/30 px-4 text-xs font-bold capitalize text-slate-700 dark:text-slate-250 outline-none focus:border-blue-600"
      >
        {options.map((option) => (
          <option key={option} value={option}>{option}</option>
        ))}
      </select>
    </label>
  );
}
