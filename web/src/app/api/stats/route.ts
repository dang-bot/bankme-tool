import { NextResponse } from "next/server";
import { readdir, readFile, stat } from "fs/promises";
import path from "path";

const BANKME_ROOT = path.resolve(process.cwd(), "..");
const JOBS_DIR = path.join(BANKME_ROOT, "data", "jobs");
const OUTPUT_DIR = path.join(BANKME_ROOT, "data", "output");

interface JobRecord {
  id: string;
  status?: "running" | "done" | "error";
  step?: number;
  stepName?: string;
  startedAt?: string;
  completedAt?: string;
  voice?: string;
  url?: string | null;
}

async function readJobs() {
  try {
    const files = await readdir(JOBS_DIR);
    const jobs: JobRecord[] = [];
    for (const file of files) {
      if (!file.endsWith(".json")) continue;
      try {
        const raw = await readFile(path.join(JOBS_DIR, file), "utf-8");
        jobs.push(JSON.parse(raw));
      } catch {}
    }
    return jobs.sort((a, b) => new Date(b.startedAt || 0).getTime() - new Date(a.startedAt || 0).getTime());
  } catch {
    return [];
  }
}

async function getOutputStats() {
  try {
    const files = await readdir(OUTPUT_DIR);
    const mp4 = files.filter((file) => file.toLowerCase().endsWith(".mp4"));
    let totalBytes = 0;
    for (const file of mp4) {
      try {
        const info = await stat(path.join(OUTPUT_DIR, file));
        totalBytes += info.size;
      } catch {}
    }
    return { count: mp4.length, totalBytes };
  } catch {
    return { count: 0, totalBytes: 0 };
  }
}

function groupByDay(jobs: JobRecord[]) {
  const days = new Map<string, { date: string; count: number; done: number; error: number }>();
  for (const job of jobs) {
    const date = job.startedAt ? new Date(job.startedAt).toISOString().slice(0, 10) : "unknown";
    const item = days.get(date) || { date, count: 0, done: 0, error: 0 };
    item.count += 1;
    if (job.status === "done") item.done += 1;
    if (job.status === "error") item.error += 1;
    days.set(date, item);
  }
  return Array.from(days.values()).slice(0, 10);
}

export async function GET() {
  const jobs = await readJobs();
  const output = await getOutputStats();
  const done = jobs.filter((job) => job.status === "done").length;
  const running = jobs.filter((job) => job.status === "running").length;
  const error = jobs.filter((job) => job.status === "error").length;
  const total = jobs.length;

  return NextResponse.json({
    jobs: { total, done, running, error, successRate: total ? Math.round((done / total) * 100) : 0 },
    output: { ...output, totalSizeLabel: formatBytes(output.totalBytes) },
    activity: groupByDay(jobs),
    recent: jobs.slice(0, 6),
    pipeline: {
      averageStep: total ? Math.round(jobs.reduce((sum, job) => sum + (job.step || 0), 0) / total) : 0,
      queuePressure: running > 3 ? "high" : running > 0 ? "normal" : "idle",
    },
  });
}

function formatBytes(bytes: number) {
  if (!bytes) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  const index = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  return `${(bytes / Math.pow(1024, index)).toFixed(index === 0 ? 0 : 1)} ${units[index]}`;
}
