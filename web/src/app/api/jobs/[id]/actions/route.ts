import { NextRequest, NextResponse } from "next/server";
import { readFile, writeFile } from "fs/promises";
import path from "path";

const BANKME_ROOT = path.resolve(process.cwd(), "..");
const JOBS_DIR = path.join(BANKME_ROOT, "data", "jobs");

export async function POST(
  req: NextRequest,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  const safeId = id.replace(/[^a-zA-Z0-9_-]/g, "");
  const body = await req.json().catch(() => ({}));
  const action = body.action as "retry" | "mark-done" | "archive" | "delete";

  if (!safeId) return NextResponse.json({ error: "Invalid job id" }, { status: 400 });
  if (!action) return NextResponse.json({ error: "Missing action" }, { status: 400 });

  try {
    const jobPath = path.join(JOBS_DIR, `${safeId}.json`);
    const job = JSON.parse(await readFile(jobPath, "utf-8"));

    if (action === "mark-done") {
      job.status = "done";
      job.step = 7;
      job.stepName = "Render";
      job.completedAt = new Date().toISOString();
    }

    if (action === "archive") {
      job.archived = true;
      job.archivedAt = new Date().toISOString();
    }

    if (action === "retry") {
      job.retryRequested = true;
      job.retryRequestedAt = new Date().toISOString();
      job.status = job.url ? "running" : job.status;
      job.stepName = job.url ? "Retry requested" : job.stepName;
    }

    if (action === "delete") {
      const { unlink } = await import("fs/promises");
      await unlink(jobPath).catch(() => {});
      await unlink(path.join(JOBS_DIR, `${safeId}.log`)).catch(() => {});
      return NextResponse.json({ success: true, action: "delete" });
    }

    await writeFile(jobPath, JSON.stringify(job, null, 2));
    return NextResponse.json({ job, action });
  } catch {
    return NextResponse.json({ error: "Job not found" }, { status: 404 });
  }
}
