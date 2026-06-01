from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Boolean, Enum
from src.models.database import Base
from src.models.video import VideoSource


class Channel(Base):
    __tablename__ = "channels"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source = Column(Enum(VideoSource), nullable=False)
    channel_url = Column(String(1024), nullable=False, unique=True)
    channel_name = Column(String(256))
    auto_download = Column(Boolean, default=False)
    last_checked_at = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)
