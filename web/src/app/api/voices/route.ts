import { NextResponse } from "next/server";

const voices = [
  { id: "vi-VN-HoaiMyNeural", name: "Hoài My", gender: "female", style: "Warm storyteller", useCase: "Kể chuyện, recap phim truyền cảm", quality: 96 },
  { id: "vi-VN-NamMinhNeural", name: "Nam Minh", gender: "male", style: "Confident narrator", useCase: "Review, phóng sự tài liệu", quality: 95 },
  
  // Premium local Piper celebrity models
  { id: "piper:my_tam", name: "Mỹ Tâm", gender: "female", style: "Celebrity Singer", useCase: "Giọng nữ trẻ trung, trong trẻo, ca sĩ Mỹ Tâm", quality: 95 },
  { id: "piper:tran_thanh", name: "Trấn Thành", gender: "male", style: "Celebrity MC", useCase: "Giọng nam hài hước, đa tài, MC Trấn Thành", quality: 94 },
  { id: "piper:ngoc_ngan", name: "Ngọc Ngạn", gender: "female", style: "Famous Storyteller", useCase: "Giọng đọc truyền cảm, MC Nguyễn Ngọc Ngạn kể chuyện", quality: 93 },
  { id: "piper:viet_thao", name: "Việt Thảo", gender: "male", style: "Overseas MC", useCase: "Giọng nam hải ngoại ấm áp, MC Việt Thảo", quality: 93 },
  
  // Custom high-quality pitch & rate transformed models
  { id: "vi-VN-MyAn", name: "Mỹ An", gender: "female", style: "Sweet & Crystal Clear", useCase: "Giọng nữ trẻ trung, trong trẻo ngọt ngào", quality: 93 },
  { id: "vi-VN-KhanhVy", name: "Khánh Vy", gender: "female", style: "Energetic Social", useCase: "Giọng nữ review nhanh, nhịp độ năng động", quality: 92 },
  { id: "vi-VN-LanHuong", name: "Lan Hương", gender: "female", style: "Soft & Calming", useCase: "Giọng nữ chậm rãi, đọc thơ, kể chuyện ngủ", quality: 91 },
  
  { id: "vi-VN-HoangLong", name: "Hoàng Long", gender: "male", style: "Youthful & Bright", useCase: "Giọng nam thanh niên, trẻ trung năng nổ", quality: 92 },
  { id: "vi-VN-QuocCuong", name: "Quốc Cường", gender: "male", style: "Deep & Authoritative", useCase: "Giọng nam trầm dày, MC sự kiện, quyền lực", quality: 94 },
  { id: "vi-VN-GiaBao", name: "Gia Bảo", gender: "male", style: "Fast Social Reviewer", useCase: "Giọng nam review công nghệ, tin tức nhịp nhanh", quality: 90 },

  { id: "auto", name: "Auto Diarize", gender: "mixed", style: "Multi-speaker matching", useCase: "Tách nhận dạng speaker tự động", quality: 89 }
];

export async function GET() {
  return NextResponse.json({ voices });
}
