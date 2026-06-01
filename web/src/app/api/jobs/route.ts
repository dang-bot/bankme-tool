import { NextResponse } from "next/server";
import { readdir, readFile } from "fs/promises";
import path from "path";

const BANKME_ROOT = path.resolve(process.cwd(), "..");
const JOBS_DIR = path.join(BANKME_ROOT, "data", "jobs");

export async function GET() {
  try {
    const files = await readdir(JOBS_DIR);
    const jobs = [];

    for (const file of files) {
      if (!file.endsWith(".json")) continue;
      try {
        const raw = await readFile(path.join(JOBS_DIR, file), "utf-8");
        jobs.push(JSON.parse(raw));
      } catch {}
    }

    // Sort by startedAt descending
    jobs.sort(
      (a, b) =>
        new Date(b.startedAt).getTime() - new Date(a.startedAt).getTime()
    );

    return NextResponse.json({ jobs });
  } catch {
    return NextResponse.json({ jobs: [] });
  }
}
