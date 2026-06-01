"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { 
  Download, 
  Grid3X3, 
  LayoutList, 
  Loader2, 
  Play, 
  Search, 
  SlidersHorizontal, 
  Trash2, 
  X, 
  Calendar, 
  HardDrive, 
  Sparkles, 
  Info, 
  Share2, 
  ExternalLink,
  Clock,
  Mic,
  Film
} from "lucide-react";
import { useLocalPreference } from "@/components/useLocalPreference";

interface VideoItem {
  id: string;
  title: string;
  platform: string;
  date: string;
  duration: string;
  size: string;
  outputPath: string;
}

type ViewMode = "grid" | "list";
type SortMode = "newest" | "oldest" | "title";

export default function LibraryPage() {
  const [videos, setVideos] = useState<VideoItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [playingId, setPlayingId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [selectedVideo, setSelectedVideo] = useState<VideoItem | null>(null);
  const [query, setQuery] = useState("");
  const [platform, setPlatform] = useState("All");
  const [sort, setSort] = useState<SortMode>("newest");
  const [viewMode, setViewMode] = useLocalPreference<ViewMode>("bankme.library.viewMode", "grid");
  const [toast, setToast] = useState<string | null>(null);

  const fetchVideos = () => {
    fetch("/api/videos")
      .then((r) => r.json())
      .then((data) => { 
        setVideos(data.videos || []); 
        setLoading(false); 
      })
      .catch(() => setLoading(false));
  };

  useEffect(() => { 
    fetchVideos(); 
  }, []);

  const handleDelete = async (id: string) => {
    setDeletingId(id);
    try {
      const res = await fetch(`/api/videos/${id}/delete`, { method: "DELETE" });
      if (res.ok) {
        setVideos((prev) => prev.filter((v) => v.id !== id));
        setConfirmDeleteId(null);
        if (selectedVideo?.id === id) setSelectedVideo(null);
        showToast("Đã xóa video thành phẩm vĩnh viễn");
      } else {
        showToast("Lỗi khi xóa video");
      }
    } catch (err) { 
      console.error(err);
      showToast("Lỗi kết nối khi xóa video");
    }
    setDeletingId(null);
  };

  const showToast = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(null), 2000);
  };

  const platforms = useMemo(() => ["All", ...Array.from(new Set(videos.map((video) => video.platform).filter(Boolean)))], [videos]);
  
  const filteredVideos = useMemo(() => {
    return videos
      .filter((video) => platform === "All" || video.platform === platform)
      .filter((video) => `${video.title} ${video.id} ${video.platform}`.toLowerCase().includes(query.toLowerCase()))
      .sort((a, b) => {
        if (sort === "title") return a.title.localeCompare(b.title);
        const byDate = new Date(a.date).getTime() - new Date(b.date).getTime();
        return sort === "oldest" ? byDate : -byDate;
      });
  }, [platform, query, sort, videos]);

  if (loading) {
    return (
      <div className="flex h-96 items-center justify-center bg-transparent">
        <div className="text-center space-y-4">
          <Loader2 className="mx-auto h-12 w-12 animate-spin text-blue-600" />
          <p className="text-xs font-extrabold text-slate-500 uppercase tracking-widest">Đang tải danh sách thành phẩm...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-7 pb-16 font-sans text-slate-800 dark:text-slate-100 bg-transparent text-left">
      {/* Hero Section */}
      <section className="relative overflow-hidden rounded-[24px] border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-8 shadow-[0_12px_30px_rgba(15,23,42,0.06)]">
        <div className="absolute right-12 top-6 h-40 w-40 rounded-full bg-gradient-to-tr from-blue-500/10 via-violet-500/5 to-cyan-500/5 blur-3xl" />
        <div className="flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between relative">
          <div className="text-left space-y-3">
            <div className="inline-flex items-center gap-2 rounded-full border border-blue-200 dark:border-blue-500/20 bg-blue-50 dark:bg-blue-500/10 px-3.5 py-1.5 text-xs font-bold text-blue-700 dark:text-blue-400 uppercase tracking-widest">
              <Film className="h-4 w-4 text-blue-600" />
              Creator Video Library
            </div>
            <h1 className="text-3xl font-black tracking-tight text-slate-900 dark:text-white font-sans">
              Thư viện Video Thành Phẩm
            </h1>
            <p className="max-w-2xl text-sm text-slate-600 dark:text-slate-350 leading-relaxed font-medium">
              Quản lý, tải về, xem lại và chuẩn bị xuất bản các ấn phẩm video đã được AI dịch thuật và lồng tiếng Việt thành công.
            </p>
          </div>
          
          <div className="flex rounded-2xl border border-slate-200 dark:border-zinc-800 bg-slate-100 dark:bg-zinc-950 p-1 flex-shrink-0">
            <button 
              onClick={() => setViewMode("grid")} 
              className={`rounded-xl p-2.5 transition duration-150 cursor-pointer ${viewMode === "grid" ? "bg-white dark:bg-zinc-800 text-blue-600 dark:text-white shadow-sm border border-slate-200 dark:border-zinc-700" : "text-slate-500 hover:text-slate-800"}`}
              title="Dạng lưới"
            >
              <Grid3X3 className="h-4.5 w-4.5" />
            </button>
            <button 
              onClick={() => setViewMode("list")} 
              className={`rounded-xl p-2.5 transition duration-150 cursor-pointer ${viewMode === "list" ? "bg-white dark:bg-zinc-800 text-blue-600 dark:text-white shadow-sm border border-slate-200 dark:border-zinc-700" : "text-slate-500 hover:text-slate-800"}`}
              title="Dạng danh sách"
            >
              <LayoutList className="h-4.5 w-4.5" />
            </button>
          </div>
        </div>
      </section>

      {/* Filter panel */}
      <section className="premium-card p-5 border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 shadow-[0_12px_30px_rgba(15,23,42,0.06)] text-left">
        <div className="grid gap-4 lg:grid-cols-[1fr_220px_220px]">
          <div className="relative">
            <Search className="absolute left-4 top-1/2 h-5 w-5 -translate-y-1/2 text-slate-400 dark:text-slate-500" />
            <input 
              value={query} 
              onChange={(e) => setQuery(e.target.value)} 
              placeholder="Tìm theo tiêu đề, ID, nền tảng..." 
              className="h-12 w-full rounded-2xl border border-slate-250 dark:border-white/10 bg-slate-50/50 dark:bg-black/20 pl-12 pr-4 text-xs font-semibold outline-none focus:border-blue-600 transition" 
            />
          </div>
          <select 
            value={platform} 
            onChange={(e) => setPlatform(e.target.value)} 
            className="h-12 rounded-2xl border border-slate-250 dark:border-white/10 bg-slate-50/50 dark:bg-black/20 px-4 text-xs font-bold outline-none focus:border-blue-600 text-slate-800 dark:text-slate-100"
          >
            {platforms.map((item) => <option key={item} value={item}>{item === "All" ? "Tất cả Nền tảng" : item}</option>)}
          </select>
          <select 
            value={sort} 
            onChange={(e) => setSort(e.target.value as SortMode)} 
            className="h-12 rounded-2xl border border-slate-250 dark:border-white/10 bg-slate-50/50 dark:bg-black/20 px-4 text-xs font-bold outline-none focus:border-blue-600 text-slate-800 dark:text-slate-100"
          >
            <option value="newest">Mới nhất trước</option>
            <option value="oldest">Cũ nhất trước</option>
            <option value="title">Tên A-Z</option>
          </select>
        </div>
      </section>

      {confirmDeleteId && (
        <DeleteModal 
          deleting={deletingId === confirmDeleteId} 
          onCancel={() => setConfirmDeleteId(null)} 
          onConfirm={() => handleDelete(confirmDeleteId)} 
        />
      )}

      {filteredVideos.length === 0 ? (
        <div className="premium-card p-16 text-center border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 shadow-[0_12px_30px_rgba(15,23,42,0.06)] flex flex-col items-center justify-center gap-4">
          <div className="flex h-16 w-16 items-center justify-center rounded-3xl bg-blue-50 dark:bg-blue-950/30 text-blue-600 border border-blue-100 dark:border-blue-900/50 animate-bounce">
            <Play className="h-7 w-7 text-blue-600 dark:text-blue-450 fill-current" />
          </div>
          <div>
            <h2 className="text-xl font-bold text-slate-900 dark:text-white">Không tìm thấy video nào</h2>
            <p className="text-xs text-slate-550 dark:text-slate-450 font-extrabold uppercase mt-2 tracking-wider">
              Tạo video mới hoặc thay đổi bộ lọc tìm kiếm của bạn.
            </p>
          </div>
          <Link 
            href="/new" 
            className="inline-flex h-11 items-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 via-violet-600 to-cyan-500 px-6 text-xs font-bold text-white shadow-md hover:brightness-110 hover:-translate-y-[1px] transition-all cursor-pointer"
          >
            <Sparkles className="h-4 w-4" />
            Tạo Bản Lồng Tiếng Mới
          </Link>
        </div>
      ) : viewMode === "grid" ? (
        <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
          {filteredVideos.map((video) => (
            <VideoCard 
              key={video.id} 
              video={video} 
              playingId={playingId} 
              setPlayingId={setPlayingId} 
              onDelete={() => setConfirmDeleteId(video.id)} 
              onSelect={() => setSelectedVideo(video)} 
            />
          ))}
        </div>
      ) : (
        <div className="premium-card divide-y divide-slate-100 dark:divide-zinc-800/60 overflow-hidden border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 shadow-[0_12px_30px_rgba(15,23,42,0.06)]">
          {filteredVideos.map((video) => (
            <VideoRow 
              key={video.id} 
              video={video} 
              onDelete={() => setConfirmDeleteId(video.id)} 
              onSelect={() => setSelectedVideo(video)} 
            />
          ))}
        </div>
      )}

      {selectedVideo && (
        <SidePanel 
          video={selectedVideo} 
          onClose={() => setSelectedVideo(null)} 
          onDelete={() => setConfirmDeleteId(selectedVideo.id)} 
        />
      )}

      {/* Toast Notification */}
      {toast && (
        <div className="fixed right-6 top-6 z-[100] flex max-w-sm items-center gap-3 rounded-2xl border border-slate-200 dark:border-zinc-850 bg-white dark:bg-zinc-900 px-5 py-3.5 text-xs text-slate-900 dark:text-white shadow-xl backdrop-blur-xl animate-in fade-in slide-in-from-top-4 font-bold">
          <Sparkles className="h-4.5 w-4.5 text-blue-600 animate-pulse" />
          <span className="flex-1">{toast}</span>
        </div>
      )}
    </div>
  );
}

function getPlatformStyle(platform: string) {
  const p = (platform || "").toLowerCase();
  if (p.includes("tiktok")) return { bg: "bg-rose-50 dark:bg-rose-500/10", text: "text-rose-700 dark:text-rose-400", border: "border-rose-200 dark:border-rose-500/20", label: "TikTok" };
  if (p.includes("youtube") || p.includes("short")) return { bg: "bg-red-50 dark:bg-red-500/10", text: "text-red-700 dark:text-red-400", border: "border-red-200 dark:border-red-500/20", label: "YouTube" };
  if (p.includes("facebook") || p.includes("reel")) return { bg: "bg-blue-50 dark:bg-blue-500/10", text: "text-blue-700 dark:text-blue-400", border: "border-blue-200 dark:border-blue-500/20", label: "Facebook" };
  if (p.includes("instagram")) return { bg: "bg-pink-50 dark:bg-pink-500/10", text: "text-pink-700 dark:text-pink-400", border: "border-pink-200 dark:border-pink-500/20", label: "Instagram" };
  return { bg: "bg-slate-50 dark:bg-zinc-800", text: "text-slate-700 dark:text-slate-350", border: "border-slate-200 dark:border-zinc-700", label: "Device Upload" };
}

function VideoCard({ 
  video, 
  playingId, 
  setPlayingId, 
  onDelete, 
  onSelect 
}: { 
  video: VideoItem; 
  playingId: string | null; 
  setPlayingId: (id: string | null) => void; 
  onDelete: () => void; 
  onSelect: () => void 
}) {
  const platformStyle = getPlatformStyle(video.platform);
  const [imgError, setImgError] = useState(false);

  return (
    <div className="premium-card group overflow-hidden border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 relative transition-all duration-300 hover:-translate-y-1.5 hover:shadow-xl flex flex-col h-[380px]">
      <div className="relative aspect-video overflow-hidden rounded-t-[20px] bg-slate-100 dark:bg-zinc-950 flex-shrink-0 border-b border-slate-100 dark:border-zinc-850">
        {playingId === video.id ? (
          <video 
            src={video.outputPath} 
            controls 
            autoPlay 
            className="h-full w-full bg-black object-contain animate-in fade-in" 
          />
        ) : (
          <button onClick={() => setPlayingId(video.id)} className="h-full w-full relative block cursor-pointer">
            {!imgError ? (
              <img 
                src={`/api/videos/${video.id}/thumbnail`} 
                alt={video.title} 
                className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-105" 
                onError={() => setImgError(true)} 
              />
            ) : (
              <div className="h-full w-full flex items-center justify-center bg-gradient-to-br from-slate-50 to-slate-100 dark:from-zinc-950 dark:to-zinc-900">
                <Play className="h-10 w-10 text-slate-300 dark:text-zinc-700" />
              </div>
            )}
            
            {/* Play Button Hover overlay */}
            <div className="absolute inset-0 flex items-center justify-center bg-slate-950/45 opacity-0 group-hover:opacity-100 transition-opacity duration-200">
              <div className="rounded-full bg-white text-slate-900 p-4 shadow-xl transition-all duration-300 transform scale-90 group-hover:scale-100 hover:scale-110">
                <Play className="h-6 w-6 fill-current text-slate-900" />
              </div>
            </div>
          </button>
        )}

        {/* Delete action overlay */}
        <button 
          onClick={onDelete} 
          className="absolute right-3 top-3 rounded-xl bg-slate-900/90 dark:bg-zinc-950/80 p-2 text-slate-300 hover:text-rose-500 hover:bg-rose-500/10 border border-slate-800 dark:border-zinc-850 transition opacity-0 group-hover:opacity-100 backdrop-blur-sm shadow-md cursor-pointer"
          title="Xóa Video"
        >
          <Trash2 className="h-4.5 w-4.5" />
        </button>

        {/* Duration badge overlay */}
        {video.duration && (
          <span className="absolute bottom-3 right-3 rounded-lg bg-slate-950/85 px-2 py-1 font-mono text-[9px] font-black text-white border border-slate-800 dark:border-zinc-850 backdrop-blur-sm shadow-md flex items-center gap-1.5">
            <Clock className="w-3.5 h-3.5 text-blue-400" />
            {video.duration}
          </span>
        )}
      </div>

      <div className="p-5 flex-1 flex flex-col justify-between text-left">
        <div className="space-y-3">
          {/* Title with max 2 lines clamp */}
          <button 
            onClick={onSelect} 
            className="block w-full text-left text-sm font-black text-slate-900 dark:text-white hover:text-blue-600 transition duration-150 font-sans tracking-wide leading-snug cursor-pointer line-clamp-2 h-10 overflow-hidden" 
            title={video.title}
          >
            {video.title}
          </button>
          
          <div className="flex items-center justify-between text-[10px] font-bold text-slate-500 dark:text-slate-400">
            <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full border ${platformStyle.bg} ${platformStyle.text} ${platformStyle.border} uppercase font-extrabold tracking-wider`}>
              {platformStyle.label}
            </span>
            <span className="flex items-center gap-1.5"><HardDrive className="w-3.5 h-3.5 text-slate-400" />{video.size}</span>
          </div>
        </div>

        {/* Action button grids */}
        <div className="flex gap-2 pt-4 border-t border-slate-100 dark:border-zinc-850 flex-shrink-0">
          <a 
            href={video.outputPath} 
            download={`${video.id}_FINAL.mp4`} 
            className="flex-1 h-10 rounded-xl bg-gradient-to-r from-blue-600 to-purple-650 text-white font-extrabold text-xs hover:brightness-110 hover:-translate-y-[1px] active:scale-[0.98] transition flex items-center justify-center gap-1 shadow-sm shadow-blue-500/10 cursor-pointer"
          >
            <Download className="w-3.5 h-3.5" />
            Tải MP4
          </a>
          <button 
            onClick={onSelect} 
            className="h-10 rounded-xl bg-slate-50 dark:bg-zinc-800 border border-slate-200 dark:border-zinc-700 px-4 text-xs font-bold text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-zinc-700 hover:text-slate-900 dark:hover:text-white transition cursor-pointer shadow-sm"
          >
            Chi tiết
          </button>
        </div>
      </div>
    </div>
  );
}

function VideoRow({ video, onDelete, onSelect }: { video: VideoItem; onDelete: () => void; onSelect: () => void }) {
  const platformStyle = getPlatformStyle(video.platform);
  return (
    <div className="flex flex-col gap-4 p-5 md:flex-row md:items-center text-left hover:bg-slate-50/70 dark:hover:bg-zinc-800/40 transition">
      <div className="h-20 w-36 overflow-hidden rounded-xl border border-slate-200 dark:border-zinc-800 bg-slate-100 dark:bg-zinc-950 relative flex-shrink-0">
        <img 
          src={`/api/videos/${video.id}/thumbnail`} 
          alt="" 
          className="h-full w-full object-cover" 
          onError={(e) => { (e.target as HTMLImageElement).style.display = "none"; }} 
        />
        <div className="absolute inset-0 flex items-center justify-center bg-black/25">
          <Play className="h-5 w-5 text-white fill-current" />
        </div>
        {video.duration && (
          <span className="absolute bottom-1 right-1 rounded bg-black/75 px-1.5 py-0.5 font-mono text-[8px] font-black text-white">
            {video.duration}
          </span>
        )}
      </div>
      
      <div className="min-w-0 flex-1 space-y-1.5">
        <button onClick={onSelect} className="truncate block text-left font-black text-sm text-slate-900 dark:text-white hover:text-blue-600 transition leading-snug cursor-pointer">{video.title}</button>
        <div className="flex items-center gap-3 text-[10px] text-slate-500 font-bold">
          <span className="font-mono">ID: {video.id}</span>
          <span>•</span>
          <span className="flex items-center gap-1"><Calendar className="h-3.5 w-3.5" />{new Date(video.date).toLocaleDateString("vi-VN")}</span>
        </div>
      </div>
      
      <div className="flex items-center gap-3 flex-wrap md:flex-nowrap justify-between md:justify-end flex-shrink-0">
        <span className={`rounded-full border px-2.5 py-0.5 text-[9px] font-extrabold uppercase tracking-wider ${platformStyle.bg} ${platformStyle.text} ${platformStyle.border}`}>
          {platformStyle.label}
        </span>
        <span className="text-xs text-slate-600 dark:text-slate-400 font-extrabold font-mono">{video.size}</span>
        
        <a 
          href={video.outputPath} 
          download 
          className="rounded-xl bg-blue-500/10 border border-blue-500/20 px-4 py-2 text-xs font-bold text-blue-600 dark:text-blue-400 hover:bg-blue-650 hover:text-white hover:border-transparent transition cursor-pointer"
        >
          Tải MP4
        </a>
        <button 
          onClick={onSelect}
          className="rounded-xl bg-slate-50 dark:bg-zinc-800 border border-slate-200 dark:border-zinc-700 px-4 py-2 text-xs font-bold text-slate-700 dark:text-slate-350 hover:bg-slate-100 transition cursor-pointer"
        >
          Chi tiết
        </button>
        <button 
          onClick={onDelete} 
          className="p-2.5 rounded-xl bg-slate-50 dark:bg-zinc-800 border border-slate-200 dark:border-zinc-700 text-slate-450 hover:bg-rose-50 hover:text-rose-600 dark:hover:bg-rose-950/20 dark:hover:text-rose-400 transition cursor-pointer"
        >
          <Trash2 className="h-4.5 w-4.5" />
        </button>
      </div>
    </div>
  );
}

function SidePanel({ video, onClose, onDelete }: { video: VideoItem; onClose: () => void; onDelete: () => void }) {
  return (
    <div className="fixed inset-0 z-[90] bg-slate-950/40 backdrop-blur-md animate-in fade-in duration-300 flex justify-end">
      <aside className="h-full w-full max-w-md flex flex-col border-l border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-950 p-6.5 shadow-2xl animate-in slide-in-from-right duration-300">
        <div className="flex items-center justify-between border-b border-slate-150 dark:border-zinc-850 pb-4 flex-shrink-0">
          <h2 className="text-sm font-black text-slate-900 dark:text-white uppercase tracking-widest flex items-center gap-2">
            <Film className="h-4.5 w-4.5 text-blue-600" />
            Chi tiết thành phẩm
          </h2>
          <button 
            onClick={onClose} 
            className="rounded-xl bg-slate-50 dark:bg-zinc-850 border border-slate-250 dark:border-zinc-800 p-2 text-slate-500 hover:text-slate-800 dark:hover:text-white transition cursor-pointer"
          >
            <X className="h-4.5 w-4.5" />
          </button>
        </div>
        
        <div className="mt-6 aspect-video overflow-hidden rounded-2xl border border-slate-200 dark:border-zinc-800 bg-black relative flex items-center justify-center flex-shrink-0 shadow-inner">
          <video src={video.outputPath} controls className="h-full w-full object-contain" />
        </div>
        
        <div className="mt-6 space-y-4 overflow-y-auto flex-1 text-left font-semibold text-xs text-slate-650 dark:text-slate-350 pr-1">
          <InfoCard label="Tiêu đề video" value={video.title} />
          
          <div className="grid grid-cols-2 gap-3">
            <InfoCard label="Nguồn xuất bản" value={video.platform} />
            <InfoCard label="Thời lượng" value={video.duration || "Chưa xác định"} />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <InfoCard label="Dung lượng file" value={video.size} />
            <InfoCard label="Ngày hoàn thành" value={new Date(video.date).toLocaleString("vi-VN")} />
          </div>

          <InfoCard label="Đường dẫn lưu trữ cục bộ" value={video.outputPath} isMono />
        </div>
        
        <div className="mt-6 flex gap-3 pt-6 border-t border-slate-150 dark:border-zinc-850 flex-shrink-0">
          <Link 
            href={`/job/${video.id}`}
            className="flex-1 rounded-xl bg-gradient-to-r from-blue-600 to-purple-650 py-3 text-center text-xs font-bold text-white shadow-md shadow-blue-500/10 hover:brightness-110 active:scale-[0.98] transition flex items-center justify-center gap-1.5"
          >
            <ExternalLink className="h-3.5 w-3.5" />
            Mở Studio Editor
          </Link>
          <a 
            href={video.outputPath} 
            download={`${video.id}_FINAL.mp4`} 
            className="rounded-xl bg-blue-500/10 border border-blue-500/20 px-4 py-3 text-xs font-bold text-blue-600 dark:text-blue-400 hover:bg-blue-650 hover:text-white hover:border-transparent transition flex items-center justify-center cursor-pointer"
          >
            <Download className="w-4 h-4" />
          </a>
          <button 
            onClick={onDelete} 
            className="rounded-xl bg-rose-500/10 border border-rose-500/20 px-4 py-3 text-xs font-bold text-rose-600 dark:text-rose-400 hover:bg-rose-600 hover:text-white hover:border-transparent transition flex items-center justify-center cursor-pointer"
            title="Xóa Video"
          >
            <Trash2 className="h-4.5 w-4.5" />
          </button>
        </div>
      </aside>
    </div>
  );
}

function DeleteModal({ deleting, onCancel, onConfirm }: { deleting: boolean; onCancel: () => void; onConfirm: () => void }) {
  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center bg-slate-950/40 backdrop-blur-md p-4">
      <div className="premium-card max-w-sm w-full p-6 text-left border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-950 shadow-2xl">
        <h3 className="text-base font-black text-slate-900 dark:text-white uppercase tracking-wider">Xóa video thành phẩm?</h3>
        <p className="mt-3 text-xs text-slate-650 dark:text-slate-400 leading-relaxed font-semibold">
          Hành động này sẽ xóa file video kết xuất, âm thanh gốc, và toàn bộ dữ liệu phụ đề liên quan trên ổ đĩa. Hành động này KHÔNG THỂ khôi phục.
        </p>
        <div className="mt-6 flex gap-3">
          <button 
            onClick={onCancel} 
            className="flex-1 rounded-xl bg-slate-100 dark:bg-zinc-800 border border-slate-200 dark:border-zinc-700 py-2.5 text-xs font-bold text-slate-700 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white transition cursor-pointer"
          >
            Hủy bỏ
          </button>
          <button 
            onClick={onConfirm} 
            disabled={deleting} 
            className="flex flex-1 items-center justify-center gap-2 rounded-xl bg-rose-600 text-white py-2.5 text-xs font-bold hover:brightness-110 active:scale-[0.98] transition cursor-pointer disabled:opacity-50"
          >
            {deleting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Trash2 className="h-4 w-4" />}
            Xóa vĩnh viễn
          </button>
        </div>
      </div>
    </div>
  );
}

function InfoCard({ label, value, isMono = false }: { label: string; value: string; isMono?: boolean }) {
  return (
    <div className="rounded-2xl bg-slate-50/70 dark:bg-zinc-950/30 border border-slate-200 dark:border-zinc-850 p-4">
      <p className="text-[9px] font-black uppercase tracking-widest text-slate-500 dark:text-slate-450">{label}</p>
      <p className={`mt-2 break-all text-xs font-bold text-slate-800 dark:text-slate-100 leading-relaxed ${isMono ? "font-mono" : ""}`}>{value}</p>
    </div>
  );
}
