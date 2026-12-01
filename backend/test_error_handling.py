import sys
import os
import io
import time
from pathlib import Path
import requests

BACKEND_DIR = Path(__file__).resolve().parent
ROOT_DIR = BACKEND_DIR.parent
for p in (str(BACKEND_DIR), str(ROOT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from services.cleanup import cleanup_old_files
from services.transcriber import transcribe_audio, transcribe_audio_with_status


def test_cleanup_function():
    print("\n--- 1. Testing cleanup_old_files() ---")
    # Create a dummy expired file in uploads
    test_expired_file = BACKEND_DIR / "data" / "uploads" / "old_test_file.wav"
    test_expired_file.write_text("dummy old content")

    # Set mtime to 2 hours ago (7200 seconds ago)
    two_hours_ago = time.time() - 7200
    os.utime(test_expired_file, (two_hours_ago, two_hours_ago))

    # Run cleanup with 1 hour threshold (3600 seconds)
    summary = cleanup_old_files(max_age_seconds=3600)
    print(f"Cleanup finished. Deleted files: {summary['deleted_count']}")
    assert not test_expired_file.exists(), "Expired file should have been deleted!"
    print("PASS: Expired file successfully removed by cleanup_old_files()")


def test_whisper_zero_word_fallback():
    print("\n--- 2. Testing Whisper Zero-Word Graceful Fallback ---")
    dummy_audio = BACKEND_DIR / "data" / "dummy.mp3"
    result = transcribe_audio_with_status(str(dummy_audio))
    print(f"Status returned: {result['status']}")
    print(f"Speech detected: {result['speech_detected']}")
    print(f"Message: {result['message']}")
    print(f"Timestamps count: {len(result['timestamps'])}")
    print("PASS: transcribe_audio_with_status returned graceful structured JSON without crashing.")


def test_api_upload_restrictions():
    print("\n--- 3. Testing API Upload Restrictions (Format & 50MB limit) ---")
    import threading
    import uvicorn
    from main import app

    config = uvicorn.Config(app, host="127.0.0.1", port=8002, log_level="warning")
    server = uvicorn.Server(config)
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    time.sleep(2)

    api_url = "http://127.0.0.1:8002/api/process-karaoke"

    try:
        # A. Test unsupported format (e.g. .txt)
        txt_file = io.BytesIO(b"Hello world")
        resp = requests.post(api_url, files={"file": ("notes.txt", txt_file, "text/plain")})
        print(f"A. Unsupported format (.txt) status: {resp.status_code}")
        print(f"   Response body: {resp.json()}")
        assert resp.status_code == 400, f"Expected 400, got {resp.status_code}"
        assert "Unsupported file format" in resp.json()["detail"]
        print("PASS: Unsupported format rejected with HTTP 400.")

        # B. Test 50MB size limit with a 51MB file
        print("B. Testing oversized file (>50MB)...")
        oversized_file = BACKEND_DIR / "data" / "temp_51mb.mp3"
        try:
            with open(oversized_file, "wb") as f:
                f.seek(51 * 1024 * 1024)
                f.write(b"0")

            with open(oversized_file, "rb") as f:
                resp_size = requests.post(
                    api_url,
                    files={"file": ("large_song.mp3", f, "audio/mpeg")}
                )

            print(f"   Oversized file status: {resp_size.status_code}")
            print(f"   Response body: {resp_size.json()}")
            assert resp_size.status_code == 400, f"Expected 400, got {resp_size.status_code}"
            assert "50MB" in resp_size.json()["detail"]
            print("PASS: Oversized file rejected with HTTP 400.")
        finally:
            if oversized_file.exists():
                oversized_file.unlink()

    finally:
        server.should_exit = True


if __name__ == "__main__":
    test_cleanup_function()
    test_whisper_zero_word_fallback()
    test_api_upload_restrictions()
    print("\nALL ERROR BOUNDARY & CLEANUP TESTS PASSED!")
