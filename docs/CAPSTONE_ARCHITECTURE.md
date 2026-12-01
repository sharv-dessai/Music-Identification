# Capstone System Architecture & Technical Documentation

**Project Title**: AI-Powered Music Vocal Isolation, Synchronized Lyrics Alignment & Live Karaoke System  
**Document Version**: 2.0 (University Capstone Evaluation Release)

---

## 1. System Architecture & Data Flow

Below is the complete end-to-end data processing workflow, from client-side file upload and stem separation through transcription, synchronization, and live playback.

```
+---------------------------------------------------------------------------------------+
|                                    REACT FRONTEND                                     |
|  +-------------------------+   +----------------------------+   +------------------+  |
|  | File Upload & Validation|   |  Dual Synchronized Audio   |   | Live Teleprompter|  |
|  | (.mp3/.wav/.mp4 <= 50MB)|   | (Master & Instrumental Stem|   | (LRC/SRT Viewer &|  |
|  |  Simple & Pro ViewModes |   | Zero-Stutter Crossfader)   |   | Word Highlighter)|  |
|  +------------+------------+   +--------------^-------------+   +--------^---------+  |
+---------------|-------------------------------|--------------------------|------------+
                | POST /api/process-karaoke     | GET /static/stems/*      | Polling
                v                               | GET /static/uploads/*    | GET /api/status/*
+-----------------------------------------------v--------------------------v------------+
|                               FASTAPI ASYNC BACKEND                                   |
|                                                                                       |
|  +---------------------------------------------------------------------------------+  |
|  |  Validation Guard: Extensions [.mp3, .wav, .mp4, .mkv, .webm] & Max 50MB Limit   |  |
|  +----------------------------------------+----------------------------------------+  |
|                                           |                                           |
|                                           v                                           |
|                              FastAPI BackgroundTasks Queue                            |
|                                           |                                           |
|          +--------------------------------+--------------------------------+          |
|          |                                                                 |          |
|          v [Stage 1]                                                       v          |
|   +--------------+                                                +----------------+  |
|   |    FFMPEG    | Convert Video/Audio to 16kHz mono audio (.mp3) | LRCLIB Fetcher |  |
|   +------+-------+                                                +-------+--------+  |
|          |                                                                |           |
|          v [Stage 2]                                                      | Cache Hit |
|   +--------------+                                                        | Skip AI   |
|   | DEMUCS HTDEM | Hybrid Transformer Neural Stem Separation              |           |
|   |  ISOLATION   | -> vocals.wav (lead vocal stem)                        |           |
|   |              | -> no_vocals.wav (isolated backing track)              |           |
|   +------+-------+                                                        |           |
|          |                                                                |           |
|          v [Stage 3: Cache Miss Fallback]                                 |           |
|   +--------------+                                                        |           |
|   |FASTER-WHISPER| Automatic Speech Recognition on isolated vocals.wav    |           |
|   |TRANSCRIBER   | -> Word-level timestamps: [{word, start, end}, ...]    |           |
|   +------+-------+                                                        |           |
|          |                                                                |           |
|          +--------------------------------+-------------------------------+           |
|                                           |                                           |
|                                           v [Stage 4]                                 |
|                             +----------------------------+                            |
|                             |    BENCHMARK & EXPORTER    |                            |
|                             |  - performance_log.json    |                            |
|                             |  - .LRC & .SRT Generators  |                            |
|                             |  - Stage: 'Completed'      |                            |
|                             +----------------------------+                            |
+---------------------------------------------------------------------------------------+
```

---

## 2. Complete REST API Specification

### Base URLs
- **Development**: `http://localhost:8000`
- **Docker Compose**: `http://localhost:8000` (Direct) or `http://localhost:3000/api` (via Nginx proxy)

---

### `GET /api/health`
Verifies hardware and software dependencies:
- FFmpeg availability in system PATH or venv Scripts.
- Write permissions for `backend/data/`, `uploads/`, and `stems/`.
- PyTorch runtime and CUDA/CPU memory allocation.
- Faster-Whisper transcription engine initialization readiness.

- **Response (`200 OK`)**:
  ```json
  {
    "status": "healthy",
    "ready_for_inference": true,
    "system": {
      "os": "Windows",
      "os_release": "11",
      "python_version": "3.14.3"
    },
    "dependencies": {
      "ffmpeg": {
        "status": "ready",
        "in_path": false,
        "binary_path": "C:\\Vscode\\Music Identification System\\backend\\venv\\Scripts\\ffmpeg.exe",
        "detail": "FFmpeg executable located and ready for media decoding."
      },
      "storage_write_permissions": {
        "status": "ready",
        "writable": true,
        "directories": {
          "data_root": { "path": "...", "writable": true },
          "uploads": { "path": "...", "writable": true },
          "stems": { "path": "...", "writable": true }
        }
      },
      "pytorch": {
        "status": "ready",
        "version": "2.15.0+cpu",
        "cuda_available": false,
        "device": "CPU",
        "memory": {
          "allocated_bytes": 0,
          "reserved_bytes": 0,
          "allocated_mb": 0.0,
          "reserved_mb": 0.0
        }
      },
      "faster_whisper": {
        "status": "ready",
        "class_available": true,
        "default_model": "small",
        "default_compute_type": "int8",
        "detail": "Faster-Whisper engine and PyAV bindings are initialized and ready for transcription."
      }
    }
  }
  ```

---

### `POST /api/process-karaoke`
Initiates background vocal isolation, speech transcription, and alignment.

- **Content-Type**: `multipart/form-data`
- **Request Body**:
  - `file` (File, required): Audio or video file (`.mp3`, `.wav`, `.mp4`, `.mkv`, `.webm`). Maximum size: **50 MB**.
- **Responses**:
  - **`200 OK`**: Processing started successfully in the background.
    ```json
    {
      "job_id": "8f3e2b1a-9402-45e6-bca1-cf1284d720b2",
      "stage": "Extracting Audio",
      "message": "Processing started in background."
    }
    ```
  - **`400 Bad Request`**: Disallowed file extension or size exceeds 50MB.
    ```json
    {
      "detail": "File size exceeds the 50MB limit (received > 50MB)."
    }
    ```
    ```json
    {
      "detail": "Unsupported file format '.exe'. Allowed formats are: .mkv, .mp3, .mp4, .wav, .webm."
    }
    ```

---

### `GET /api/status/{job_id}`
Polls the execution state and retrieves finished timestamps.

- **Parameters**: `job_id` (string, path parameter)
- **Responses**:
  - **`200 OK`** (Processing In Progress):
    ```json
    {
      "job_id": "8f3e2b1a-9402-45e6-bca1-cf1284d720b2",
      "stage": "Isolating Vocals",
      "result": null,
      "error": null
    }
    ```
  - **`200 OK`** (Completed):
    ```json
    {
      "job_id": "8f3e2b1a-9402-45e6-bca1-cf1284d720b2",
      "stage": "Completed",
      "result": {
        "status": "success",
        "source": "ai_transcription",
        "speech_detected": true,
        "message": "Successfully extracted 48 word timestamps.",
        "filename": "queen_bohemian.mp3",
        "original_audio_url": "/static/uploads/queen_bohemian.mp3",
        "instrumental_audio_url": "/static/stems/8f3e2b1a-9402.../no_vocals.wav",
        "vocals_audio_url": "/static/stems/8f3e2b1a-9402.../vocals.wav",
        "timestamps": [
          { "word": "Is", "start": 0.45, "end": 0.78 },
          { "word": "this", "start": 0.80, "end": 1.10 }
        ],
        "benchmark": {
          "ffmpeg_extraction_seconds": 0.35,
          "demucs_separation_seconds": 3.82,
          "whisper_transcription_seconds": 1.95,
          "total_processing_seconds": 6.12,
          "speed_vs_realtime": 29.4
        }
      },
      "error": null
    }
    ```
  - **`404 Not Found`**: Job ID does not exist.

---

### `GET /api/export/lrc/{job_id}`
Generates and downloads a synchronized `.lrc` lyrics file.

- **Parameters**: `job_id` (string, path parameter)
- **Response Headers**:
  - `Content-Type: text/plain; charset=utf-8`
  - `Content-Disposition: attachment; filename="<track_name>.lrc"`
- **Response Body**:
  ```text
  [ti:queen_bohemian]
  [re:Music Identification & Karaoke System]
  [00:00.45] Is this the real life?
  [00:03.10] Is this just fantasy?
  ```

---

### `GET /api/export/srt/{job_id}`
Generates and downloads SubRip subtitle format (`.srt`) for video players.

- **Parameters**: `job_id` (string, path parameter)
- **Response Headers**:
  - `Content-Type: application/x-subrip; charset=utf-8`
  - `Content-Disposition: attachment; filename="<track_name>.srt"`
- **Response Body**:
  ```text
  1
  00:00:00,450 --> 00:00:02,450
  Is this the real life?

  2
  00:00:03,100 --> 00:00:04,950
  Is this just fantasy?
  ```

---

### `GET /api/demo/tracks` & `POST /api/demo/load/{track_id}`
Endpoints used by the zero-latency presentation mode to load pre-computed tracks instantly.

- **`GET /api/demo/tracks`**: Returns list of all cached presentation tracks.
- **`POST /api/demo/load/{track_id}`**: Immediately primes and dispatches sample audio and Whisper timestamps for evaluation.

---

### `POST /api/admin/cleanup`
Manually triggers disk cleanup of temporary files older than the specified age.

- **Query Parameters**: `max_age_seconds` (int, default: 3600)
- **Response**:
  ```json
  {
    "status": "success",
    "uploads_removed": 4,
    "stems_removed": 2
  }
  ```

---

## 3. Setup & Examiner Demonstration Instructions

This project is configured with a unified **single-command launch from the root directory**:
```bash
npm start
```
*This concurrently boots the FastAPI backend on port 8000 and the Vite React frontend on port 5173 with unified terminal logs and clean Ctrl+C shutdown.*

---

### Available Root NPM Commands

| Command | Action |
|---|---|
| `npm start` | **Single-command launch**: starts both FastAPI backend and React frontend concurrently. |
| `npm run start:demo` | Launches offline university presentation server with pre-computed stems. |
| `npm run backend:test` | Runs full automated pytest suite (38 test cases). |
| `npm run frontend:build` | Typechecks and compiles production frontend bundle. |
| `npm run docker:up` | Builds and starts full multi-container Docker deployment (`docker-compose up --build`). |
| `npm run docker:down` | Stops and removes Docker containers and network. |

---

### Option A: Offline Presentation Demo Mode (Recommended for University Evaluation)

For live evaluation where internet connectivity may be variable and long CPU/GPU processing delays must be avoided:

1. **Start the Offline Presentation Server**:
   ```powershell
   # From the project root:
   .\backend\venv\Scripts\python.exe demo\run_offline_demo.py
   ```
   *The server starts immediately at `http://127.0.0.1:8000` with pre-computed acoustic stems and Whisper alignments.*

2. **Launch the React Teleprompter Frontend**:
   ```bash
   cd frontend
   npm run dev
   ```
   *Open browser at `http://localhost:5173`.*

3. **Demonstrating Key Capabilities to Examiners**:
   - **Simple Mode vs Pro Mode**: Click the mode toggle in the header. Show the high-contrast dark theme, touch-friendly 3-button control interface in Simple Mode, and switch to Pro Mode for telemetry and fine-grained controls.
   - **Instant Seamless Stem Crossfading**: While audio is playing, click **Vocal Off (Karaoke Mode)** or move the Live Vocal Blend slider in Pro Mode. Notice that playback continues without pausing or audio stutter.
   - **Synchronized Teleprompter**: Observe word-level yellow glow highlights auto-centering in real time.
   - **Subtitle / Lyrics Export**: Click **Download .LRC Lyrics** and **Download .SRT Subtitles** to verify instant subtitle creation.

---

### Option B: Docker Compose Deployment (Full Containerized Stack)

To run the complete containerized application with all services:

1. **Build and Launch**:
   ```bash
   docker-compose up --build
   ```

2. **Access Points**:
   - **React Application**: `http://localhost:3000`
   - **FastAPI Documentation**: `http://localhost:8000/docs`
   - **Health Check Endpoint**: `http://localhost:8000/`

---

### Option C: Native Development Setup

1. **Backend Setup**:
   ```powershell
   cd backend
   python -m venv venv
   .\venv\Scripts\activate
   pip install -r requirements.txt
   uvicorn main:app --host 127.0.0.1 --port 8000 --reload
   ```

2. **Run Automated Test Suite**:
   ```powershell
   .\backend\venv\Scripts\python.exe -m pytest backend/tests/ -v
   ```
   *Runs all 37 automated tests verifying video-to-audio extraction, API schemas, and export formats.*

3. **Frontend Setup**:
   ```bash
   cd frontend
   npm install
   npm run build
   npm run dev
   ```

---

## 4. Performance Benchmarks

Execution performance logs are recorded to [`backend/data/performance_log.json`](file:///C:/Vscode/Music%20Identification%20System/backend/data/performance_log.json):
- **FFmpeg Extraction Speed**: Typically **0.3s - 0.6s** for audio extraction from video.
- **Whisper Transcription**: Over **20x - 30x faster than real-time playback** on CPU/GPU.
- **LRCLIB Fast Path**: Skips AI pipeline entirely when metadata matches, reducing processing time to **< 0.5s**.

