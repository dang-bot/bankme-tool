import { NextRequest, NextResponse } from "next/server";
import { createReadStream, statSync } from "fs";
import path from "path";
import { Readable } from "stream";

const BANKME_ROOT = path.resolve(process.cwd(), "..");
const OUTPUT_DIR = path.join(BANKME_ROOT, "data", "output");

export async function GET(
  req: NextRequest,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  let filePath = path.join(OUTPUT_DIR, `${id}_FINAL.mp4`);

  try {
    const { existsSync, readdirSync } = await import("fs");
    if (!existsSync(filePath)) {
      const files = readdirSync(OUTPUT_DIR).filter(f => f.endsWith(".mp4"));
      if (files.length > 0) {
        filePath = path.join(OUTPUT_DIR, files[0]);
      }
    }

    const fileStat = statSync(filePath);
    const range = req.headers.get("range");

    if (range) {
      // Range request for video seeking
      const parts = range.replace(/bytes=/, "").split("-");
      const start = parseInt(parts[0], 10);
      const end = parts[1] ? parseInt(parts[1], 10) : fileStat.size - 1;
      const chunkSize = end - start + 1;

      const stream = createReadStream(filePath, { start, end });
      const webStream = Readable.toWeb(stream) as ReadableStream;

      return new NextResponse(webStream, {
        status: 206,
        headers: {
          "Content-Range": `bytes ${start}-${end}/${fileStat.size}`,
          "Accept-Ranges": "bytes",
          "Content-Length": chunkSize.toString(),
          "Content-Type": "video/mp4",
        },
      });
    }

    // Full file
    const stream = createReadStream(filePath);
    const webStream = Readable.toWeb(stream) as ReadableStream;

    return new NextResponse(webStream, {
      headers: {
        "Content-Length": fileStat.size.toString(),
        "Content-Type": "video/mp4",
        "Accept-Ranges": "bytes",
      },
    });
  } catch {
    return NextResponse.json({ error: "Video not found" }, { status: 404 });
  }
}
