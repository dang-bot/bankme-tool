import { NextRequest, NextResponse } from "next/server";
import { spawn } from "child_process";
import { writeFile, mkdir, appendFile } from "fs/promises";
import path from "path";
import { randomUUID } from "crypto";

const BANKME_ROOT = path.resolve(process.cwd(), "..");
const PYTHON = path.join(BANKME_ROOT, "venv", "Scripts", "python.exe");
const PIPELINE = path.join(BANKME_ROOT, "run_full.py");
const DOWNLOADS_DIR = path.join(BANKME_ROOT, "data", "downloads");
const JOBS_DIR = path.join(BANKME_ROOT, "data", "jobs");

export async function POST(req: NextRequest) {
  try {
    const formData = await req.formData();
    const url = formData.get("url") as string | null;
    const videoFile = formData.get("video") as File | null;
    const voice = (formData.get("voice") as string) || "auto";
    const bgmVolume = formData.get("bgm_volume") || "0.15";
    const voiceVolume = formData.get("voice_volume") || "1.6";

    const args: string[] = [PIPELINE];

    if (videoFile) {
      // Upload mode: save file to data/downloads then use --video-id
      await mkdir(DOWNLOADS_DIR, { recursive: true });
      const videoId = `upload_${Date.now()}`;
      const savePath = path.join(DOWNLOADS_DIR, `${videoId}.mp4`);

      const buffer = Buffer.from(await videoFile.arrayBuffer());
      await writeFile(savePath, buffer);

      args.push("--video-id", videoId);
    } else if (url) {
      args.push(url);
    } else {
      return NextResponse.json(
        { error: "URL or video file required" },
        { status: 400 }
      );
    }

    // Add options
    args.push("--voice", voice);
    args.push("--bgm-volume", bgmVolume.toString());
    args.push("--voice-volume", voiceVolume.toString());

    // Generate job ID
    const jobId = randomUUID();

    // Create jobs directory and log file
    await mkdir(JOBS_DIR, { recursive: true });
    const jobFile = path.join(JOBS_DIR, `${jobId}.json`);
    await writeFile(
      jobFile,
      JSON.stringify({
        id: jobId,
        url: url || null,
        uploaded: !!videoFile,
        voice,
        bgmVolume,
        voiceVolume,
        status: "running",
        step: 1,
        stepName: "Download",
        startedAt: new Date().toISOString(),
        log: [],
      })
    );

    // Spawn pipeline process
    const child = spawn(PYTHON, args, {
      cwd: BANKME_ROOT,
      env: { ...process.env, PYTHONIOENCODING: "utf-8", PYTHONUTF8: "1" },
    });

    // Track progress by parsing stdout
    const logPath = path.join(JOBS_DIR, `${jobId}.log`);

    child.stdout?.on("data", async (data: Buffer) => {
      const text = data.toString("utf-8");
      await appendFile(logPath, text).catch(() => {});

      // Parse step from output
      const stepMatch = text.match(/\[(\d)\/7\]/);
      if (stepMatch) {
        const step = parseInt(stepMatch[1]);
        const stepNames: Record<number, string> = {
          1: "Download",
          2: "Separate Audio",
          3: "Speech-to-Text",
          4: "Translate",
          5: "TTS",
          6: "Mix Audio",
          7: "Render",
        };
        const jobData = JSON.parse(
          await import("fs/promises").then((fs) => fs.readFile(jobFile, "utf-8"))
        );
        jobData.step = step;
        jobData.stepName = stepNames[step] || "Unknown";
        await writeFile(jobFile, JSON.stringify(jobData));
      }

      // Check completion
      if (text.includes("HOÀN THÀNH")) {
        const jobData = JSON.parse(
          await import("fs/promises").then((fs) => fs.readFile(jobFile, "utf-8"))
        );
        jobData.status = "done";
        jobData.step = 7;
        jobData.stepName = "Render";
        jobData.completedAt = new Date().toISOString();
        await writeFile(jobFile, JSON.stringify(jobData));
      }
    });

    child.stderr?.on("data", async (data: Buffer) => {
      await appendFile(logPath, data.toString("utf-8")).catch(() => {});
    });

    child.on("exit", async (code) => {
      if (code !== 0) {
        try {
          const { readFile: rf } = await import("fs/promises");
          const jobData = JSON.parse(await rf(jobFile, "utf-8"));
          jobData.status = "error";
          jobData.exitCode = code;
          await writeFile(jobFile, JSON.stringify(jobData));
        } catch {}
      }
    });

    return NextResponse.json({
      job_id: jobId,
      status: "started",
      message: "Pipeline started",
    });
  } catch (error: unknown) {
    const message = error instanceof Error ? error.message : "Unknown error";
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
