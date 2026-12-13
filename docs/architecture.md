# Architecture

The browser UI in index.html and lab.js talks to a loopback HTTP server in studio.py. Jobs are stored on disk and processed by a background worker.

1. A prompt defines a clip. A narrated script uses ai33.py, macOS speech or uploaded audio. align.py runs MLX Whisper to derive word timings.
2. continuity.py plans scene continuity. The server sends prompts and reference frames to Codex. The CLI session identifies the generated images.
3. motion.py and quality.py support pose timing and frame checks. Optional tracker.py uses SAM 2.1 and OpenCV to estimate motion and camera drift. Review flags manually.
4. FFmpeg packages timed frames and available audio as MP4. Held poses create the stop motion cadence. There is no RIFE interpolation.

## Roadmap

- Record a tested compatibility matrix for Codex CLI and macOS versions.
- Add reproducible visual regression fixtures for camera drift and silent mouth motion.
- Evaluate optional final export upscaling using side-by-side detail and runtime comparisons.
