import enum
from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Enum, Text, Float
from src.models.database import Base


class VideoStatus(str, enum.Enum):
    PENDING = "pending"
    DOWNLOADING = "downloading"
    DOWNLOADED = "downloaded"
    PROCESSING_AUDIO = "processing_audio"
    TRANSCRIBING = "transcribing"
    HARDSUB_REMOVING = "hardsub_removing"
    TRANSLATING = "translating"
    VOICE_CLONING = "voice_cloning"
    MIXING_AUDIO = "mixing_audio"
    RENDERING = "rendering"
    ANTI_COPYRIGHT = "anti_copyright"
    LIP_SYNC = "lip_sync"
    FRAME_INTERPOLATION = "frame_interpolation"
    VIP_CLIP_PROCESSING = "vip_clip_processing"
    UPLOADING = "uploading"
    COMPLETED = "completed"
    FAILED = "failed"


class VideoSource(str, enum.Enum):
    DOUYIN = "douyin"
    BILIBILI = "bilibili"
    KUAISHOU = "kuaishou"


class Video(Base):
    __tablename__ = "videos"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source = Column(Enum(VideoSource), nullable=False)
    source_url = Column(String(1024), nullable=False)
    source_id = Column(String(256), unique=True, nullable=False)
    title = Column(String(512))
    description = Column(Text)
    duration = Column(Float)  # seconds
    status = Column(Enum(VideoStatus), default=VideoStatus.PENDING)
    error_message = Column(Text)

    # File paths
    original_file = Column(String(1024))
    vocal_file = Column(String(1024))
    bgm_file = Column(String(1024))
    srt_original = Column(String(1024))
    srt_translated = Column(String(1024))
    voice_cloned_file = Column(String(1024))
    output_file = Column(String(1024))

    # Metadata
    channel_id = Column(Integer)
    target_language = Column(String(10), default="vi")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
