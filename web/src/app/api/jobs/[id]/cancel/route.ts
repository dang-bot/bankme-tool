import { NextRequest, NextResponse } from "next/server";
import { exec } from "child_process";
import { readFile, writeFile } from "fs/promises";
import path from "path";

const BANKME_ROOT = path.resolve(process.cwd(), "..");
const JOBS_DIR = path.join(BANKME_ROOT, "data", "jobs");

export async function POST(
  _req: NextRequest,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  const safeId = id.replace(/[^a-zA-Z0-9_-]/g, "");
  if (!safeId) return NextResponse.json({ error: "Invalid job id" }, { status: 400 });

  try {
    const jobPath = path.join(JOBS_DIR, `${safeId}.json`);
    const job = JSON.parse(await readFile(jobPath, "utf-8"));

    // Find and terminate python processes running this video_id or job ID
    // We execute a powershell command that finds the matching python processes and stops them.
    const powershellCmd = `powershell -Command "Get-CimInstance Win32_Process -Filter \\"Name = 'python.exe' AND CommandLine LIKE '%${safeId}%'\\" | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"`;

    exec(powershellCmd, async (err) => {
      if (err) {
        console.error("Error stopping python processes:", err);
      }
      
      // Also write cancelled status to the job JSON file
      job.status = "error";
      job.stepName = "Cancelled by user";
      job.completedAt = new Date().toISOString();
      await writeFile(jobPath, JSON.stringify(job, null, 2));
    });

    return NextResponse.json({ success: true, message: "Cancellation request sent" });
  } catch (error: any) {
    return NextResponse.json({ error: error.message }, { status: 500 });
  }
}
