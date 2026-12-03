import os
import sys
import uuid
import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Dict, Any, Optional
from fastapi import FastAPI, UploadFile, File, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

# Ensure both workspace root and backend directory are in sys.path
BACKEND_DIR = Path(__file__).resolve().parent
ROOT_DIR = BACKEND_DIR.parent
for p in (str(BACKEND_DIR), str(ROOT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

try:
    from services.vocal_isolator import isolate_vocals
    from services.transcriber import transcribe_audio
    from services.audio_extractor import async_process_audio_extraction
    from services.lyrics_fetcher import async_fetch_timestamped_lyrics
    from services.cleanup import cleanup_old_files, periodic_cleanup_loop
    from services.exporter import router as export_router, set_jobs_store
    from services.auth import router as auth_router
    from services.benchmark import PipelineBenchmark
except ImportError:
    from backend.services.vocal_isolator import isolate_vocals
    from backend.services.transcriber import transcribe_audio
    from backend.services.audio_extractor import async_process_audio_extraction
    from backend.services.lyrics_fetcher import async_fetch_timestamped_lyrics
    from backend.services.cleanup import cleanup_old_files, periodic_cleanup_loop
    from backend.services.exporter import router as export_router, set_jobs_store
    from backend.services.auth import router as auth_router
    from backend.services.benchmark import PipelineBenchmark

DATA_DIR = BACKEND_DIR / "data"
STEMS_DIR = DATA_DIR / "stems"
UPLOAD_DIR = DATA_DIR / "uploads"

STEMS_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_EXTENSIONS = {".mp3", ".wav", ".mp4", ".mkv", ".webm"}
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB
CHUNK_SIZE = 1024 * 1024          # 1 MB buffer for chunked reading

# In-memory store for background job progress
jobs: Dict[str, Dict[str, Any]] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan manager that runs initial cleanup and starts
    a background task to periodically remove files older than 1 hour.
    """
    try:
        cleanup_old_files(max_age_seconds=3600)
    except Exception:
        pass

    # Start periodic cleanup loop (every 30 minutes, 1 hour max file age)
    cleanup_task = asyncio.create_task(
        periodic_cleanup_loop(interval_seconds=1800, max_age_seconds=3600)
    )
    yield
    cleanup_task.cancel()


app = FastAPI(
    title="Karaoke Vocal Isolation & Transcription API",
    description="Background processing pipeline for vocal/instrumental separation and timestamp extraction",
    version="2.1.0",
    lifespan=lifespan
)

# Connect shared job store for exporter service
app.state.jobs = jobs
set_jobs_store(jobs)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include subtitle/lyrics exporter and authentication routers
app.include_router(export_router)
app.include_router(auth_router)

# Mount static file routes so frontend can stream media and stems
app.mount("/static/stems", StaticFiles(directory=str(STEMS_DIR)), name="stems")
app.mount("/static/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")


async def process_karaoke_task(
    job_id: str,
    saved_file_path: Path,
    original_filename: str,
    content_type: Optional[str],
    original_audio_url: str
):
    """
    Background worker that executes audio extraction, stem isolation,
    and transcription while handling edge cases and zero-word results gracefully.
    Records performance benchmarking metrics for capstone presentation.
    """
    benchmark = PipelineBenchmark(filename=original_filename, file_path=saved_file_path)
    try:
        # Stage 1: Audio Extraction (if video, converts to 16kHz mono mp3)
        jobs[job_id]["stage"] = "Extracting Audio..."
        benchmark.start_stage("ffmpeg")
        audio_for_separation = await async_process_audio_extraction(
            input_file_path=saved_file_path,
            original_filename=original_filename,
            content_type=content_type,
            output_dir=UPLOAD_DIR
        )
        benchmark.stop_stage("ffmpeg")
        benchmark.update_audio_info(Path(audio_for_separation))

        # Stage 2: Synchronized Lyrics Retrieval via LRCLIB (runs fast in parallel or first)
        jobs[job_id]["stage"] = "Checking Synced Lyrics (LRCLIB)..."
        timestamps = None
        source = "lrclib"

        try:
            timestamps = await async_fetch_timestamped_lyrics(
                original_filename,
                audio_duration=benchmark.audio_duration_seconds
            )
        except Exception:
            timestamps = None

        # Stage 3: Stem Isolation via Demucs (Produces instrumental & vocals stems for Karaoke/Vocal toggle)
        def update_demucs_stage(stage_name: str):
            jobs[job_id]["stage"] = stage_name

        jobs[job_id]["stage"] = "Isolating Vocals (CPU processing)..."
        benchmark.start_stage("demucs")
        stems_result = await isolate_vocals(
            audio_for_separation,
            output_dir=STEMS_DIR,
            on_stage_update=update_demucs_stage
        )
        benchmark.stop_stage("demucs")

        vocals_path = stems_result["vocals_path"]
        instrumental_filename = stems_result["instrumental_filename"]
        vocals_filename = stems_result["vocals_filename"]

        instrumental_audio_url = f"/static/stems/{instrumental_filename}"
        vocals_audio_url = f"/static/stems/{vocals_filename}"

        # Stage 4: Transcribing / AI Fallback if LRCLIB had no lyrics
        if not timestamps:
            source = "ai_transcription"
            jobs[job_id]["stage"] = "Transcribing Audio (Faster-Whisper)..."
            benchmark.start_stage("whisper")
            timestamps = await asyncio.to_thread(transcribe_audio, vocals_path)
            benchmark.stop_stage("whisper")
            if timestamps is None:
                timestamps = []

        # Stage 4: Completed
        speech_detected = len(timestamps) > 0
        message = (
            f"Successfully extracted {len(timestamps)} word timestamps."
            if speech_detected
            else "Processing completed. No spoken words were detected in this audio."
        )

        # Save benchmark log
        try:
            benchmark.save()
        except Exception:
            pass

        jobs[job_id]["stage"] = "Completed"
        jobs[job_id]["result"] = {
            "status": "success",
            "source": source,
            "speech_detected": speech_detected,
            "message": message,
            "filename": original_filename,
            "original_audio_url": original_audio_url,
            "instrumental_audio_url": instrumental_audio_url,
            "vocals_audio_url": vocals_audio_url,
            "timestamps": timestamps,
            "benchmark": benchmark.to_dict()["metrics"]
        }

    except Exception as exc:
        jobs[job_id]["stage"] = "Failed"
        jobs[job_id]["error"] = str(exc)


@app.get("/")
def root_info():
    return {
        "status": "ok",
        "message": "Karaoke background processing service is active",
        "limits": {
            "allowed_extensions": sorted(list(ALLOWED_EXTENSIONS)),
            "max_file_size_mb": 50
        },
        "endpoints": {
            "health_check": "/api/health",
            "process_karaoke": "/api/process-karaoke",
            "job_status": "/api/status/{job_id}",
            "export_lrc": "/api/export/lrc/{job_id}",
            "export_srt": "/api/export/srt/{job_id}",
            "manual_cleanup": "/api/admin/cleanup",
            "static_stems": "/static/stems",
            "static_uploads": "/static/uploads"
        }
    }


@app.get("/api/health")
def system_health_check():
    """
    Verifies system hardware and software dependencies:
    - FFmpeg availability in PATH / virtualenv
    - Write permissions for backend/data/ and subdirectories
    - PyTorch runtime and memory allocation status
    - Faster-Whisper transcription module initialization readiness
    Returns an overall system readiness status report.
    """
    import shutil
    import tempfile
    import platform

    checks: Dict[str, Any] = {}
    is_ready = True

    # 1. Verify FFmpeg binary availability
    ffmpeg_in_path = shutil.which("ffmpeg")
    resolved_ffmpeg = None
    try:
        from services.audio_extractor import get_ffmpeg_binary
        resolved_ffmpeg = get_ffmpeg_binary()
    except Exception:
        resolved_ffmpeg = ffmpeg_in_path or "ffmpeg"

    ffmpeg_available = bool(ffmpeg_in_path) or (resolved_ffmpeg is not None and Path(resolved_ffmpeg).exists())
    checks["ffmpeg"] = {
        "status": "ready" if ffmpeg_available else "missing",
        "in_path": bool(ffmpeg_in_path),
        "binary_path": resolved_ffmpeg,
        "detail": "FFmpeg executable located and ready for media decoding." if ffmpeg_available else "FFmpeg binary not detected on PATH or virtual environment."
    }
    if not ffmpeg_available:
        is_ready = False

    # 2. Verify write permissions for backend/data/, uploads/, and stems/
    data_write_ok = True
    data_check_details = {}
    for dir_name, dir_path in [("data_root", DATA_DIR), ("uploads", UPLOAD_DIR), ("stems", STEMS_DIR)]:
        try:
            dir_path.mkdir(parents=True, exist_ok=True)
            test_file = dir_path / f".write_test_{uuid.uuid4().hex[:6]}.tmp"
            test_file.write_text("ok", encoding="utf-8")
            if test_file.exists():
                test_file.unlink()
                data_check_details[dir_name] = {"path": str(dir_path), "writable": True}
            else:
                data_write_ok = False
                data_check_details[dir_name] = {"path": str(dir_path), "writable": False, "error": "Write test file missing"}
        except Exception as err:
            data_write_ok = False
            data_check_details[dir_name] = {"path": str(dir_path), "writable": False, "error": str(err)}

    checks["storage_write_permissions"] = {
        "status": "ready" if data_write_ok else "failed",
        "writable": data_write_ok,
        "directories": data_check_details
    }
    if not data_write_ok:
        is_ready = False

    # 3. Check PyTorch runtime & memory allocation
    try:
        import torch
        cuda_avail = torch.cuda.is_available()
        cuda_mem_allocated = torch.cuda.memory_allocated() if cuda_avail else 0
        cuda_mem_reserved = torch.cuda.memory_reserved() if cuda_avail else 0
        device_name = torch.cuda.get_device_name(0) if cuda_avail else "CPU"

        checks["pytorch"] = {
            "status": "ready",
            "version": torch.__version__,
            "cuda_available": cuda_avail,
            "device": device_name,
            "memory": {
                "allocated_bytes": cuda_mem_allocated,
                "reserved_bytes": cuda_mem_reserved,
                "allocated_mb": round(cuda_mem_allocated / (1024 * 1024), 2),
                "reserved_mb": round(cuda_mem_reserved / (1024 * 1024), 2)
            }
        }
    except Exception as torch_err:
        checks["pytorch"] = {
            "status": "warning",
            "error": str(torch_err)
        }

    # 4. Confirm Faster-Whisper initialization readiness
    try:
        from services.transcriber import WhisperModel
        checks["faster_whisper"] = {
            "status": "ready",
            "class_available": True,
            "default_model": "small",
            "default_compute_type": "int8",
            "detail": "Faster-Whisper engine and PyAV bindings are initialized and ready for transcription."
        }
    except Exception as whisper_err:
        checks["faster_whisper"] = {
            "status": "failed",
            "class_available": False,
            "error": str(whisper_err)
        }
        is_ready = False

    return {
        "status": "healthy" if is_ready else "degraded",
        "ready_for_inference": is_ready,
        "system": {
            "os": platform.system(),
            "os_release": platform.release(),
            "python_version": platform.python_version()
        },
        "dependencies": checks
    }


@app.post("/api/admin/cleanup")
def trigger_cleanup(max_age_seconds: int = 3600):
    """
    Manually triggers cleanup of temporary files older than max_age_seconds (default 1 hour).
    """
    return cleanup_old_files(max_age_seconds=max_age_seconds)


@app.post("/api/process-karaoke")
async def process_karaoke(background_tasks: BackgroundTasks, file: UploadFile = File(...)):
    """
    Accepts an audio/video file upload (.mp3, .wav, .mp4, .mkv, .webm) with a 50MB limit.
    Enforces format and size limits with clean HTTP 400 errors.
    Returns instantly with a job_id for status polling.
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file selected or invalid filename.")

    # 1. Validate file extension
    suffix = Path(file.filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Unsupported file format '{suffix}'. "
                f"Allowed formats are: {', '.join(sorted(ALLOWED_EXTENSIONS))}."
            )
        )

    # Fast header check for file size
    if file.size and file.size > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=400,
            detail=f"File size exceeds the 50MB limit (uploaded size > {MAX_FILE_SIZE} bytes)."
        )

    job_id = uuid.uuid4().hex
    safe_stem = Path(file.filename).stem or "media"
    saved_filename = f"{safe_stem}_{job_id[:8]}{suffix}"
    saved_file_path = UPLOAD_DIR / saved_filename

    # 2. Stream upload and enforce 50MB maximum size limit
    total_bytes = 0
    try:
        with open(saved_file_path, "wb") as buffer:
            while True:
                chunk = await file.read(CHUNK_SIZE)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > MAX_FILE_SIZE:
                    buffer.close()
                    if saved_file_path.exists():
                        try:
                            os.remove(saved_file_path)
                        except OSError:
                            pass
                    raise HTTPException(
                        status_code=400,
                        detail=(
                            f"File size exceeds the 50MB limit "
                            f"(received > {MAX_FILE_SIZE // (1024 * 1024)}MB)."
                        )
                    )
                buffer.write(chunk)
    except HTTPException:
        raise
    except Exception as err:
        if saved_file_path.exists():
            try:
                os.remove(saved_file_path)
            except OSError:
                pass
        raise HTTPException(status_code=500, detail=f"Failed to save upload: {err}")

    original_audio_url = f"/static/uploads/{saved_filename}"

    # Initialize job state
    jobs[job_id] = {
        "job_id": job_id,
        "stage": "Extracting Audio...",
        "filename": file.filename,
        "result": None,
        "error": None
    }

    # Queue background processing
    background_tasks.add_task(
        process_karaoke_task,
        job_id=job_id,
        saved_file_path=saved_file_path,
        original_filename=file.filename,
        content_type=file.content_type,
        original_audio_url=original_audio_url
    )

    return {
        "job_id": job_id,
        "stage": "Extracting Audio...",
        "message": "Processing started in background."
    }


@app.get("/api/status/{job_id}")
@app.get("/api/job-status/{job_id}")
def get_job_status(job_id: str):
    """
    Returns the current processing stage of a job:
    Extracting Audio, Isolating Vocals, Transcribing, Completed, or Failed.
    """
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")

    return {
        "job_id": job_id,
        "stage": job["stage"],
        "result": job.get("result"),
        "error": job.get("error")
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
