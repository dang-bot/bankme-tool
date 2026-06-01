import { NextResponse } from "next/server";
import { access } from "fs/promises";
import path from "path";

const BANKME_ROOT = path.resolve(process.cwd(), "..");

const checks = [
  { key: "venv", label: "Python virtual environment", path: path.join(BANKME_ROOT, "venv", "Scripts", "python.exe"), required: true },
  { key: "pipeline", label: "Pipeline runner", path: path.join(BANKME_ROOT, "run_full.py"), required: true },
  { key: "downloads", label: "Downloads directory", path: path.join(BANKME_ROOT, "data", "downloads"), required: false },
  { key: "jobs", label: "Jobs directory", path: path.join(BANKME_ROOT, "data", "jobs"), required: false },
  { key: "output", label: "Output directory", path: path.join(BANKME_ROOT, "data", "output"), required: false },
  { key: "models", label: "Models directory", path: path.join(BANKME_ROOT, "models"), required: false },
  { key: "env", label: "Environment config", path: path.join(BANKME_ROOT, ".env"), required: false },
];

async function exists(targetPath: string) {
  try {
    await access(targetPath);
    return true;
  } catch {
    return false;
  }
}

export async function GET() {
  const items = await Promise.all(
    checks.map(async (check) => {
      const ok = await exists(check.path);
      return {
        ...check,
        path: check.path.replace(BANKME_ROOT, "<root>"),
        status: ok ? "ok" : check.required ? "missing" : "warning",
      };
    })
  );

  const okCount = items.filter((item) => item.status === "ok").length;
  const missingCount = items.filter((item) => item.status === "missing").length;

  return NextResponse.json({
    root: BANKME_ROOT,
    ok: missingCount === 0,
    score: Math.round((okCount / items.length) * 100),
    items,
  });
}
