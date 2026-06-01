"use client";

import { useEffect, useMemo, useState } from "react";
import { 
  AlertTriangle, 
  CheckCircle2, 
  FolderCog, 
  KeyRound, 
  Loader2, 
  Save, 
  Settings2, 
  ShieldCheck, 
  Sliders, 
  XCircle,
  Sparkles
} from "lucide-react";
import { VoiceSelect } from "@/components/VoiceSelect";

interface HealthItem {
  key: string;
  label: string;
  path: string;
  required: boolean;
  status: "ok" | "warning" | "missing";
}

interface HealthResponse {
  root: string;
  ok: boolean;
  score: number;
  items: HealthItem[];
}

type Tab = "pipeline" | "keys" | "output" | "health";

export default function SettingsPage() {
  const [defaultVoice, setDefaultVoice] = useState("vi-VN-HoaiMyNeural");
  const [tab, setTab] = useState<Tab>("pipeline");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    fetch("/api/health")
      .then((res) => res.json())
      .then(setHealth)
      .catch((err) => console.error("Error checking health:", err));
  }, []);

  const tabs = [
    { id: "pipeline" as const, label: "Mặc định Pipeline", icon: Sliders },
    { id: "keys" as const, label: "Khóa API Credentials", icon: KeyRound },
    { id: "output" as const, label: "Kết xuất & Render", icon: FolderCog },
    { id: "health" as const, label: "Sức mạnh Hệ thống", icon: ShieldCheck },
  ];

  const healthSummary = useMemo(() => {
    if (!health) return { ok: 0, warning: 0, missing: 0 };
    return {
      ok: health.items.filter((item) => item.status === "ok").length,
      warning: health.items.filter((item) => item.status === "warning").length,
      missing: health.items.filter((item) => item.status === "missing").length,
    };
  }, [health]);

  const saveSettings = () => {
    localStorage.setItem("bankme.defaultVoice", defaultVoice);
    setSaved(true);
    setTimeout(() => setSaved(false), 2000);
  };

  return (
    <div className="space-y-7 pb-16 font-sans text-slate-800 dark:text-slate-100 bg-transparent text-left animate-in fade-in duration-300">
      {/* Header Section */}
      <section className="premium-card p-8 bg-white dark:bg-zinc-900 border border-slate-200 dark:border-zinc-800 shadow-[0_12px_30px_rgba(15,23,42,0.06)] relative overflow-hidden">
        <div className="absolute right-12 top-6 h-40 w-40 rounded-full bg-gradient-to-tr from-blue-500/10 via-violet-500/5 to-cyan-500/5 blur-3xl" />
        <div className="flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between relative">
          <div className="text-left space-y-3">
            <div className="inline-flex items-center gap-2 rounded-full border border-blue-200 dark:border-blue-500/20 bg-blue-50 dark:bg-blue-500/10 px-3.5 py-1.5 text-xs font-bold text-blue-700 dark:text-blue-400 uppercase tracking-widest">
              <Settings2 className="h-4 w-4 text-blue-600" />
              Studio Configurations
            </div>
            <h1 className="text-3xl font-black tracking-tight text-slate-900 dark:text-white font-sans">
              Thiết lập Hệ thống
            </h1>
            <p className="max-w-2xl text-sm text-slate-600 dark:text-slate-350 leading-relaxed font-medium">
              Cấu hình pipeline tự động, API key dịch thuật, tham số kết xuất FFmpeg và theo dõi trạng thái môi trường máy chủ của bạn.
            </p>
          </div>
          
          <div className="premium-card p-5 min-w-48 text-left border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 shadow-md flex-shrink-0">
            <span className="text-[10px] font-black uppercase tracking-widest text-slate-500 dark:text-slate-450 block">Health Score</span>
            <span className="mt-2 text-3.5xl font-black text-slate-900 dark:text-white block font-sans tracking-tight">
              {health?.score ?? "--"}%
            </span>
            <span className="text-[9px] text-blue-650 dark:text-blue-400 font-extrabold block mt-1.5 uppercase tracking-wider">Hệ thống sẵn sàng</span>
          </div>
        </div>
      </section>

      {/* 2-Column Settings Layout */}
      <div className="grid gap-6 xl:grid-cols-[280px_1fr]">
        
        {/* Left Column Tabs List */}
        <aside className="premium-card bg-white dark:bg-zinc-900 border border-slate-200 dark:border-zinc-800 h-fit p-4 space-y-1 shadow-md flex-shrink-0">
          <p className="px-3.5 py-2 text-[10px] font-black uppercase tracking-widest text-slate-500 dark:text-slate-450 block">Danh mục cài đặt</p>
          {tabs.map((item) => {
            const isActive = tab === item.id;
            return (
              <button 
                key={item.id} 
                onClick={() => setTab(item.id)} 
                className={`flex w-full items-center gap-3 rounded-xl px-4 py-3 text-left text-xs font-bold transition duration-200 relative cursor-pointer ${
                  isActive 
                    ? "bg-blue-50 dark:bg-blue-950/30 text-blue-750 dark:text-blue-400 border border-blue-200 dark:border-blue-900/50 shadow-sm" 
                    : "text-slate-650 dark:text-slate-400 border border-transparent hover:bg-slate-50 dark:hover:bg-zinc-850 hover:text-slate-900 dark:hover:text-white"
                }`}
              >
                <item.icon className="h-4.5 w-4.5 text-slate-500 dark:text-slate-450" />
                {item.label}
              </button>
            );
          })}
        </aside>

        {/* Right Column Content Panel */}
        <main className="space-y-6">
          {tab === "pipeline" && (
            <Panel title="Tham số Pipeline Mặc định" subtitle="Các cài đặt tự động áp dụng khi khởi tạo video dubbing mới.">
              <div className="space-y-6">
                <div>
                  <label className="mb-2 block text-xs font-bold text-slate-700 dark:text-slate-350 uppercase tracking-wider">Giọng Nói Lồng Tiếng Mặc Định</label>
                  <VoiceSelect value={defaultVoice} onChange={setDefaultVoice} />
                </div>
                <div className="grid gap-4 md:grid-cols-2">
                  <SelectField label="Engine Dịch Thuật" options={["Google Translate (Miễn phí)", "Gemini AI (Khuyên dùng)", "9Router Translation API"]} />
                  <SelectField label="Workflow Hậu Kỳ" options={["Lồng tiếng đầy đủ (Full dubbing)", "Chỉ tải video gốc (Download only)", "Chỉ làm phụ đề (Subtitle only)", "Chỉ render âm thanh (Audio mix)"]} />
                </div>
                <div className="grid gap-4 md:grid-cols-3">
                  <NumberField label="Âm Lượng Nhạc Nền (BGM)" value="0.15" />
                  <NumberField label="Âm Lượng Lồng Tiếng (Voice)" value="1.6" />
                  <NumberField label="Max Concurrency Jobs" value="1" />
                </div>
              </div>
            </Panel>
          )}

          {tab === "keys" && (
            <Panel title="API Credentials & Secrets" subtitle="Cung cấp API Key để chạy các module dịch thuật thông minh và giọng nói nhân bản AI.">
              <div className="space-y-5">
                <SecretField label="Gemini API Key" placeholder="AIzaSy..." />
                <SecretField label="9Router API Key" placeholder="sk-..." />
                <SecretField label="ElevenLabs API Key" placeholder="eleven_..." />
                
                <div className="rounded-2xl border border-amber-250 bg-amber-50 dark:bg-amber-950/20 dark:border-amber-900/50 p-4.5 text-xs text-amber-800 dark:text-amber-400 font-semibold flex items-start gap-3">
                  <AlertTriangle className="h-5 w-5 text-amber-600 flex-shrink-0" />
                  <div>
                    <span className="font-black uppercase tracking-wide block mb-1">Cảnh báo an toàn dữ liệu</span>
                    Các API Key được lưu trực tiếp vào file cấu hình môi trường `.env` của hệ thống. Vui lòng không chia sẻ màn hình này để bảo vệ quyền riêng tư của tài khoản.
                  </div>
                </div>
              </div>
            </Panel>
          )}

          {tab === "output" && (
            <Panel title="Kết xuất & Định dạng Video" subtitle="Cấu hình đường dẫn lưu trữ, quy tắc đặt tên và chất lượng nén render.">
              <div className="space-y-5">
                <TextField label="Thư Mục Kết Xuất Cục Bộ" value="data/output" mono />
                <TextField label="Mẫu Đặt Tên File Video" value="{video_id}_FINAL.mp4" mono />
                <div className="grid gap-4 md:grid-cols-3">
                  <SelectField label="Tỷ Lệ Aspect Ratio Mặc Định" options={["TikTok/Reels 9:16 (Mọc đứng)", "YouTube Shorts 9:16", "YouTube Landscape 16:9", "Original Ratio (Giữ nguyên gốc)"]} />
                  <NumberField label="CRF Quality (Càng thấp chất lượng càng nét)" value="20" />
                  <NumberField label="Tỷ Lệ Auto Ducking BGM" value="0.35" />
                </div>
              </div>
            </Panel>
          )}

          {tab === "health" && (
            <Panel title="Sức mạnh và Môi trường Hệ thống" subtitle="Kiểm tra tính sẵn sàng của các thư viện hệ thống (FFmpeg, Whisper, Piper, Demucs).">
              {health ? (
                <div className="space-y-6">
                  <div className="grid gap-4 md:grid-cols-3">
                    <HealthMetric label="Hệ thống ổn định (OK)" value={healthSummary.ok} tone="ok" />
                    <HealthMetric label="Cảnh báo (Warning)" value={healthSummary.warning} tone="warning" />
                    <HealthMetric label="Lỗi / Thiếu (Missing)" value={healthSummary.missing} tone="missing" />
                  </div>
                  <div className="overflow-hidden rounded-2xl border border-slate-200 dark:border-zinc-800 bg-slate-50/50 dark:bg-zinc-950/20 divide-y divide-slate-150 dark:divide-zinc-850">
                    {health.items.map((item) => (
                      <div key={item.key} className="flex flex-col gap-3.5 p-4.5 md:flex-row md:items-center md:justify-between text-left">
                        <div className="flex items-center gap-3.5 min-w-0">
                          {item.status === "ok" ? (
                            <CheckCircle2 className="h-5 w-5 text-emerald-500 flex-shrink-0" />
                          ) : item.status === "missing" ? (
                            <XCircle className="h-5 w-5 text-rose-500 flex-shrink-0" />
                          ) : (
                            <AlertTriangle className="h-5 w-5 text-amber-500 flex-shrink-0" />
                          )}
                          <div className="min-w-0">
                            <p className="font-black text-slate-900 dark:text-white text-xs">{item.label}</p>
                            <p className="font-mono text-[9.5px] text-slate-500 dark:text-slate-450 truncate mt-1">{item.path}</p>
                          </div>
                        </div>
                        <span className={`rounded-full px-3 py-1 text-[10px] font-black uppercase tracking-wide border self-start md:self-auto ${
                          item.status === "ok" ? "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/10 dark:text-emerald-400 dark:border-emerald-500/20" :
                          item.status === "missing" ? "bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-500/10 dark:text-rose-400 dark:border-rose-500/20" :
                          "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-500/10 dark:text-amber-400 dark:border-amber-500/20"
                        }`}>
                          {item.status}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="flex items-center gap-3 text-slate-400 py-12 justify-center">
                  <Loader2 className="h-6 w-6 animate-spin text-blue-600" />
                  <span className="text-xs font-bold">Đang kiểm tra yêu cầu môi trường...</span>
                </div>
              )}
            </Panel>
          )}

          {/* Action Save Button */}
          <button 
            onClick={saveSettings} 
            className="flex w-full items-center justify-center gap-2 rounded-2xl bg-gradient-to-r from-blue-600 via-violet-600 to-cyan-500 py-4 text-xs font-black text-white shadow-md hover:brightness-110 hover:-translate-y-[1.5px] active:scale-[0.98] transition-all duration-200 cursor-pointer"
          >
            <Save className="h-4.5 w-4.5" />
            {saved ? "Cấu hình đã được áp dụng thành công!" : "Lưu Cài Đặt Hệ Thống"}
          </button>
        </main>
      </div>

      {/* Floating Sparkles Toast if saved */}
      {saved && (
        <div className="fixed right-6 top-6 z-[100] flex max-w-sm items-center gap-3 rounded-2xl border border-slate-200 dark:border-zinc-850 bg-white dark:bg-zinc-900 px-5 py-3.5 text-xs text-slate-900 dark:text-white shadow-xl backdrop-blur-xl animate-in fade-in slide-in-from-top-4 font-bold">
          <Sparkles className="h-4.5 w-4.5 text-blue-650 animate-pulse" />
          <span className="flex-1">Đã lưu trữ cài đặt Studio cục bộ.</span>
        </div>
      )}
    </div>
  );
}

function Panel({ title, subtitle, children }: { title: string; subtitle: string; children: React.ReactNode }) {
  return (
    <section className="premium-card p-6.5 bg-white dark:bg-zinc-900 border border-slate-200 dark:border-zinc-800 shadow-[0_12px_30px_rgba(15,23,42,0.06)] text-left">
      <h2 className="text-base font-black text-slate-900 dark:text-white leading-none font-sans uppercase tracking-wide">{title}</h2>
      <p className="mt-2.5 text-xs text-slate-500 dark:text-slate-450 font-semibold">{subtitle}</p>
      <div className="mt-6">{children}</div>
    </section>
  );
}

function TextField({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <label className="block text-left">
      <span className="mb-2 block text-xs font-bold text-slate-700 dark:text-slate-350 uppercase tracking-wider">{label}</span>
      <input 
        defaultValue={value} 
        className={`h-11 w-full rounded-xl border border-slate-250 dark:border-zinc-800 bg-white dark:bg-zinc-950/20 px-4 text-xs outline-none focus:border-blue-600 transition font-semibold text-slate-800 dark:text-slate-100 ${mono ? "font-mono text-[10.5px]" : ""}`} 
      />
    </label>
  );
}

function SecretField({ label, placeholder }: { label: string; placeholder: string }) {
  return (
    <label className="block text-left">
      <span className="mb-2 block text-xs font-bold text-slate-700 dark:text-slate-350 uppercase tracking-wider">{label}</span>
      <input 
        type="password" 
        placeholder={placeholder} 
        className="h-11 w-full rounded-xl border border-slate-250 dark:border-zinc-800 bg-white dark:bg-zinc-950/20 px-4 text-xs outline-none focus:border-blue-600 transition text-slate-800 dark:text-slate-100 font-semibold" 
      />
    </label>
  );
}

function SelectField({ label, options }: { label: string; options: string[] }) {
  return (
    <label className="block text-left">
      <span className="mb-2 block text-xs font-bold text-slate-700 dark:text-slate-350 uppercase tracking-wider">{label}</span>
      <select className="h-11 w-full rounded-xl border border-slate-250 dark:border-zinc-800 bg-white dark:bg-zinc-950/20 px-4 text-xs font-bold text-slate-700 dark:text-slate-200 outline-none focus:border-blue-600">
        {options.map((option) => (
          <option key={option}>{option}</option>
        ))}
      </select>
    </label>
  );
}

function NumberField({ label, value }: { label: string; value: string }) {
  return (
    <label className="block text-left">
      <span className="mb-2 block text-xs font-bold text-slate-700 dark:text-slate-350 uppercase tracking-wider">{label}</span>
      <input 
        type="number" 
        step="any"
        defaultValue={value} 
        className="h-11 w-full rounded-xl border border-slate-250 dark:border-zinc-800 bg-white dark:bg-zinc-950/20 px-4 text-xs outline-none focus:border-blue-600 font-black text-slate-800 dark:text-slate-100" 
      />
    </label>
  );
}

function HealthMetric({ label, value, tone }: { label: string; value: number; tone: "ok" | "warning" | "missing" }) {
  const color = tone === "ok" ? "text-emerald-600 dark:text-emerald-400" : tone === "warning" ? "text-amber-500 dark:text-amber-400" : "text-rose-600 dark:text-rose-400";
  return (
    <div className="premium-card p-5 border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-950/20 shadow-sm text-left">
      <p className="text-[9.5px] font-black uppercase tracking-widest text-slate-500 dark:text-slate-450">{label}</p>
      <p className={`mt-2 text-3xl font-black ${color} font-sans leading-none tracking-tight`}>{value}</p>
    </div>
  );
}
