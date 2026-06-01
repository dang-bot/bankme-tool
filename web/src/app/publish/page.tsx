"use client";

import { useEffect, useState } from "react";
import { CalendarClock, CheckCircle2, Clock3, Hash, Loader2, Send, ShieldAlert, Sparkles, Tv, Video, MoreHorizontal, Copy } from "lucide-react";

interface QueueItem {
  id: string;
  title: string;
  platform: string;
  account: string;
  status: string;
  schedule: string;
  hashtags: string[];
}

interface AccountItem {
  platform: string;
  account: string;
  status: string;
}

const platformIcons: Record<string, typeof Video> = { YouTube: Video, Facebook: Tv, Instagram: Sparkles, TikTok: Send };

export default function PublishPage() {
  const [queue, setQueue] = useState<QueueItem[]>([]);
  const [accounts, setAccounts] = useState<AccountItem[]>([]);
  const [caption, setCaption] = useState("Bản lồng tiếng Việt đã sẵn sàng 🔥 Bạn nghĩ sao về video này?");
  const [hashtags, setHashtags] = useState("#viral #reviewphim #ai #bankme");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch("/api/publish")
      .then((res) => res.json())
      .then((data) => { 
        setQueue(data.queue || []); 
        setAccounts(data.accounts || []); 
      })
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <div className="flex h-96 items-center justify-center bg-transparent">
        <div className="text-center space-y-4">
          <Loader2 className="mx-auto h-10 w-10 animate-spin text-blue-600" />
          <p className="text-xs font-extrabold text-slate-500 uppercase tracking-widest">Đang tải danh sách hàng chờ...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-8 pb-16 font-sans text-slate-800 dark:text-slate-100 bg-transparent text-left">
      {/* Header Section */}
      <section className="premium-card p-8 bg-white dark:bg-zinc-900 border border-slate-200 dark:border-zinc-800 shadow-sm relative overflow-hidden">
        <div className="absolute right-12 top-6 h-40 w-40 rounded-full bg-blue-500/5 dark:bg-blue-600/10 blur-3xl" />
        <div className="flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between relative">
          <div className="text-left space-y-3">
            <div className="inline-flex items-center gap-2 rounded-full border border-blue-200 dark:border-blue-500/20 bg-blue-50 dark:bg-blue-500/5 px-3.5 py-1.5 text-xs font-bold text-blue-750 dark:text-blue-400 uppercase tracking-widest">
              <Send className="h-4 w-4 text-blue-600" />
              Publish Queue
            </div>
            <h1 className="text-3xl font-extrabold tracking-tight text-slate-900 dark:text-white font-sans">
              Schedule Content Everywhere
            </h1>
            <p className="max-w-2xl text-xs text-slate-500 dark:text-slate-400 leading-normal font-semibold">
              Chuẩn bị caption, hashtag, tài khoản và lịch đăng cho TikTok, YouTube, Facebook, Instagram.
            </p>
          </div>
        </div>
      </section>

      {/* Platform Cards Section */}
      <section className="grid gap-4 md:grid-cols-4">
        {accounts.map((account) => { 
          const Icon = platformIcons[account.platform] || Send; 
          return (
            <div key={account.platform} className="premium-card p-5 bg-white dark:bg-zinc-900 border border-slate-200 dark:border-zinc-800 shadow-sm flex flex-col justify-between">
              <div>
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-500/10 text-blue-650 mb-4 flex-shrink-0">
                  <Icon className="h-5 w-5" />
                </div>
                <p className="text-sm font-extrabold text-slate-900 dark:text-white">{account.platform}</p>
                <p className="mt-1 text-xs text-slate-550 dark:text-slate-400 font-semibold">{account.account}</p>
              </div>
              <Status status={account.status} />
            </div>
          ); 
        })}
      </section>

      {/* Main content grid */}
      <div className="grid gap-6 xl:grid-cols-[1fr_390px]">
        
        {/* Left Column queue list */}
        <main className="premium-card bg-white dark:bg-zinc-900 border border-slate-200 dark:border-zinc-800 shadow-sm overflow-hidden">
          <div className="border-b border-slate-200 dark:border-zinc-800 p-5.5 text-left">
            <h2 className="text-base font-bold text-slate-900 dark:text-white font-sans leading-none">Queue Manager</h2>
            <p className="mt-2 text-xs text-slate-500 dark:text-slate-400 font-semibold">Video đang chờ đăng hoặc cần hoàn thiện metadata.</p>
          </div>
          <div className="divide-y divide-slate-100 dark:divide-zinc-850">
            {queue.map((item) => { 
              const Icon = platformIcons[item.platform] || Send; 
              return (
                <div key={item.id} className="flex flex-col gap-4 p-5.5 md:flex-row md:items-center text-left hover:bg-slate-50/50 transition">
                  <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-500/10 text-blue-650 flex-shrink-0">
                    <Icon className="h-4.5 w-4.5" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="text-xs font-bold text-slate-950 dark:text-white truncate">{item.title}</p>
                    <p className="mt-1.5 text-[10px] font-extrabold text-slate-450 dark:text-slate-500 uppercase tracking-wider">{item.platform} · {item.account}</p>
                    <div className="mt-2.5 flex flex-wrap gap-1.5">
                      {item.hashtags.map((tag) => (
                        <span key={tag} className="rounded-full bg-slate-100 dark:bg-zinc-800 border border-slate-200 dark:border-zinc-700 px-2 py-0.5 text-[10px] font-semibold text-slate-500 dark:text-slate-450">
                          {tag}
                        </span>
                      ))}
                    </div>
                  </div>
                  <div className="text-xs font-semibold text-slate-500 dark:text-slate-400 self-start md:self-auto flex items-center gap-1.5">
                    <CalendarClock className="h-4 w-4 text-slate-400 flex-shrink-0" />
                    {item.schedule}
                  </div>
                  <div className="self-start md:self-auto">
                    <Status status={item.status} />
                  </div>
                </div>
              ); 
            })}
          </div>
        </main>

        {/* Right Column details */}
        <aside className="space-y-6">
          {/* Caption Planner Card */}
          <div className="premium-card p-6 bg-white dark:bg-zinc-900 border border-slate-200 dark:border-zinc-800 shadow-sm space-y-4">
            <h2 className="flex items-center gap-2 text-xs font-bold text-slate-700 dark:text-slate-350 uppercase tracking-wider border-b border-slate-100 dark:border-zinc-800/60 pb-3">
              <Hash className="h-4.5 w-4.5 text-blue-600" />
              Caption Planner
            </h2>
            <textarea 
              value={caption} 
              onChange={(e) => setCaption(e.target.value)} 
              className="w-full min-h-28 rounded-2xl border border-slate-200 dark:border-zinc-850 bg-slate-50/50 dark:bg-zinc-950/20 p-4 text-xs text-slate-800 dark:text-slate-250 outline-none focus:border-blue-600 transition font-medium" 
            />
            <input 
              value={hashtags} 
              onChange={(e) => setHashtags(e.target.value)} 
              className="h-11 w-full rounded-xl border border-slate-200 dark:border-zinc-850 bg-slate-50/50 dark:bg-zinc-950/20 px-4 text-xs text-slate-800 dark:text-slate-250 outline-none focus:border-blue-600 transition font-semibold" 
            />
            <button className="inline-flex w-full h-11 items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-purple-650 text-xs font-extrabold text-white shadow-sm hover:brightness-110 hover:-translate-y-[1px] active:scale-[0.98] transition duration-150">
              <Sparkles className="h-4.5 w-4.5 text-white" />
              Optimize Caption AI
            </button>
          </div>

          {/* Best Time Suggestions Card */}
          <div className="premium-card p-6 bg-white dark:bg-zinc-900 border border-slate-200 dark:border-zinc-800 shadow-sm space-y-4">
            <h2 className="flex items-center gap-2 text-xs font-bold text-slate-700 dark:text-slate-350 uppercase tracking-wider border-b border-slate-100 dark:border-zinc-800/60 pb-3">
              <Clock3 className="h-4.5 w-4.5 text-blue-600" />
              Best Publish Timing
            </h2>
            <p className="text-xs leading-relaxed text-slate-500 dark:text-slate-450 font-semibold">
              Khung giờ đăng gợi ý tốt nhất: <span className="text-blue-650 dark:text-blue-400 font-extrabold">11:30</span>, <span className="text-blue-650 dark:text-blue-400 font-extrabold">20:00</span>, hoặc <span className="text-blue-650 dark:text-blue-400 font-extrabold">22:15</span>. Đây là thời điểm lượng khán giả short-form hoạt động tích cực nhất trên các nền tảng mạng xã hội.
            </p>
          </div>
        </aside>
      </div>
    </div>
  );
}

function Status({ status }: { status: string }) {
  const config = status === "connected" || status === "ready" || status === "scheduled" 
    ? { cls: "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/5 dark:text-emerald-400 dark:border-emerald-500/20", icon: CheckCircle2 } 
    : status === "needs_login" 
    ? { cls: "bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-500/5 dark:text-rose-450 dark:border-rose-500/20", icon: ShieldAlert } 
    : { cls: "bg-slate-50 text-slate-500 border-slate-200 dark:bg-zinc-800 dark:text-slate-400 dark:border-zinc-700", icon: Clock3 };
    
  const Icon = config.icon;
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-0.5 text-[10px] font-extrabold uppercase tracking-wide self-start ${config.cls}`}>
      <Icon className="h-3.5 w-3.5" />
      {status.replace("_", " ")}
    </span>
  );
}
