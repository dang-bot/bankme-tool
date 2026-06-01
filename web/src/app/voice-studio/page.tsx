"use client";

import { useEffect, useMemo, useState } from "react";
import { Loader2, Mic2, Play, SlidersHorizontal, Star, Wand2, Sparkles, Pause } from "lucide-react";
import { VoiceCard, VoicePreset } from "@/components/VoiceCard";

export default function VoiceStudioPage() {
  const [voices, setVoices] = useState<VoicePreset[]>([]);
  const [selected, setSelected] = useState("auto");
  const [text, setText] = useState("Xin chào mọi người, đây là bản test giọng lồng tiếng cho video mới.");
  const [emotion, setEmotion] = useState("Energetic");
  const [speed, setSpeed] = useState(1.05);
  const [pitch, setPitch] = useState(0);
  const [favorites, setFavorites] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [isPlaying, setIsPlaying] = useState(false);
  const [playingVoiceId, setPlayingVoiceId] = useState<string | null>(null);
  const [currentAudio, setCurrentAudio] = useState<HTMLAudioElement | null>(null);

  useEffect(() => {
    fetch("/api/voices")
      .then((res) => res.json())
      .then((data) => setVoices(data.voices || []))
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  const current = useMemo(() => voices.find((voice) => voice.id === selected) || voices[0], [selected, voices]);

  const toggleFavorite = (id: string) => {
    setFavorites((items) => items.includes(id) ? items.filter((item) => item !== id) : [...items, id]);
  };

  const handlePlayVoice = (voiceId: string) => {
    // If already playing this voice, pause it
    if (playingVoiceId === voiceId) {
      if (currentAudio) {
        currentAudio.pause();
      }
      setPlayingVoiceId(null);
      setIsPlaying(false);
      return;
    }

    // Stop previous audio if any
    if (currentAudio) {
      currentAudio.pause();
    }

    const targetVoice = voices.find((v) => v.id === voiceId) || current;
    const gender = targetVoice?.gender || "female";
    
    const audioUrl = `/api/voices/preview?gender=${gender}&voice=${voiceId}&text=${encodeURIComponent(text)}&pitch=${pitch}&rate=${speed}&t=${Date.now()}`;
    
    setPlayingVoiceId(voiceId);
    setIsPlaying(true);
    
    const audio = new Audio(audioUrl);
    setCurrentAudio(audio);
    
    audio.play().catch((err) => {
      console.error("Audio playback error:", err);
      setPlayingVoiceId(null);
      setIsPlaying(false);
    });

    audio.onended = () => {
      setPlayingVoiceId(null);
      setIsPlaying(false);
    };
  };

  const handlePreviewVoice = () => {
    handlePlayVoice(selected);
  };

  const getEngineBadge = (id: string) => {
    const idLower = id.toLowerCase();
    if (idLower.includes("piper")) {
      return { label: "Piper local", class: "bg-purple-500/10 text-purple-650 dark:text-purple-400 border-purple-500/20" };
    }
    if (idLower.includes("xtts")) {
      return { label: "XTTSv2 clone", class: "bg-pink-500/10 text-pink-600 dark:text-pink-300 border-pink-500/20" };
    }
    return { label: "Edge-TTS neural", class: "bg-blue-500/10 text-blue-650 dark:text-blue-400 border-blue-500/20" };
  };

  if (loading) {
    return (
      <div className="flex h-96 items-center justify-center bg-transparent">
        <div className="text-center space-y-4">
          <Loader2 className="mx-auto h-10 w-10 animate-spin text-blue-600" />
          <p className="text-xs font-extrabold text-slate-500 uppercase tracking-widest">Đang tải danh sách giọng nói...</p>
        </div>
      </div>
    );
  }

  const isCurrentVoicePlaying = playingVoiceId === selected && isPlaying;

  return (
    <div className="space-y-7 pb-16 font-sans text-slate-800 dark:text-slate-100 bg-transparent text-left">
      {/* Voice Studio Hero Section */}
      <section className="relative overflow-hidden rounded-[24px] border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-8 shadow-sm">
        <div className="absolute right-12 top-6 h-40 w-40 rounded-full bg-blue-500/5 dark:bg-blue-600/10 blur-3xl" />
        <div className="flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between relative">
          <div className="text-left space-y-3">
            <div className="inline-flex items-center gap-2 rounded-full border border-blue-200 dark:border-blue-500/20 bg-blue-50 dark:bg-blue-500/5 px-3.5 py-1.5 text-xs font-bold text-blue-750 dark:text-blue-400 uppercase tracking-widest">
              <Mic2 className="h-4 w-4 animate-pulse text-blue-600" />
              Voice Synthesis Lab
            </div>
            <h1 className="text-3xl font-extrabold tracking-tight text-slate-900 dark:text-white font-sans">
              Tinh chỉnh giọng nói Việt
            </h1>
            <p className="max-w-2xl text-xs text-slate-505 dark:text-slate-400 leading-normal font-semibold">
              Chọn preset giọng AI tối ưu ngữ cảnh, cấu hình tốc độ phát và nghe thử trực quan trước khi xuất bản video lồng tiếng.
            </p>
          </div>
          
          <div className="premium-card p-5 min-w-56 text-left border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 shadow-sm flex-shrink-0">
            <span className="text-[10px] font-extrabold uppercase tracking-widest text-slate-400 dark:text-slate-500 block">Độ phân giải chất lượng</span>
            <span className="mt-2 text-3.5xl font-black text-slate-900 dark:text-white block font-sans">{current?.quality || 96}%</span>
            <span className="text-[9px] text-blue-600 dark:text-blue-400 font-extrabold block mt-1 uppercase">High-Fidelity 24kHz Audio Out</span>
          </div>
        </div>
      </section>

      {/* Main Studio Workbench Grid */}
      <div className="grid gap-6 xl:grid-cols-[1fr_380px]">
        
        {/* Preset Cards Grid Column */}
        <section className="grid gap-5 md:grid-cols-2 xl:grid-cols-3 text-left self-start">
          {voices.map((voice) => (
            <VoiceCard
              key={voice.id}
              voice={voice}
              isSelected={selected === voice.id}
              isFavorite={favorites.includes(voice.id)}
              isPlaying={playingVoiceId === voice.id}
              onSelect={() => setSelected(voice.id)}
              onPlayToggle={() => handlePlayVoice(voice.id)}
              onFavoriteToggle={() => toggleFavorite(voice.id)}
              getEngineBadge={getEngineBadge}
            />
          ))}
        </section>

        {/* Right side bench controls */}
        <aside className="space-y-6 text-left">
          
          {/* Test Bench widget */}
          <div className="premium-card p-6 border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 shadow-sm space-y-4">
            <h2 className="flex items-center gap-2 text-xs font-bold text-slate-700 dark:text-slate-350 uppercase tracking-wider border-b border-slate-100 dark:border-zinc-800/60 pb-3">
              <Wand2 className="h-4.5 w-4.5 text-blue-600" />
              Bàn test giọng nói
            </h2>
            <textarea 
              value={text} 
              onChange={(e) => setText(e.target.value)} 
              className="w-full min-h-28 rounded-2xl border border-slate-200 dark:border-zinc-850 bg-slate-50/50 dark:bg-zinc-950/20 p-4 text-xs text-slate-800 dark:text-slate-200 outline-none focus:border-blue-600 transition font-medium" 
            />
            
            {/* Live Waveform analyzer mockup */}
            <div className="rounded-2xl border border-slate-250 dark:border-zinc-800 bg-slate-50/50 dark:bg-zinc-950/25 p-4 flex flex-col items-center justify-center gap-3">
              <span className="text-[9px] font-extrabold text-slate-450 dark:text-slate-550 uppercase tracking-widest">Live Waveform Analyzer</span>
              <div className="h-10 flex items-end justify-center gap-1.5 w-full px-2">
                {[...Array(16)].map((_, i) => {
                  const animDur = 0.5 + Math.random() * 0.8;
                  const height = 15 + Math.random() * 25;
                  return (
                    <div 
                      key={i} 
                      className={`w-1.5 rounded-full bg-gradient-to-t from-blue-600 to-purple-650 transition-all duration-300`} 
                      style={{ 
                        height: isPlaying ? `${height}px` : '4px',
                        animationName: isPlaying ? 'glow-pulse' : 'none',
                        animationDuration: isPlaying ? `${animDur}s` : '0s',
                        animationIterationCount: isPlaying ? 'infinite' : '0',
                        animationDirection: isPlaying ? 'alternate' : 'normal',
                        animationTimingFunction: isPlaying ? 'ease-in-out' : 'ease',
                        animationDelay: `${i * 0.05}s`
                      }} 
                    />
                  );
                })}
              </div>
              <span className="text-[9px] text-blue-650 dark:text-blue-400 font-extrabold uppercase tracking-widest">
                {isPlaying ? "Generating voice stream..." : "System Idle · Ready to preview"}
              </span>
            </div>

            <div className="flex flex-col gap-2">
              <button 
                onClick={handlePreviewVoice}
                className="inline-flex w-full h-11 items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 via-violet-600 to-cyan-500 text-xs font-extrabold text-white shadow-sm hover:brightness-110 hover:-translate-y-[1px] active:scale-[0.98] transition duration-150"
              >
                {isCurrentVoicePlaying ? <Pause className="h-4.5 w-4.5 text-white" /> : <Play className="h-4.5 w-4.5 text-white" />}
                {isCurrentVoicePlaying ? "Tạm dừng" : "Nghe thử giọng này"}
              </button>
              
              <button 
                onClick={() => alert(`Đã chọn giọng lồng tiếng: ${current?.name}`)}
                className="inline-flex w-full h-11 items-center justify-center gap-2 rounded-xl bg-white dark:bg-zinc-800 border border-slate-200 dark:border-zinc-700 text-xs font-bold text-slate-700 dark:text-slate-250 hover:bg-slate-50 dark:hover:bg-zinc-755 transition shadow-sm"
              >
                Chọn giọng lồng tiếng này
              </button>
            </div>
          </div>

          {/* Controls slider widget */}
          <div className="premium-card p-6 border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 shadow-sm space-y-4">
            <h2 className="flex items-center gap-2 text-xs font-bold text-slate-700 dark:text-slate-350 uppercase tracking-wider border-b border-slate-100 dark:border-zinc-800/60 pb-3">
              <SlidersHorizontal className="h-4.5 w-4.5 text-blue-600" />
              Tinh chỉnh thông số
            </h2>
            
            <div className="space-y-5 pt-2">
              <Control label="Tốc độ giọng nói (Speed)" value={speed} min={0.7} max={1.5} step={0.05} onChange={setSpeed} />
              <Control label="Cao độ âm thanh (Pitch)" value={pitch} min={-6} max={6} step={1} onChange={setPitch} />
              
              <label className="block text-left">
                <span className="mb-2 block text-xs font-bold text-slate-500 dark:text-slate-400">Trạng thái biểu cảm</span>
                <select 
                  value={emotion} 
                  onChange={(e) => setEmotion(e.target.value)} 
                  className="h-12 w-full rounded-xl border border-slate-200 dark:border-zinc-800 bg-slate-50/50 dark:bg-zinc-950/20 px-4 text-xs font-bold text-slate-700 dark:text-slate-250 outline-none focus:border-blue-600"
                >
                  <option value="Energetic">Energetic (Năng động)</option>
                  <option value="Calm">Calm (Bình tĩnh)</option>
                  <option value="Dramatic">Dramatic (Kịch tính)</option>
                  <option value="Documentary">Documentary (Kể chuyện/Phim tài liệu)</option>
                </select>
              </label>
            </div>
          </div>

          {/* Recommendations panel */}
          <div className="premium-card p-5 border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 flex gap-3.5 items-start shadow-sm">
            <div className="rounded-xl bg-amber-500/10 border border-amber-500/20 p-2.5 text-amber-600 flex-shrink-0">
              <Star className="h-4.5 w-4.5 animate-pulse" />
            </div>
            <div>
              <h4 className="text-xs font-extrabold text-slate-800 dark:text-white uppercase tracking-wider">Khuyên dùng</h4>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-500 dark:text-slate-450 font-semibold">
                Với video dạng Shorts/Reels nhịp độ cao, nên chọn giọng <span className="text-blue-650 dark:text-blue-400 font-extrabold">Auto Diarize</span> hoặc <span className="text-blue-650 dark:text-blue-400 font-extrabold">Nam review</span> với tốc độ <span className="text-blue-650 dark:text-blue-400 font-extrabold">1.05x - 1.1x</span> để tăng tương tác giữ chân người xem.
              </p>
            </div>
          </div>
          
        </aside>
      </div>
    </div>
  );
}

function Control({ label, value, min, max, step, onChange }: { label: string; value: number; min: number; max: number; step: number; onChange: (value: number) => void }) {
  return (
    <div className="text-left font-semibold text-xs space-y-2">
      <div className="flex items-center justify-between">
        <span className="text-slate-500 dark:text-slate-400">{label}</span>
        <span className="text-blue-600 dark:text-blue-400 font-mono font-extrabold">{value.toFixed(2)}x</span>
      </div>
      <input 
        type="range" 
        value={value} 
        min={min} 
        max={max} 
        step={step} 
        onChange={(e) => onChange(parseFloat(e.target.value))} 
        className="w-full accent-blue-600 cursor-pointer" 
      />
    </div>
  );
}
