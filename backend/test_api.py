import os
import sys
import time
import mimetypes
import subprocess
import threading
from pathlib import Path
import requests

BACKEND_DIR = Path(__file__).resolve().parent
ROOT_DIR = BACKEND_DIR.parent
for p in (str(BACKEND_DIR), str(ROOT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

API_URL = os.environ.get("API_URL", "http://127.0.0.1:8000/api/process-karaoke")
STATUS_BASE_URL = os.environ.get("STATUS_BASE_URL", "http://127.0.0.1:8000/api/status")
HEALTH_URL = os.environ.get("HEALTH_URL", "http://127.0.0.1:8000/")


def _is_server_running() -> bool:
    try:
        r = requests.get(HEALTH_URL, timeout=1.0)
        return r.status_code == 200
    except Exception:
        return False


def _start_local_server():
    import uvicorn
    from main import app

    config = uvicorn.Config(app, host="127.0.0.1", port=8000, log_level="warning")
    server = uvicorn.Server(config)
    t = threading.Thread(target=server.run, daemon=True)
    t.start()

    # Wait for server to become responsive
    for _ in range(30):
        time.sleep(0.5)
        if _is_server_running():
            return server
    return None


def test_process_karaoke(audio_path: str) -> bool:
    target_path = Path(audio_path).resolve()
    if not target_path.is_file():
        print(f"Error: Audio file not found at {target_path}")
        return False

    server = None
    if not _is_server_running():
        print("FastAPI server is not currently running. Starting temporary test server on port 8000...")
        server = _start_local_server()
        if not _is_server_running():
            print("Failed to auto-start local test server.")
            return False
        print("Local server started successfully.")

    print(f"\nTarget endpoint: {API_URL}")
    print(f"Uploading file: {target_path} ({target_path.stat().st_size} bytes)")

    guessed_mime, _ = mimetypes.guess_type(str(target_path))
    content_type = guessed_mime or "application/octet-stream"

    try:
        with open(target_path, "rb") as audio_file:
            files = {
                "file": (target_path.name, audio_file, content_type)
            }
            print(f"Content-Type: {content_type}")
            print("Submitting upload to background task queue...")
            response = requests.post(API_URL, files=files, timeout=60)

        print(f"Upload Response Status Code: {response.status_code}")
        if response.status_code != 200:
            print(f"Upload failed: {response.text}")
            return False

        init_data = response.json()
        job_id = init_data.get("job_id")
        print(f"Job Initialized Instantly! ID: {job_id}")
        print(f"Initial Stage: {init_data.get('stage')}")

        # Poll /api/status/{job_id} every 2 seconds
        print("\nPolling /api/status/{job_id} every 2 seconds...")
        completed_result = None
        last_stage = None

        for attempt in range(60):
            status_resp = requests.get(f"{STATUS_BASE_URL}/{job_id}", timeout=10)
            if status_resp.status_code != 200:
                print(f"Polling error ({status_resp.status_code}): {status_resp.text}")
                time.sleep(2)
                continue

            status_data = status_resp.json()
            current_stage = status_data.get("stage")

            if current_stage != last_stage:
                print(f"  [Attempt {attempt+1}] Stage updated: {current_stage}")
                last_stage = current_stage

            if current_stage == "Completed":
                completed_result = status_data.get("result")
                break
            elif current_stage == "Failed":
                print(f"Job failed with error: {status_data.get('error')}")
                return False

            time.sleep(2)

        if not completed_result:
            print("Job timed out after polling.")
            return False

        print("\nJob Completed Successfully!")
        print(f"Source: {completed_result.get('source')}")
        print(f"Original Audio URL: {completed_result.get('original_audio_url')}")
        print(f"Instrumental Audio URL: {completed_result.get('instrumental_audio_url')}")
        print(f"Vocals Audio URL: {completed_result.get('vocals_audio_url')}")

        # Verify streaming static URLs
        base_host = "http://127.0.0.1:8000"
        for label, route in [
            ("Original Media", completed_result.get("original_audio_url")),
            ("Instrumental Stem", completed_result.get("instrumental_audio_url")),
        ]:
            if route:
                stream_url = f"{base_host}{route}"
                stream_resp = requests.head(stream_url, timeout=5)
                print(f"  Streaming check [{label}] -> {stream_url} [HTTP {stream_resp.status_code}]")

        timestamps = completed_result.get("timestamps", [])
        print(f"\nTotal Words Extracted: {len(timestamps)}")
        print("--- First 5 Word Timestamps ---")
        for item in timestamps[:5]:
            print(f"  [{item['start']:.2f}s -> {item['end']:.2f}s]: {item['word']}")

        return True

    except Exception as e:
        print(f"\nRequest failed: {e}")
        return False
    finally:
        if server is not None:
            server.should_exit = True


if __name__ == "__main__":
    test_file = sys.argv[1] if len(sys.argv) > 1 else str(BACKEND_DIR / "data" / "dummy.mp3")
    test_process_karaoke(test_file)
