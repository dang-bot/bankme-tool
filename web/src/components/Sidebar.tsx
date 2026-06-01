"use client";

import { useState, useEffect } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BarChart3,
  Bot,
  Clapperboard,
  FolderOpen,
  Home,
  Mic2,
  PlusCircle,
  RadioTower,
  Settings,
  Sun,
  Moon,
  ChevronDown,
  Workflow,
} from "lucide-react";

const studioItems = [
  { href: "/", label: "Home", icon: Home },
  { href: "/new", label: "New Dub", icon: PlusCircle },
  { href: "/voice-studio", label: "Voice Studio", icon: Mic2 },
  { href: "/render-lab", label: "Render Lab", icon: Clapperboard },
];

const contentItems = [
  { href: "/library", label: "Library", icon: FolderOpen },
  { href: "/publish", label: "Publish Queue", icon: RadioTower },
  { href: "/stats", label: "Analytics", icon: BarChart3 },
];

const systemItems = [
  { href: "/settings", label: "Settings", icon: Settings },
];

export function Sidebar() {
  const pathname = usePathname();
  const [isOpen, setIsOpen] = useState(false);
  const [theme, setTheme] = useState<"dark" | "light">("light");

  useEffect(() => {
    const saved = localStorage.getItem("bankme.theme") as "dark" | "light";
    const current = saved || "light"; // Default to light workspace by default
    setTheme(current);
    if (current === "dark") {
      document.documentElement.classList.add("dark");
    } else {
      document.documentElement.classList.remove("dark");
    }
  }, []);

  const toggleTheme = () => {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    localStorage.setItem("bankme.theme", next);
    if (next === "dark") {
      document.documentElement.classList.add("dark");
    } else {
      document.documentElement.classList.remove("dark");
    }
  };

  return (
    <>
      {/* Mobile Top Navbar - High Contrast */}
      <div className="fixed left-0 right-0 top-0 z-50 flex h-16 items-center justify-between border-b border-slate-800 bg-[#070A12] px-5 lg:hidden">
        <Link href="/" className="flex items-center gap-3 text-sm font-extrabold text-white">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-blue-600 to-purple-650 shadow-md">
            <Bot className="h-4.5 w-4.5 text-white" />
          </div>
          <span className="font-extrabold text-white">Bankme Studio</span>
        </Link>
        <button 
          onClick={() => setIsOpen((value) => !value)} 
          className="rounded-xl border border-slate-700 bg-slate-800 px-3.5 py-1.5 text-xs font-bold text-slate-200 hover:bg-slate-700 transition"
        >
          Menu
        </button>
      </div>

      {/* Mobile Sidebar Overlay */}
      {isOpen && (
        <button 
          aria-label="Close menu" 
          onClick={() => setIsOpen(false)} 
          className="fixed inset-0 z-40 bg-black/50 backdrop-blur-sm lg:hidden animate-in fade-in duration-200" 
        />
      )}

      {/* Main Sidebar Shell (Fixed 260px - Always Cinematic Dark) */}
      <aside className={`fixed left-0 top-0 z-50 flex h-screen w-[260px] flex-col border-r border-slate-850 bg-[#070A12] transition-transform duration-200 lg:translate-x-0 ${isOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"}`}>
        
        {/* Logo Block */}
        <div className="p-6">
          <Link href="/" className="flex items-center gap-3 group">
            <div className="relative flex h-11 w-11 items-center justify-center rounded-2xl bg-gradient-to-br from-blue-600 via-purple-600 to-cyan-500 shadow-lg shadow-blue-500/20 group-hover:scale-102 transition duration-200 flex-shrink-0">
              <Bot className="h-5.5 w-5.5 text-white" />
              <span className="absolute -right-0.5 -top-0.5 h-3 w-3 rounded-full border-2 border-[#070A12] bg-emerald-500 animate-pulse" />
            </div>
            <div className="text-left">
              <span className="block text-base font-extrabold tracking-tight text-white font-sans">Bankme Studio</span>
              <span className="text-[10px] font-extrabold text-blue-400 uppercase tracking-widest block mt-0.5">AI Creator Pro</span>
            </div>
          </Link>
        </div>

        {/* Workspace Switcher */}
        <div className="px-5 mb-5">
          <div className="flex items-center justify-between rounded-xl bg-[#161D2F] border border-slate-800 p-2.5 px-3 text-xs font-bold text-slate-200 hover:bg-[#1E293B] transition duration-150 cursor-pointer">
            <div className="flex items-center gap-2 min-w-0">
              <Workflow className="w-4 h-4 text-blue-400 flex-shrink-0" />
              <span className="truncate">Personal Workspace</span>
            </div>
            <ChevronDown className="w-3.5 h-3.5 text-slate-400 flex-shrink-0" />
          </div>
        </div>

        {/* Navigation Groups */}
        <nav className="flex-1 space-y-6 px-3.5 overflow-y-auto">
          {/* Group 1: Studio */}
          <div>
            <p className="mb-2.5 px-4.5 text-[10px] font-extrabold uppercase tracking-widest text-slate-500 font-sans">Studio</p>
            <ul className="space-y-1">
              {studioItems.map((item) => {
                const isActive = pathname === item.href;
                return (
                  <li key={item.href}>
                    <Link
                      id={`nav-${item.label.toLowerCase().replaceAll(" ", "-")}`}
                      href={item.href}
                      className={`group flex items-center gap-3 rounded-xl px-4.5 py-2.5 text-xs font-bold transition-all duration-150 relative ${
                        isActive
                          ? "bg-white/10 text-white border border-white/10"
                          : "text-slate-400 border border-transparent hover:bg-white/5 hover:text-white"
                      }`}
                      style={{ height: "42px" }}
                    >
                      <item.icon className="h-4.5 w-4.5" />
                      <span className="flex-1 tracking-wide text-left">{item.label}</span>
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>

          {/* Group 2: Content */}
          <div>
            <p className="mb-2.5 px-4.5 text-[10px] font-extrabold uppercase tracking-widest text-slate-500 font-sans">Content</p>
            <ul className="space-y-1">
              {contentItems.map((item) => {
                const isActive = pathname === item.href;
                return (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      className={`group flex w-full items-center gap-3 rounded-xl px-4.5 py-2.5 text-xs font-bold transition-all duration-150 relative ${
                        isActive 
                          ? "bg-white/10 text-white border border-white/10" 
                          : "text-slate-400 border border-transparent hover:bg-white/5 hover:text-white"
                      }`}
                      style={{ height: "42px" }}
                    >
                      <item.icon className="h-4.5 w-4.5" />
                      <span className="flex-1 tracking-wide text-left">{item.label}</span>
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>

          {/* Group 3: System */}
          <div>
            <p className="mb-2.5 px-4.5 text-[10px] font-extrabold uppercase tracking-widest text-slate-500 font-sans">System</p>
            <ul className="space-y-1">
              {systemItems.map((item) => {
                const isActive = pathname === item.href;
                return (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      className={`group flex w-full items-center gap-3 rounded-xl px-4.5 py-2.5 text-xs font-bold transition-all duration-150 relative ${
                        isActive 
                          ? "bg-white/10 text-white border border-white/10" 
                          : "text-slate-400 border border-transparent hover:bg-white/5 hover:text-white"
                      }`}
                      style={{ height: "42px" }}
                    >
                      <item.icon className="h-4.5 w-4.5" />
                      <span className="flex-1 tracking-wide text-left">{item.label}</span>
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        </nav>

        {/* Footer Info Area */}
        <div className="p-4 border-t border-slate-800 space-y-4">
          {/* Engine Online Card */}
          <div className="rounded-2xl border border-slate-800 bg-[#161D2F] p-4 text-left relative overflow-hidden group">
            <div className="absolute right-0 top-0 h-16 w-16 bg-blue-500/5 blur-xl rounded-full pointer-events-none" />
            <div className="flex items-center gap-2 text-[10px] font-extrabold text-blue-400 uppercase tracking-widest">
              <span className="h-2 w-2 rounded-full bg-emerald-500 animate-pulse flex-shrink-0" />
              Engine Online
            </div>
            <p className="mt-2 text-[10px] leading-relaxed text-slate-300 font-bold">
              FFmpeg, Whisper, Piper & XTTSv2 are active. Processing engine operational.
            </p>
          </div>

          {/* User Card */}
          <div className="flex items-center gap-3 rounded-2xl bg-[#161D2F] border border-slate-800 px-3.5 py-2.5 justify-between">
            <div className="flex items-center gap-3 min-w-0">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-blue-600 to-purple-600 text-xs font-extrabold text-white font-sans shadow-md flex-shrink-0">
                H
              </div>
              <div className="min-w-0 flex-1 text-left">
                <p className="truncate text-xs font-bold text-white leading-none">Huy súc vật</p>
                <p className="text-[10px] font-extrabold text-slate-450 uppercase tracking-widest mt-1.5 leading-none">Creator Space</p>
              </div>
            </div>
            <button 
              onClick={toggleTheme}
              className="p-2 rounded-xl bg-[#242E42] border border-slate-700 text-slate-350 hover:text-white hover:bg-slate-700 transition-colors flex-shrink-0 shadow-sm"
              title={theme === "dark" ? "Chuyển sang Giao diện Sáng" : "Chuyển sang Giao diện Tối"}
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>
        </div>

      </aside>
    </>
  );
}
