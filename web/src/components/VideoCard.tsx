"use client";

import { Play, Download, Copy, Calendar, HardDrive, Wand2 } from "lucide-react";
import { useState } from "react";

export interface Video {
  id: string;
  title: string;
  outputPath: string;
  duration?: string;
  platform: string;
  fileSize?: string;
  createdAt?: string;
}

interface VideoCardProps {
  video: Video;
  onPreview: (url: string, title: string) => void;
  onCopyFeedback: (msg: string) => void;
}

export function VideoCard({ video, onPreview, onCopyFeedback }: VideoCardProps) {
  const [imgError, setImgError] = useState(false);

  const getPlatformStyle = (platform: string) => {
    const p = platform.toLowerCase();
    if (p.includes("youtube")) {
      return "bg-rose-500/10 border-rose-500/20 text-rose-600 dark:text-rose-400";
    } else if (p.includes("tiktok")) {
      return "bg-slate-900/10 border-slate-900/20 text-slate-800 dark:bg-white/10 dark:border-white/20 dark:text-white";
    } else if (p.includes("facebook")) {
      return "bg-blue-600/10 border-blue-600/20 text-blue-600 dark:text-blue-400";
    } else if (p.includes("instagram")) {
      return "bg-pink-500/10 border-pink-500/20 text-pink-600 dark:text-pink-400";
    }
    return "bg-blue-500/10 border-blue-500/20 text-blue-600 dark:text-blue-400";
  };

  const handleCopyId = () => {
    navigator.clipboard.writeText(video.id);
    onCopyFeedback(`Đã sao chép ID video: ${video.id}`);
  };

  return (
    <div className="premium-card group overflow-hidden border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 transition-all duration-200 hover:-translate-y-1 hover:shadow-lg">
      {/* Thumbnail 16:9 with smooth bo góc 18-20px */}
      <div className="relative aspect-video overflow-hidden rounded-t-[20px] bg-slate-50 dark:bg-zinc-950">
        {!imgError ? (
          <img
            src={`/api/videos/${video.id}/thumbnail`}
            alt={video.title}
            className="h-full w-full object-cover opacity-95 group-hover:scale-102 transition-transform duration-300"
            onError={() => setImgError(true)}
          />
        ) : (
          <div className="h-full w-full flex items-center justify-center bg-gradient-to-br from-blue-50 to-indigo-50 dark:from-zinc-950 dark:to-zinc-900">
            <Play className="h-8 w-8 text-slate-300 dark:text-zinc-700" />
          </div>
        )}

        {/* Dark translucent overlay with play button centered */}
        <div className="absolute inset-0 flex items-center justify-center bg-black/40 dark:bg-black/60 opacity-0 group-hover:opacity-100 transition-opacity duration-200">
          <button
            onClick={() => onPreview(video.outputPath, video.title)}
            className="rounded-full bg-white text-slate-900 p-4 shadow-xl border border-white/20 transition duration-150 hover:scale-110"
            title="Xem trước"
          >
            <Play className="h-5 w-5 fill-current text-slate-900" />
          </button>
        </div>

        {/* Source platform badge top left */}
        <span className={`absolute top-3.5 left-3.5 rounded-lg px-2.5 py-1 text-[10px] font-extrabold uppercase tracking-widest border backdrop-blur-md ${getPlatformStyle(video.platform)}`}>
          {video.platform}
        </span>

        {/* Duration bottom right */}
        {video.duration && (
          <span className="absolute bottom-3.5 right-3.5 rounded-lg bg-black/70 px-2 py-1 font-mono text-[10px] font-extrabold text-slate-200 border border-white/5 backdrop-blur-sm">
            {video.duration}
          </span>
        )}
      </div>

      {/* Details Under Thumbnail */}
      <div className="p-5 space-y-4 text-left">
        <div className="space-y-2">
          <h4
            className="text-sm font-bold leading-normal text-slate-800 dark:text-white line-clamp-2 hover:text-blue-600 dark:hover:text-blue-400 transition cursor-pointer"
            title={video.title}
            onClick={() => onPreview(video.outputPath, video.title)}
          >
            {video.title}
          </h4>
          
          {/* Metadata: size, date, platform */}
          <div className="flex items-center gap-3 text-xs text-slate-500 dark:text-slate-400 font-semibold flex-wrap">
            {video.fileSize && (
              <span className="flex items-center gap-1">
                <HardDrive className="w-3.5 h-3.5" />
                {video.fileSize}
              </span>
            )}
            {video.createdAt && (
              <span className="flex items-center gap-1">
                <Calendar className="w-3.5 h-3.5" />
                {video.createdAt}
              </span>
            )}
          </div>
        </div>

        {/* Quick actions panel */}
        <div className="flex gap-2.5 pt-4 border-t border-slate-100 dark:border-zinc-800/60">
          <a
            href={video.outputPath}
            download={`${video.id}_FINAL.mp4`}
            className="flex-1 h-11 rounded-xl bg-gradient-to-r from-blue-600 to-purple-600 text-white font-extrabold text-xs hover:brightness-110 hover:-translate-y-[1px] active:scale-[0.98] transition-all duration-150 flex items-center justify-center gap-1.5 shadow-sm"
          >
            <Download className="w-4 h-4" />
            Tải MP4
          </a>
          <button
            onClick={handleCopyId}
            className="w-11 h-11 rounded-xl bg-white dark:bg-zinc-800 border border-slate-200 dark:border-zinc-700 text-slate-500 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-zinc-700 hover:text-slate-850 dark:hover:text-white transition duration-150 flex items-center justify-center flex-shrink-0 shadow-sm"
            title="Sao chép ID video"
          >
            <Copy className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );
}
