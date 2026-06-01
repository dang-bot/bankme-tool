import { NextResponse } from "next/server";
import { readdir, stat, readFile } from "fs/promises";
import path from "path";

const BANKME_ROOT = path.resolve(process.cwd(), "..");
const OUTPUT_DIR = path.join(BANKME_ROOT, "data", "output");
const DOWNLOADS_DIR = path.join(BANKME_ROOT, "data", "downloads");

export async function GET() {
  try {
    const files = await readdir(OUTPUT_DIR);
    const videos = [];

    for (const file of files) {
      if (!file.endsWith("_FINAL.mp4")) continue;

      const videoId = file.replace("_FINAL.mp4", "");
      const filePath = path.join(OUTPUT_DIR, file);
      const fileStat = await stat(filePath);

      // Try to get info from .info.json
      let title = videoId;
      let platform = "Unknown";
      let duration = "";

      const infoPath = path.join(DOWNLOADS_DIR, `${videoId}.info.json`);
      try {
        const infoRaw = await readFile(infoPath, "utf-8");
        const info = JSON.parse(infoRaw);
        title = info.title || info.fulltitle || videoId;
        platform = info.extractor_key || info.extractor || "Unknown";
        duration = info.duration
          ? `${Math.floor(info.duration / 60)}:${String(info.duration % 60).padStart(2, "0")}`
          : "";
      } catch {
        // No info file
      }

      videos.push({
        id: videoId,
        title,
        platform,
        duration,
        size: `${(fileStat.size / 1024 / 1024).toFixed(1)} MB`,
        date: fileStat.mtime.toISOString().split("T")[0],
        outputPath: `/api/videos/${videoId}/stream`,
      });
    }

    // Sort by date descending
    videos.sort((a, b) => b.date.localeCompare(a.date));

    return NextResponse.json({ videos });
  } catch {
    return NextResponse.json({ videos: [] });
  }
}
