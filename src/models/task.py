import enum
from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Enum, Text, JSON
from src.models.database import Base


class TaskStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    RETRYING = "retrying"


class TaskType(str, enum.Enum):
    DOWNLOAD = "download"
    VOCAL_SEPARATE = "vocal_separate"
    TRANSCRIBE = "transcribe"
    HARDSUB_REMOVE = "hardsub_remove"
    TRANSLATE = "translate"
    VOICE_CLONE = "voice_clone"
    MIX_AUDIO = "mix_audio"
    RENDER = "render"
    ANTI_COPYRIGHT = "anti_copyright"
    LIP_SYNC = "lip_sync"
    FRAME_INTERPOLATION = "frame_interpolation"
    VIRAL_CLIP = "viral_clip"
    UPLOAD = "upload"


class Task(Base):
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    video_id = Column(Integer, nullable=False)
    task_type = Column(Enum(TaskType), nullable=False)
    status = Column(Enum(TaskStatus), default=TaskStatus.PENDING)
    celery_task_id = Column(String(256))
    error_message = Column(Text)
    result = Column(JSON)
    retry_count = Column(Integer, default=0)
    max_retries = Column(Integer, default=3)
    created_at = Column(DateTime, default=datetime.utcnow)
    started_at = Column(DateTime)
    completed_at = Column(DateTime)
