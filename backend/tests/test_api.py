"""
Automated Pytest Suite for FastAPI Karaoke Endpoints
Tests /api/process-karaoke and related endpoints verifying:
- Valid media uploads (status 200, valid schema with job_id, stage, message)
- Disallowed file types (status 400 with clean error detail)
- Corrupt/unreadable file handling (graceful 400 or pipeline error status)
- Oversized uploads > 50MB (status 400 with size error message)
- Job polling schema (/api/status/{job_id})
- Export endpoints (/api/export/lrc/{job_id} and /api/export/srt/{job_id})
"""
import sys
import io
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent
for p in (str(BACKEND_DIR), str(ROOT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from main import app, jobs, MAX_FILE_SIZE


@pytest.fixture
def client(monkeypatch):
    """Provides a fresh TestClient for the FastAPI app with background tasks stubbed."""
    # Stub background processing so unit tests do not run Demucs / Whisper pipelines
    async def dummy_bg_task(*args, **kwargs):
        pass

    monkeypatch.setattr("main.process_karaoke_task", dummy_bg_task)
    return TestClient(app)


class TestProcessKaraokeEndpoint:
    """Tests /api/process-karaoke request validation and responses."""

    def test_valid_audio_upload_schema(self, client):
        sample_audio = BACKEND_DIR / "data" / "dummy.mp3"
        if not sample_audio.exists():
            content = b"ID3" + b"\x00" * 200
            file_tuple = ("test_sample.mp3", io.BytesIO(content), "audio/mpeg")
        else:
            with open(sample_audio, "rb") as f:
                file_tuple = ("test_sample.mp3", io.BytesIO(f.read()), "audio/mpeg")

        response = client.post(
            "/api/process-karaoke",
            files={"file": file_tuple}
        )

        assert response.status_code == 200
        data = response.json()
        assert "job_id" in data
        assert "stage" in data
        assert "message" in data
        assert isinstance(data["job_id"], str)
        assert len(data["job_id"]) > 0
        assert "Extracting Audio" in data["stage"]

    def test_valid_video_upload_schema(self, client):
        sample_video = BACKEND_DIR / "data" / "dummy.mp4"
        if not sample_video.exists():
            content = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 300
            file_tuple = ("sample_clip.mp4", io.BytesIO(content), "video/mp4")
        else:
            with open(sample_video, "rb") as f:
                file_tuple = ("sample_clip.mp4", io.BytesIO(f.read()), "video/mp4")

        response = client.post(
            "/api/process-karaoke",
            files={"file": file_tuple}
        )

        assert response.status_code == 200
        data = response.json()
        assert "job_id" in data
        assert "Extracting Audio" in data["stage"]

    def test_disallowed_file_extension(self, client):
        payload = io.BytesIO(b"dummy executable or text content")
        response = client.post(
            "/api/process-karaoke",
            files={"file": ("malicious.exe", payload, "application/octet-stream")}
        )

        assert response.status_code == 400
        data = response.json()
        assert "detail" in data
        assert "Unsupported file" in data["detail"]
        assert ".exe" in data["detail"]

    def test_oversized_file_rejected(self, client, tmp_path):
        oversized_file = tmp_path / "oversized.mp3"
        # Create sparse file > 50MB
        with open(oversized_file, "wb") as f:
            f.seek(MAX_FILE_SIZE + 1024)
            f.write(b"\x00")

        with open(oversized_file, "rb") as f:
            response = client.post(
                "/api/process-karaoke",
                files={"file": ("oversized.mp3", f, "audio/mpeg")}
            )

        assert response.status_code == 400
        data = response.json()
        assert "detail" in data
        assert "exceeds" in data["detail"].lower()
        assert "50mb" in data["detail"].lower()

    def test_corrupt_empty_file_handling(self, client):
        # Empty zero-byte file
        empty_payload = io.BytesIO(b"")
        response = client.post(
            "/api/process-karaoke",
            files={"file": ("empty.wav", empty_payload, "audio/wav")}
        )
        assert response.status_code in (200, 400)


class TestJobStatusAndExportEndpoints:
    """Tests job status polling and subtitle export endpoints."""

    def test_health_check_endpoint(self, client):
        response = client.get("/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] in ("healthy", "degraded")
        assert "dependencies" in data
        assert "ffmpeg" in data["dependencies"]
        assert "storage_write_permissions" in data["dependencies"]
        assert "pytorch" in data["dependencies"]
        assert "faster_whisper" in data["dependencies"]
        assert data["dependencies"]["storage_write_permissions"]["writable"] is True
        assert data["dependencies"]["faster_whisper"]["class_available"] is True

    def test_job_status_not_found(self, client):
        response = client.get("/api/status/non-existent-job-xyz")
        assert response.status_code == 404
        assert "detail" in response.json()

    def test_completed_job_status_schema(self, client):
        test_job_id = "test-completed-job"
        jobs[test_job_id] = {
            "job_id": test_job_id,
            "stage": "Completed",
            "filename": "demo_song.mp3",
            "result": {
                "status": "success",
                "source": "ai_transcription",
                "speech_detected": True,
                "message": "Lyrics generated successfully.",
                "original_audio_url": "/static/uploads/demo_song.mp3",
                "instrumental_audio_url": "/static/stems/test-completed-job/no_vocals.wav",
                "vocals_audio_url": "/static/stems/test-completed-job/vocals.wav",
                "timestamps": [
                    {"word": "Hello", "start": 0.0, "end": 0.5},
                    {"word": "World", "start": 0.6, "end": 1.2}
                ]
            },
            "error": None
        }

        response = client.get(f"/api/status/{test_job_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["job_id"] == test_job_id
        assert data["stage"] == "Completed"
        assert "timestamps" in data["result"]
        assert len(data["result"]["timestamps"]) == 2

    def test_export_lrc_download(self, client):
        test_job_id = "test-export-job"
        jobs[test_job_id] = {
            "job_id": test_job_id,
            "stage": "Completed",
            "filename": "Sweet Caroline.mp3",
            "result": {
                "timestamps": [
                    {"word": "Sweet", "start": 1.0, "end": 1.5},
                    {"word": "Caroline", "start": 1.6, "end": 2.5}
                ]
            }
        }

        response = client.get(f"/api/export/lrc/{test_job_id}")
        assert response.status_code == 200
        assert "Sweet Caroline" in response.text
        assert "[00:01.00]" in response.text
        assert 'attachment; filename="Sweet Caroline.lrc"' in response.headers.get("Content-Disposition", "")

    def test_export_srt_download(self, client):
        test_job_id = "test-export-job-srt"
        jobs[test_job_id] = {
            "job_id": test_job_id,
            "stage": "Completed",
            "filename": "Imagine.mp3",
            "result": {
                "timestamps": [
                    {"word": "Imagine", "start": 2.0, "end": 2.8},
                    {"word": "all", "start": 3.0, "end": 3.4},
                    {"word": "the", "start": 3.5, "end": 3.7},
                    {"word": "people", "start": 3.8, "end": 4.5}
                ]
            }
        }

        response = client.get(f"/api/export/srt/{test_job_id}")
        assert response.status_code == 200
        assert "00:00:02,000 --> 00:00:04,500" in response.text
        assert "Imagine all the people" in response.text
        assert 'attachment; filename="Imagine.srt"' in response.headers.get("Content-Disposition", "")
