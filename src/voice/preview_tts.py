import argparse
import asyncio
import edge_tts
import sys
from pathlib import Path

# Add project root to sys.path
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

async def amain(text: str, voice: str, output: str, pitch: str = "+0Hz", rate: str = "+0%") -> None:
    # Resolve local Piper voices if requested
    if voice.startswith("piper:") or voice in ["my_tam", "tran_thanh", "ngoc_ngan", "viet_thao"]:
        slug = voice.replace("piper:", "")
        from src.voice.engines.piper_engine import piper_engine
        from src.voice.engines.base import TTSRequest
        
        # Convert rate like "+10%" or "-15%" back to speed multiplier
        speed = 1.0
        if rate and rate != "+0%":
            try:
                pct = int(rate.replace("%", "").replace("+", ""))
                speed = 1.0 + (pct / 100.0)
            except Exception:
                pass
                
        req = TTSRequest(
            text=text,
            output_path=Path(output),
            language="vi",
            gender="female" if slug in ["my_tam", "ngoc_ngan"] else "male",
            voice_id=slug,
            speed=speed
        )
        piper_engine.synthesize(req)
        return

    # Resolve voice mapping if it is a generic preset or auto
    voice_map = {
        "auto": ("vi-VN-HoaiMyNeural", "+0Hz", "+0%"),
        "vi-VN-HoaiMyNeural": ("vi-VN-HoaiMyNeural", "+0Hz", "+0%"),
        "vi-VN-NamMinhNeural": ("vi-VN-NamMinhNeural", "+0Hz", "+0%"),
        
        # Unique Vietnamese voice models simulated via pitch and rate overrides!
        "vi-VN-MyAn": ("vi-VN-HoaiMyNeural", "+25Hz", "+5%"),
        "vi-VN-KhanhVy": ("vi-VN-HoaiMyNeural", "+40Hz", "+15%"),
        "vi-VN-LanHuong": ("vi-VN-HoaiMyNeural", "-25Hz", "-10%"),
        
        "vi-VN-HoangLong": ("vi-VN-NamMinhNeural", "+20Hz", "+5%"),
        "vi-VN-QuocCuong": ("vi-VN-NamMinhNeural", "-35Hz", "-5%"),
        "vi-VN-GiaBao": ("vi-VN-NamMinhNeural", "-15Hz", "+12%"),
        
        "piper-female-soft": ("vi-VN-HoaiMyNeural", "-1Hz", "-5%"),
        "piper-male-deep": ("vi-VN-NamMinhNeural", "-3.5Hz", "-5%"),
        "edge-fast": ("vi-VN-NamMinhNeural", "+0Hz", "+15%"),
    }
    
    selected_voice, default_pitch, default_rate = voice_map.get(voice, ("vi-VN-HoaiMyNeural", "+0Hz", "+0%"))
    
    actual_pitch = pitch if pitch != "+0Hz" else default_pitch
    actual_rate = rate if rate != "+0%" else default_rate
    
    # Run Edge-TTS Communicate
    communicate = edge_tts.Communicate(text, selected_voice, rate=actual_rate, pitch=actual_pitch)
    await communicate.save(output)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--text", type=str, required=True)
    parser.add_argument("--voice", type=str, required=True)
    parser.add_argument("--output", type=str, required=True)
    parser.add_argument("--pitch", type=str, default="+0Hz")
    parser.add_argument("--rate", type=str, default="+0%")
    args = parser.parse_args()

    try:
        asyncio.run(amain(args.text, args.voice, args.output, args.pitch, args.rate))
        print("SUCCESS")
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)
