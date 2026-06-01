import { NextResponse } from "next/server";

const queue = [
  { id: "pub-001", title: "Movie recap final", platform: "TikTok", account: "@bankme.creator", status: "scheduled", schedule: "Tonight 20:00", hashtags: ["#reviewphim", "#viral", "#fyp"] },
  { id: "pub-002", title: "Travel short dubbed", platform: "YouTube", account: "Bankme Shorts", status: "ready", schedule: "Manual upload", hashtags: ["#shorts", "#travel"] },
  { id: "pub-003", title: "Product demo VI", platform: "Facebook", account: "Bankme Page", status: "draft", schedule: "Tomorrow 09:30", hashtags: ["#demo", "#ai"] },
];

const accounts = [
  { platform: "TikTok", account: "@bankme.creator", status: "connected" },
  { platform: "YouTube", account: "Bankme Shorts", status: "connected" },
  { platform: "Facebook", account: "Bankme Page", status: "needs_login" },
  { platform: "Instagram", account: "@bankme.reels", status: "not_connected" },
];

export async function GET() {
  return NextResponse.json({ queue, accounts });
}
