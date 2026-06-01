"use client";

import { useState, useRef, useEffect } from "react";
import { ChevronDown, Check, Search, Star, Volume2 } from "lucide-react";

export interface VoiceItem {
  value: string;
  label: string;
  gender: "female" | "male";
  engine: "edge" | "piper" | "gtts" | "vclip";
  badge?: string;
  description?: string;
}

export interface VoiceGroup {
  flag: string;
  language: string;
  highlight?: boolean;
  voices: VoiceItem[];
}

export const VOICE_GROUPS: VoiceGroup[] = [
  {
    flag: "🇻🇳",
    language: "Tiếng Việt — VClip AI",
    highlight: true,
    voices: [
      {
        value: "vclip:8VXsCLxU7Pn55ADXQc6sAb",
        label: "Adam",
        gender: "male",
        engine: "vclip",
        badge: "🔥 VClip",
        description: "Giọng nam VClip AI - tự nhiên, sống động",
      },
    ],
  },
  {
    flag: "🇻🇳",
    language: "Tiếng Việt — Celebrity (Piper)",
    highlight: true,
    voices: [
      {
        value: "piper:my_tam",
        label: "Mỹ Tâm",
        gender: "female",
        engine: "piper",
        badge: "⭐ Celebrity",
        description: "Ca sĩ - giọng nữ trẻ, trong, phát âm chuẩn",
      },
      {
        value: "piper:ngoc_ngan",
        label: "Ngọc Ngạn",
        gender: "female",
        engine: "piper",
        badge: "⭐ Celebrity",
        description: "MC - giọng nữ hải ngoại, kể chuyện",
      },
      {
        value: "piper:tran_thanh",
        label: "Trấn Thành",
        gender: "male",
        engine: "piper",
        badge: "⭐ Celebrity",
        description: "MC - giọng nam Nam Bộ, vui vẻ",
      },
      {
        value: "piper:viet_thao",
        label: "Việt Thảo",
        gender: "male",
        engine: "piper",
        badge: "⭐ Celebrity",
        description: "MC - giọng nam hải ngoại, truyền cảm",
      },
    ],
  },
  {
    flag: "🇻🇳",
    language: "Tiếng Việt — Microsoft Edge",
    highlight: true,
    voices: [
      {
        value: "vi-VN-HoaiMyNeural",
        label: "Hoài My",
        gender: "female",
        engine: "edge",
        description: "Nữ nhẹ nhàng, tự nhiên",
      },
      {
        value: "vi-VN-NamMinhNeural",
        label: "Nam Minh",
        gender: "male",
        engine: "edge",
        description: "Nam ấm áp, chuyên nghiệp",
      },
    ],
  },
  {
    flag: "🇻🇳",
    language: "Tiếng Việt — Google",
    highlight: true,
    voices: [
      {
        value: "gtts:vi",
        label: "Google TTS Vietnamese",
        gender: "female",
        engine: "gtts",
        description: "Giọng Google chuẩn, ổn định",
      },
    ],
  },
  {
    flag: "🇺🇸",
    language: "English (US)",
    voices: [
      { value: "en-US-JennyNeural", label: "Jenny", gender: "female", engine: "edge" },
      { value: "en-US-AriaNeural", label: "Aria · Natural", gender: "female", engine: "edge" },
      { value: "en-US-SaraNeural", label: "Sara · Cheerful", gender: "female", engine: "edge" },
      { value: "en-US-JaneNeural", label: "Jane · Calm", gender: "female", engine: "edge" },
      { value: "en-US-GuyNeural", label: "Guy", gender: "male", engine: "edge" },
      { value: "en-US-DavisNeural", label: "Davis · Casual", gender: "male", engine: "edge" },
      { value: "en-US-JasonNeural", label: "Jason · Deep", gender: "male", engine: "edge" },
      { value: "en-US-TonyNeural", label: "Tony · Friendly", gender: "male", engine: "edge" },
    ],
  },
  {
    flag: "🇬🇧",
    language: "English (UK)",
    voices: [
      { value: "en-GB-SoniaNeural", label: "Sonia", gender: "female", engine: "edge" },
      { value: "en-GB-LibbyNeural", label: "Libby · Young", gender: "female", engine: "edge" },
      { value: "en-GB-RyanNeural", label: "Ryan", gender: "male", engine: "edge" },
      { value: "en-GB-ThomasNeural", label: "Thomas · Mature", gender: "male", engine: "edge" },
    ],
  },
  {
    flag: "🇯🇵",
    language: "Japanese",
    voices: [
      { value: "ja-JP-NanamiNeural", label: "Nanami", gender: "female", engine: "edge" },
      { value: "ja-JP-KeitaNeural", label: "Keita", gender: "male", engine: "edge" },
    ],
  },
  {
    flag: "🇰🇷",
    language: "Korean",
    voices: [
      { value: "ko-KR-SunHiNeural", label: "SunHi", gender: "female", engine: "edge" },
      { value: "ko-KR-InJoonNeural", label: "InJoon", gender: "male", engine: "edge" },
    ],
  },
  {
    flag: "🇨🇳",
    language: "Chinese (Mandarin)",
    voices: [
      { value: "zh-CN-XiaoxiaoNeural", label: "Xiaoxiao", gender: "female", engine: "edge" },
      { value: "zh-CN-XiaoyiNeural", label: "Xiaoyi · Young", gender: "female", engine: "edge" },
      { value: "zh-CN-YunxiNeural", label: "Yunxi", gender: "male", engine: "edge" },
      { value: "zh-CN-YunjianNeural", label: "Yunjian · Deep", gender: "male", engine: "edge" },
    ],
  },
  {
    flag: "🇫🇷",
    language: "French",
    voices: [
      { value: "fr-FR-DeniseNeural", label: "Denise", gender: "female", engine: "edge" },
      { value: "fr-FR-HenriNeural", label: "Henri", gender: "male", engine: "edge" },
    ],
  },
  {
    flag: "🇪🇸",
    language: "Spanish",
    voices: [
      { value: "es-ES-ElviraNeural", label: "Elvira", gender: "female", engine: "edge" },
      { value: "es-ES-AlvaroNeural", label: "Alvaro", gender: "male", engine: "edge" },
    ],
  },
  {
    flag: "🇩🇪",
    language: "German",
    voices: [
      { value: "de-DE-KatjaNeural", label: "Katja", gender: "female", engine: "edge" },
      { value: "de-DE-ConradNeural", label: "Conrad", gender: "male", engine: "edge" },
    ],
  },
  {
    flag: "🇹🇭",
    language: "Thai",
    voices: [
      { value: "th-TH-PremwadeeNeural", label: "Premwadee", gender: "female", engine: "edge" },
      { value: "th-TH-NiwatNeural", label: "Niwat", gender: "male", engine: "edge" },
    ],
  },
  {
    flag: "🇮🇳",
    language: "Hindi",
    voices: [
      { value: "hi-IN-SwaraNeural", label: "Swara", gender: "female", engine: "edge" },
      { value: "hi-IN-MadhurNeural", label: "Madhur", gender: "male", engine: "edge" },
    ],
  },
];

const engineColors: Record<string, string> = {
  piper: "bg-amber-500/20 text-amber-300 border-amber-500/30",
  edge: "bg-cyan-500/20 text-cyan-300 border-cyan-500/30",
  gtts: "bg-emerald-500/20 text-emerald-300 border-emerald-500/30",
  vclip: "bg-rose-500/20 text-rose-300 border-rose-500/30",
};

const engineLabels: Record<string, string> = {
  piper: "Piper (Local)",
  edge: "Edge-TTS",
  gtts: "Google",
  vclip: "VClip AI",
};

interface Props {
  value: string;
  onChange: (value: string) => void;
  filterGender?: "female" | "male";
}

export function VoiceSelect({ value, onChange, filterGender }: Props) {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const ref = useRef<HTMLDivElement>(null);

  // Find selected voice info
  const allVoices = VOICE_GROUPS.flatMap((g) =>
    g.voices.map((v) => ({ ...v, flag: g.flag, language: g.language }))
  );
  const selected = allVoices.find((v) => v.value === value);

  // Filter groups by gender + search
  const filteredGroups = VOICE_GROUPS.map((g) => ({
    ...g,
    voices: g.voices.filter((v) => {
      if (filterGender && v.gender !== filterGender) return false;
      if (search) {
        const q = search.toLowerCase();
        return (
          v.label.toLowerCase().includes(q) ||
          v.value.toLowerCase().includes(q) ||
          g.language.toLowerCase().includes(q) ||
          (v.description && v.description.toLowerCase().includes(q))
        );
      }
      return true;
    }),
  })).filter((g) => g.voices.length > 0);

  // Close on outside click
  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    if (open) document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, [open]);

  const totalVoices = filteredGroups.reduce((sum, g) => sum + g.voices.length, 0);

  return (
    <div ref={ref} className="relative">
      {/* Trigger */}
      <button
        type="button"
        onClick={() => setOpen(!open)}
        className="w-full flex items-center justify-between bg-white/[0.04] border border-white/[0.08] rounded-lg px-4 py-2.5 text-sm hover:bg-white/[0.06] hover:border-violet-500/30 transition-all"
      >
        <span className="flex items-center gap-2 truncate min-w-0">
          {selected ? (
            <>
              <span className="text-base shrink-0">{selected.flag}</span>
              <span className="font-medium truncate">{selected.label}</span>
              {selected.badge && (
                <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300 shrink-0">
                  {selected.badge}
                </span>
              )}
              <span
                className={`text-[9px] px-1.5 py-0.5 rounded border shrink-0 ${
                  engineColors[selected.engine]
                }`}
              >
                {engineLabels[selected.engine]}
              </span>
            </>
          ) : (
            <span className="text-[#64748b]">Chọn giọng...</span>
          )}
        </span>
        <ChevronDown
          className={`w-4 h-4 text-[#94a3b8] transition-transform shrink-0 ${
            open ? "rotate-180" : ""
          }`}
        />
      </button>

      {/* Dropdown */}
      {open && (
        <div className="absolute z-50 mt-2 w-full bg-[#13131c] border border-white/[0.1] rounded-xl shadow-2xl overflow-hidden">
          {/* Search */}
          <div className="p-3 border-b border-white/[0.06]">
            <div className="relative">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-[#64748b]" />
              <input
                autoFocus
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Tìm giọng (tên, ngôn ngữ, mô tả)..."
                className="w-full bg-white/[0.04] border border-white/[0.06] rounded-lg pl-9 pr-3 py-2 text-sm placeholder:text-[#64748b] focus:outline-none focus:border-violet-500/40"
              />
            </div>
          </div>

          {/* Voice list */}
          <div className="max-h-96 overflow-y-auto py-1">
            {filteredGroups.length === 0 ? (
              <div className="px-4 py-8 text-center text-sm text-[#64748b]">
                Không tìm thấy giọng nào
              </div>
            ) : (
              filteredGroups.map((group) => (
                <div key={group.language} className="py-1">
                  <div
                    className={`px-4 py-1.5 flex items-center gap-2 text-xs font-medium uppercase tracking-wide ${
                      group.highlight
                        ? "text-violet-300 bg-violet-500/[0.06]"
                        : "text-[#64748b]"
                    }`}
                  >
                    <span className="text-sm">{group.flag}</span>
                    {group.language}
                    {group.highlight && (
                      <Star className="w-3 h-3 ml-auto text-amber-400 fill-amber-400" />
                    )}
                  </div>
                  {group.voices.map((v) => {
                    const isSelected = v.value === value;
                    return (
                      <button
                        key={v.value}
                        onClick={() => {
                          onChange(v.value);
                          setOpen(false);
                          setSearch("");
                        }}
                        className={`w-full flex items-start gap-3 px-4 py-2.5 text-sm transition-colors text-left ${
                          isSelected
                            ? "bg-violet-500/15 text-violet-200"
                            : "text-[#e2e8f0] hover:bg-white/[0.04]"
                        }`}
                      >
                        <span className="text-base mt-0.5 shrink-0">
                          {v.gender === "female" ? "👩" : "👨"}
                        </span>
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center gap-2 flex-wrap">
                            <span className="font-medium">{v.label}</span>
                            {v.badge && (
                              <span className="text-[9px] px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300">
                                {v.badge}
                              </span>
                            )}
                            <span
                              className={`text-[9px] px-1.5 py-0.5 rounded border ${
                                engineColors[v.engine]
                              }`}
                            >
                              {engineLabels[v.engine]}
                            </span>
                          </div>
                          {v.description && (
                            <p className="text-[11px] text-[#94a3b8] mt-0.5">
                              {v.description}
                            </p>
                          )}
                        </div>
                        {isSelected && (
                          <Check className="w-4 h-4 text-violet-400 mt-0.5 shrink-0" />
                        )}
                      </button>
                    );
                  })}
                </div>
              ))
            )}
          </div>

          {/* Footer */}
          <div className="px-4 py-2 border-t border-white/[0.06] text-[10px] text-[#64748b] flex items-center justify-between">
            <span className="flex items-center gap-1.5">
              <Volume2 className="w-3 h-3" />
              {totalVoices} giọng khả dụng
            </span>
            <span className="flex items-center gap-2 flex-wrap">
              <span className="flex items-center gap-1">
                <span className="w-1.5 h-1.5 rounded-full bg-rose-400" /> VClip
              </span>
              <span className="flex items-center gap-1">
                <span className="w-1.5 h-1.5 rounded-full bg-amber-400" /> Piper
              </span>
              <span className="flex items-center gap-1">
                <span className="w-1.5 h-1.5 rounded-full bg-cyan-400" /> Edge
              </span>
              <span className="flex items-center gap-1">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" /> Google
              </span>
            </span>
          </div>
        </div>
      )}
    </div>
  );
}
