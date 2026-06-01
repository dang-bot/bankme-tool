import { NextRequest, NextResponse } from "next/server";
import { readFile, writeFile } from "fs/promises";
import path from "path";
import { spawn } from "child_process";

const BANKME_ROOT = path.resolve(process.cwd(), "..");
const PROCESSED_DIR = path.join(BANKME_ROOT, "data", "processed");
const JOBS_DIR = path.join(BANKME_ROOT, "data", "jobs");
const PYTHON = path.join(BANKME_ROOT, "venv", "Scripts", "python.exe");

// Helper to parse SRT format to JSON
function parseSRT(srtContent: string) {
  const normalized = srtContent.replace(/\r\n/g, "\n");
  const blocks = normalized.split(/\n\s*\n/);
  const segments = [];

  for (const block of blocks) {
    const lines = block.trim().split("\n");
    if (lines.length < 2) continue;

    const index = parseInt(lines[0]);
    const timingLine = lines[1];
    const text = lines.slice(2).join("\n");

    const timingMatch = timingLine.match(/(\d{2}:\d{2}:\d{2}[,\.]\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2}[,\.]\d{3})/);
    if (!timingMatch) continue;

    segments.push({
      index: isNaN(index) ? segments.length + 1 : index,
      start: timingMatch[1].replace(",", "."),
      end: timingMatch[2].replace(",", "."),
      text,
    });
  }

  return segments;
}

// Helper to compose JSON back to SRT
function composeSRT(segments: any[]) {
  return segments
    .map((seg, i) => {
      const idx = seg.index || (i + 1);
      const start = seg.start.replace(".", ",");
      const end = seg.end.replace(".", ",");
      return `${idx}\n${start} --> ${end}\n${seg.text}\n`;
    })
    .join("\n");
}

export async function GET(
  _req: NextRequest,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  const safeId = id.replace(/[^a-zA-Z0-9_-]/g, "");
  if (!safeId) return NextResponse.json({ error: "Invalid job id" }, { status: 400 });

  const jobFolder = path.join(PROCESSED_DIR, safeId);
  const srtFiles = ["translated_vi_sync.srt", "translated_vi.srt", "original.srt"];

  for (const file of srtFiles) {
    const srtPath = path.join(jobFolder, file);
    try {
      const content = await readFile(srtPath, "utf-8");
      const segments = parseSRT(content);
      return NextResponse.json({ segments, fileUsed: file });
    } catch {
      // Continue to fallback srt files
    }
  }

  return NextResponse.json({ segments: [], message: "No subtitle file available yet" });
}

export async function POST(
  req: NextRequest,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  const safeId = id.replace(/[^a-zA-Z0-9_-]/g, "");
  if (!safeId) return NextResponse.json({ error: "Invalid job id" }, { status: 400 });

  try {
    const body = await req.json();
    const { segments, triggerAction } = body;

    if (!Array.isArray(segments)) {
      return NextResponse.json({ error: "Segments must be an array" }, { status: 400 });
    }

    const jobFolder = path.join(PROCESSED_DIR, safeId);
    const srtPath = path.join(jobFolder, "translated_vi_sync.srt");
    
    // Save the new SRT file
    const srtContent = composeSRT(segments);
    await writeFile(srtPath, srtContent, "utf-8");

    // Also write it to translated_vi.srt so fallback matches
    const mainSrtPath = path.join(jobFolder, "translated_vi.srt");
    await writeFile(mainSrtPath, srtContent, "utf-8");

    let actionStatus = "saved";

    // If the user wants to re-dub & re-render
    if (triggerAction === "redub") {
      const jobPath = path.join(JOBS_DIR, `${safeId}.json`);
      const rawJob = await readFile(jobPath, "utf-8");
      const job = JSON.parse(rawJob);

      // Re-trigger python run_full.py with skip-translate to use our newly saved subtitles!
      const args = [
        path.join(BANKME_ROOT, "run_full.py"),
        "--video-id", safeId,
        "--voice", job.voice || "auto",
        "--bgm-volume", job.bgmVolume || "0.15",
        "--voice-volume", job.voiceVolume || "1.6",
        "--skip-translate" // Crucial! Uses our edited translation
      ];

      // Reset job status to running from step 5 (TTS)
      job.status = "running";
      job.step = 5;
      job.stepName = "TTS";
      await writeFile(jobPath, JSON.stringify(job, null, 2));

      // Clear existing log file and start new stream
      const logPath = path.join(JOBS_DIR, `${safeId}.log`);
      await writeFile(logPath, "--- RE-STARTING DUBBING PIPELINE ---\n", "utf-8");

      const child = spawn(PYTHON, args, {
        cwd: BANKME_ROOT,
        env: { ...process.env, PYTHONIOENCODING: "utf-8", PYTHONUTF8: "1" },
      });

      child.stdout?.on("data", async (data: Buffer) => {
        const text = data.toString("utf-8");
        const appendFile = (await import("fs/promises")).appendFile;
        await appendFile(logPath, text).catch(() => {});

        const stepMatch = text.match(/\[(\d)\/7\]/);
        if (stepMatch) {
          const step = parseInt(stepMatch[1]);
          const stepNames: Record<number, string> = {
            5: "TTS",
            6: "Mix Audio",
            7: "Render",
          };
          try {
            const raw = await readFile(jobPath, "utf-8");
            const jobData = JSON.parse(raw);
            jobData.step = step;
            jobData.stepName = stepNames[step] || "Unknown";
            await writeFile(jobPath, JSON.stringify(jobData, null, 2));
          } catch {}
        }

        if (text.includes("HOÀN THÀNH")) {
          try {
            const raw = await readFile(jobPath, "utf-8");
            const jobData = JSON.parse(raw);
            jobData.status = "done";
            jobData.step = 7;
            jobData.stepName = "Render";
            jobData.completedAt = new Date().toISOString();
            await writeFile(jobPath, JSON.stringify(jobData, null, 2));
          } catch {}
        }
      });

      child.stderr?.on("data", async (data: Buffer) => {
        const appendFile = (await import("fs/promises")).appendFile;
        await appendFile(logPath, data.toString("utf-8")).catch(() => {});
      });

      child.on("exit", async (code) => {
        if (code !== 0) {
          try {
            const raw = await readFile(jobPath, "utf-8");
            const jobData = JSON.parse(raw);
            jobData.status = "error";
            jobData.exitCode = code;
            await writeFile(jobPath, JSON.stringify(jobData, null, 2));
          } catch {}
        }
      });

      actionStatus = "triggered-redub";
    }

    return NextResponse.json({ success: true, status: actionStatus });
  } catch (error: any) {
    return NextResponse.json({ error: error.message }, { status: 500 });
  }
}
