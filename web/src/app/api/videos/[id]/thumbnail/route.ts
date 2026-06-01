import { NextRequest, NextResponse } from "next/server";
import { existsSync, readFileSync } from "fs";
import { execSync } from "child_process";
import path from "path";

const BANKME_ROOT = path.resolve(process.cwd(), "..");
const OUTPUT_DIR = path.join(BANKME_ROOT, "data", "output");
const THUMBS_DIR = path.join(BANKME_ROOT, "data", "thumbnails");

export async function GET(
  req: NextRequest,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  const videoPath = path.join(OUTPUT_DIR, `${id}_FINAL.mp4`);
  const thumbPath = path.join(THUMBS_DIR, `${id}.jpg`);

  // Return cached thumbnail if exists
  if (existsSync(thumbPath)) {
    const data = readFileSync(thumbPath);
    return new NextResponse(data, {
      headers: {
        "Content-Type": "image/jpeg",
        "Cache-Control": "public, max-age=86400",
      },
    });
  }

  // Generate thumbnail using ffmpeg
  if (!existsSync(videoPath)) {
    return NextResponse.json({ error: "Video not found" }, { status: 404 });
  }

  try {
    // Ensure thumbnails directory exists
    const { mkdirSync } = await import("fs");
    mkdirSync(THUMBS_DIR, { recursive: true });

    // Extract frame at 2 seconds (or 1s for short videos)
    execSync(
      `ffmpeg -y -ss 2 -i "${videoPath}" -vframes 1 -q:v 4 -vf "scale=480:-1" "${thumbPath}"`,
      { timeout: 10000, stdio: "pipe" }
    );

    if (existsSync(thumbPath)) {
      const data = readFileSync(thumbPath);
      return new NextResponse(data, {
        headers: {
          "Content-Type": "image/jpeg",
          "Cache-Control": "public, max-age=86400",
        },
      });
    }
  } catch {
    // Fallback: try at 0 seconds
    try {
      execSync(
        `ffmpeg -y -ss 0 -i "${videoPath}" -vframes 1 -q:v 4 -vf "scale=480:-1" "${thumbPath}"`,
        { timeout: 10000, stdio: "pipe" }
      );
      if (existsSync(thumbPath)) {
        const data = readFileSync(thumbPath);
        return new NextResponse(data, {
          headers: {
            "Content-Type": "image/jpeg",
            "Cache-Control": "public, max-age=86400",
          },
        });
      }
    } catch {}
  }

  return NextResponse.json({ error: "Failed to generate thumbnail" }, { status: 500 });
}
