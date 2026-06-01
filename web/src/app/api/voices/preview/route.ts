import { NextRequest, NextResponse } from "next/server";
import { createReadStream, statSync, existsSync, mkdirSync } from "fs";
import path from "path";
import { Readable } from "stream";
import { execFile } from "child_process";
import { promisify } from "util";
import crypto from "crypto";

const execFileAsync = promisify(execFile);
const BANKME_ROOT = path.resolve(process.cwd(), "..");
const DATA_DIR = path.join(BANKME_ROOT, "data");
const CACHE_DIR = path.join(DATA_DIR, "scratch");

export async function GET(req: NextRequest) {
  const { searchParams } = new URL(req.url);
  const gender = searchParams.get("gender") || "female";
  const voice = searchParams.get("voice") || "auto";
  const text = searchParams.get("text") || "";

  // Make sure Cache directory exists
  if (!existsSync(CACHE_DIR)) {
    try {
      mkdirSync(CACHE_DIR, { recursive: true });
    } catch {}
  }

  // If no custom text is provided, stream the fallback pre-rendered voice clips
  if (!text.trim()) {
    let fileName = "female_test.wav";
    if (gender === "male" || voice.includes("NamMinh") || voice.includes("tran_thanh") || voice.includes("male")) {
      fileName = "male_test.wav";
    }
    const filePath = path.join(DATA_DIR, fileName);
    if (!existsSync(filePath)) {
      return NextResponse.json({ error: "Voice sample not found" }, { status: 404 });
    }
    try {
      const fileStat = statSync(filePath);
      const stream = createReadStream(filePath);
      const webStream = Readable.toWeb(stream) as ReadableStream;
      return new NextResponse(webStream, {
        headers: {
          "Content-Length": fileStat.size.toString(),
          "Content-Type": "audio/wav",
          "Accept-Ranges": "bytes",
        },
      });
    } catch {
      return NextResponse.json({ error: "Failed to stream sample audio" }, { status: 500 });
    }
  }

  // Generate dynamic Edge-TTS voice synthesis for custom user text input
  try {
    const pitch = searchParams.get("pitch") || "0";
    const rate = searchParams.get("rate") || "1.0";
    
    const pitchHz = `${parseInt(pitch) >= 0 ? '+' : ''}${parseInt(pitch) * 10}Hz`;
    const ratePercent = `${parseFloat(rate) >= 1 ? '+' : ''}${Math.round((parseFloat(rate) - 1) * 100)}%`;

    const isPiper = voice.startsWith("piper:") || voice.includes("my_tam") || voice.includes("ngoc_ngan") || voice.includes("tran_thanh") || voice.includes("viet_thao");
    const ext = isPiper ? "wav" : "mp3";
    const textHash = crypto.createHash("md5").update(`${voice}_${pitchHz}_${ratePercent}_${text}`).digest("hex");
    const tempFileName = `tts_${textHash}.${ext}`;
    const tempFilePath = path.join(CACHE_DIR, tempFileName);

    // If cache file doesn't exist, synthesize it using Python edge-tts Communicator / Piper
    if (!existsSync(tempFilePath)) {
      const pythonExe = path.join(BANKME_ROOT, "venv", "Scripts", "python.exe");
      const scriptPath = path.join(BANKME_ROOT, "src", "voice", "preview_tts.py");
      
      // Execute Python directly with arguments array to avoid Windows cmd.exe escaping syntax issues
      await execFileAsync(pythonExe, [
        scriptPath,
        "--text", text,
        "--voice", voice,
        "--pitch", pitchHz,
        "--rate", ratePercent,
        "--output", tempFilePath
      ], {
        cwd: BANKME_ROOT
      });
    }

    if (!existsSync(tempFilePath)) {
      throw new Error("Synthesis output file was not created");
    }

    const fileStat = statSync(tempFilePath);
    const stream = createReadStream(tempFilePath);
    const webStream = Readable.toWeb(stream) as ReadableStream;

    return new NextResponse(webStream, {
      headers: {
        "Content-Length": fileStat.size.toString(),
        "Content-Type": isPiper ? "audio/wav" : "audio/mpeg",
        "Accept-Ranges": "bytes",
      },
    });
  } catch (err: any) {
    console.error("Voice synthesis failed:", err);
    return NextResponse.json({ error: `Synthesis failed: ${err.message}` }, { status: 500 });
  }
}
