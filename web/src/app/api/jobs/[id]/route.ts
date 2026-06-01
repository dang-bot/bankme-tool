import { NextRequest, NextResponse } from "next/server";
import { readFile } from "fs/promises";
import path from "path";

const BANKME_ROOT = path.resolve(process.cwd(), "..");
const JOBS_DIR = path.join(BANKME_ROOT, "data", "jobs");

export async function GET(
  _req: NextRequest,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  const safeId = id.replace(/[^a-zA-Z0-9_-]/g, "");

  if (!safeId) {
    return NextResponse.json({ error: "Invalid job id" }, { status: 400 });
  }

  try {
    const jobPath = path.join(JOBS_DIR, `${safeId}.json`);
    const logPath = path.join(JOBS_DIR, `${safeId}.log`);
    const rawJob = await readFile(jobPath, "utf-8");
    const job = JSON.parse(rawJob);

    let log = "";
    try {
      log = await readFile(logPath, "utf-8");
    } catch {
      log = "Log file is not available yet.";
    }

    return NextResponse.json({ job, log });
  } catch {
    return NextResponse.json({ error: "Job not found" }, { status: 404 });
  }
}
