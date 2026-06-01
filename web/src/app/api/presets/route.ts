import { NextRequest, NextResponse } from "next/server";
import { readFile, writeFile } from "fs/promises";
import path from "path";

const BANKME_ROOT = path.resolve(process.cwd(), "..");
const PRESETS_FILE = path.join(BANKME_ROOT, "data", "presets.json");

const defaultPresets = [
  { label: "TikTok Dub VI", voice: "auto", bgm: "0.15", voiceVolume: "1.6" },
  { label: "YouTube Shorts", voice: "vi-VN-NamMinhNeural", bgm: "0.2", voiceVolume: "1.7" },
  { label: "Movie Recap", voice: "vi-VN-HoaiMyNeural", bgm: "0.12", voiceVolume: "1.8" },
  { label: "Sales Voiceover", voice: "vi-VN-NamMinhNeural", bgm: "0.08", voiceVolume: "2.0" },
];

export async function GET() {
  try {
    const raw = await readFile(PRESETS_FILE, "utf-8");
    return NextResponse.json({ presets: JSON.parse(raw) });
  } catch {
    // If presets.json doesn't exist yet, return defaults
    return NextResponse.json({ presets: defaultPresets });
  }
}

export async function POST(req: NextRequest) {
  try {
    const body = await req.json();
    const { presets } = body;

    if (!Array.isArray(presets)) {
      return NextResponse.json({ error: "Presets must be an array" }, { status: 400 });
    }

    const { mkdir } = await import("fs/promises");
    await mkdir(path.dirname(PRESETS_FILE), { recursive: true });
    await writeFile(PRESETS_FILE, JSON.stringify(presets, null, 2), "utf-8");

    return NextResponse.json({ success: true, presets });
  } catch (error: any) {
    return NextResponse.json({ error: error.message }, { status: 500 });
  }
}
