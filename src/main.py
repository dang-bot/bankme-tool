from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from loguru import logger

from src.models.database import engine, Base
from src.downloader.router import router as downloader_router
from src.audio.router import router as audio_router
from src.translation.router import router as translation_router
from src.voice.router import router as voice_router
from src.renderer.router import router as renderer_router
from src.publisher.router import router as publisher_router
from src.pipeline_router import router as pipeline_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Bankme Tool starting up...")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    logger.info("Bankme Tool shutting down...")


app = FastAPI(
    title="Bankme All-In-One Video Tool",
    description="Tự động hóa 100% quy trình khai thác video Re-up & Localization",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(downloader_router, prefix="/api/download", tags=["Downloader"])
app.include_router(audio_router, prefix="/api/audio", tags=["Audio Processing"])
app.include_router(translation_router, prefix="/api/translate", tags=["Translation"])
app.include_router(voice_router, prefix="/api/voice", tags=["Voice Clone"])
app.include_router(renderer_router, prefix="/api/render", tags=["Renderer"])
app.include_router(publisher_router, prefix="/api/publish", tags=["Publisher"])
app.include_router(pipeline_router, prefix="/api/pipeline", tags=["Pipeline"])


@app.get("/")
async def root():
    return {"status": "running", "app": "Bankme All-In-One Video Tool v1.0"}


@app.get("/health")
async def health():
    return {"status": "healthy"}
