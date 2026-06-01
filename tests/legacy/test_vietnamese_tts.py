"""Test Vietnamese TTS with proper diacritics"""
import sys
sys.stdout.reconfigure(encoding='utf-8')

# Test text with full Vietnamese diacritics
test_text = """Ăn từ từ thôi. Hôm nay để tôi rửa bát. Đúng thế! 
Để tôi rửa đi. Ngoan lắm. Cảm ơn em. Ngon quá đi! 
Món này tuyệt vời. Thêm chút nữa nào. Không có gì đâu. Không sao."""

print("Testing Edge-TTS with Vietnamese diacritics...")
print(f"Text: {test_text}")

import asyncio
from edge_tts import Communicate

async def test_speak():
    # Use a good Vietnamese voice
    voice = "vi-VN-HoaiMyNeural"  # Female voice, good for Vietnamese
    communicate = Communicate(test_text, voice)
    await communicate.save("data/output/test_vietnamese.mp3")
    print("Saved: data/output/test_vietnamese.mp3")
    
    # Also test with male voice
    voice2 = "vi-VN-NamMinhNeural"
    communicate2 = Communicate(test_text, voice2)
    await communicate2.save("data/output/test_vietnamese_male.mp3")
    print("Saved: data/output/test_vietnamese_male.mp3")

asyncio.run(test_speak())
print("Done! Test the MP3 files to check if diacritics are pronounced correctly.")
