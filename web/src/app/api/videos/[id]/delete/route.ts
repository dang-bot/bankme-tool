import { NextRequest, NextResponse } from "next/server";
import { unlink, rm } from "fs/promises";
import { existsSync } from "fs";
import path from "path";

const BANKME_ROOT = path.resolve(process.cwd(), "..");
const OUTPUT_DIR = path.join(BANKME_ROOT, "data", "output");
const DOWNLOADS_DIR = path.join(BANKME_ROOT, "data", "downloads");
const PROCESSED_DIR = path.join(BANKME_ROOT, "data", "processed");
const THUMBS_DIR = path.join(BANKME_ROOT, "data", "thumbnails");

export async function DELETE(
  req: NextRequest,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;

  const filesToDelete = [
    path.join(OUTPUT_DIR, `${id}_FINAL.mp4`),
    path.join(DOWNLOADS_DIR, `${id}.mp4`),
    path.join(DOWNLOADS_DIR, `${id}.info.json`),
    path.join(THUMBS_DIR, `${id}.jpg`),
  ];

  const dirsToDelete = [
    path.join(PROCESSED_DIR, id),
  ];

  let deleted = 0;

  // Delete files
  for (const file of filesToDelete) {
    if (existsSync(file)) {
      try {
        await unlink(file);
        deleted++;
      } catch {}
    }
  }

  // Delete processed directory
  for (const dir of dirsToDelete) {
    if (existsSync(dir)) {
      try {
        await rm(dir, { recursive: true, force: true });
        deleted++;
      } catch {}
    }
  }

  return NextResponse.json({
    success: true,
    deleted,
    message: `Deleted ${deleted} items for video ${id}`,
  });
}
