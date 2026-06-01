"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { BarChart3, Clapperboard, FolderOpen, Home, Mic2, PlusCircle, RadioTower, RefreshCw, Search, Settings, ShieldCheck, Sparkles, X } from "lucide-react";

const commands = [
  { id: "dashboard", label: "Go to Dashboard", hint: "Home overview", href: "/", icon: Home },
  { id: "new", label: "Create New Job", hint: "Start video pipeline", href: "/new", icon: PlusCircle },
  { id: "library", label: "Open Library", hint: "Browse outputs", href: "/library", icon: FolderOpen },
  { id: "stats", label: "Open Analytics", hint: "Usage and performance", href: "/stats", icon: BarChart3 },
  { id: "voice", label: "Open Voice Studio", hint: "Tune voices", href: "/voice-studio", icon: Mic2 },
  { id: "render", label: "Open Render Lab", hint: "Design output presets", href: "/render-lab", icon: Clapperboard },
  { id: "publish", label: "Open Publish Queue", hint: "Schedule uploads", href: "/publish", icon: RadioTower },
  { id: "settings", label: "Open Settings", hint: "Pipeline defaults", href: "/settings", icon: Settings },
  { id: "health", label: "Check System Health", hint: "Setup wizard", href: "/settings", icon: ShieldCheck },
  { id: "refresh", label: "Refresh Current Page", hint: "Reload data", action: "refresh", icon: RefreshCw },
];

export function CommandPalette() {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setOpen((value) => !value);
      }
      if (event.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const filtered = useMemo(() => {
    const needle = query.toLowerCase();
    return commands.filter((command) => `${command.label} ${command.hint}`.toLowerCase().includes(needle));
  }, [query]);

  const runCommand = (command: (typeof commands)[number]) => {
    setOpen(false);
    setQuery("");
    if (command.action === "refresh") {
      window.location.reload();
      return;
    }
    if (command.href) router.push(command.href);
  };

  return (
    <>
      <button
        id="open-command-palette"
        onClick={() => setOpen(true)}
        className="fixed bottom-5 right-5 z-[70] hidden items-center gap-2 rounded-2xl border border-white/10 bg-slate-950/80 px-4 py-3 text-sm text-slate-300 shadow-2xl backdrop-blur-xl transition hover:border-cyan-300/30 hover:text-white lg:flex"
      >
        <Sparkles className="h-4 w-4 text-cyan-200" />
        Quick actions
        <kbd className="rounded-lg bg-white/[0.08] px-2 py-1 text-[10px] text-slate-400">Ctrl K</kbd>
      </button>

      {open && (
        <div className="fixed inset-0 z-[120] bg-black/55 p-4 backdrop-blur-sm" onMouseDown={() => setOpen(false)}>
          <div className="command-shell mx-auto mt-24 max-w-2xl overflow-hidden rounded-[28px] border border-white/10 bg-slate-950/95 shadow-2xl" onMouseDown={(event) => event.stopPropagation()}>
            <div className="flex items-center gap-3 border-b border-white/10 px-5 py-4">
              <Search className="h-5 w-5 text-cyan-200" />
              <input
                autoFocus
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search command or page..."
                className="h-10 flex-1 bg-transparent text-sm text-white outline-none placeholder:text-slate-500"
              />
              <button onClick={() => setOpen(false)} className="rounded-full bg-white/[0.06] p-2 text-slate-400 hover:text-white"><X className="h-4 w-4" /></button>
            </div>
            <div className="max-h-96 overflow-auto p-3">
              {filtered.map((command) => (
                <button key={command.id} onClick={() => runCommand(command)} className="flex w-full items-center gap-4 rounded-2xl px-4 py-3 text-left transition hover:bg-cyan-300/10">
                  <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-white/[0.06] text-cyan-100"><command.icon className="h-4 w-4" /></div>
                  <div className="flex-1"><p className="text-sm font-medium text-white">{command.label}</p><p className="text-xs text-slate-500">{command.hint}</p></div>
                </button>
              ))}
              {filtered.length === 0 && <p className="px-4 py-8 text-center text-sm text-slate-500">No command found.</p>}
            </div>
          </div>
        </div>
      )}
    </>
  );
}
