# <img src="docs/logo.svg" width="38" alt=""> Stop Motion Lab

[![Tests](https://github.com/savasdeneme99-hub/stop-motion-lab/actions/workflows/tests.yml/badge.svg)](https://github.com/savasdeneme99-hub/stop-motion-lab/actions/workflows/tests.yml)

[Quick start](docs/quick-start.md) · [Download examples](https://github.com/savasdeneme99-hub/stop-motion-lab/releases/tag/v0.1.0) · [License](LICENSE)

Turn a scene description into a silent clip or a script into a narrated short. A local web panel for Apple Silicon Macs coordinates image generation, pose timing, continuity checks and 1080p MP4 export. The interface is in English. Narration supports English, Turkish and Spanish.

| Little Fox · 5 s | The Last Train · 24 s · Turkish audio | Bird · 1 s |
|---|---|---|
| [![A fox in the snow](docs/fox.jpg)](https://github.com/savasdeneme99-hub/stop-motion-lab/releases/download/v0.1.0/fox.mp4) | [![A traveler in the rain](docs/last-train.jpg)](https://github.com/savasdeneme99-hub/stop-motion-lab/releases/download/v0.1.0/last-train.mp4) | [![A bird in a mountain village](docs/bird.jpg)](https://github.com/savasdeneme99-hub/stop-motion-lab/releases/download/v0.1.0/bird.mp4) |

Click a frame to download the original example clip. These are previous production tests. Small pose jumps and appearance changes can occur.

## Run on macOS

Install Homebrew, Git and a compatible Codex CLI with image generation access. Sign in to Codex with your own ChatGPT account. Image generation depends on CLI flags, session events and the local generated_images directory. Access, costs and usage limits depend on your account.

```bash
brew install python@3.13 ffmpeg
git clone https://github.com/savasdeneme99-hub/stop-motion-lab.git
cd stop-motion-lab
codex login
bash setup.sh
.venv/bin/python studio.py --open
```

Open http://127.0.0.1:48762 if the browser stays closed. Use **Start.command** for later launches. Stop the server with Ctrl+C.

1. Select **Prompt to Clip** and start with one simple action, such as “A little fox takes two steps in fresh snow. Fixed camera, silent, mouth closed.”
2. Describe the visual style in the prompt. Set a short duration and generate. Inspect the MP4 in **Projects** before expanding the scene.
3. For narration, stop the server and run `bash setup.sh --full`, then restart. This downloads MLX Whisper and SAM 2.1 from Hugging Face into separate local directories. Allow several GB for environments and weights.
4. Select **Script to Video**, paste the narration, choose a Mac voice, audio file or AI33 voice and use **Create scene cards**. Review the scene cards and identify any speaking character explicitly. Narration defaults to voice-over.

AI33 is optional and may incur charges. Set `AI33_API_KEY` in the launching process environment before starting the server. Keep credentials out of project files. See [security and data flow](SECURITY.md).

## Troubleshooting

- For missing images check `codex login status`, CLI capabilities and account limits. A successful sign-in alone does not guarantee image access.
- If alignment is unavailable, check the full installation and the selected macOS voice. External Whisper installations can use `STOP_MOTION_WHISPER_PYTHON` and `STOP_MOTION_WHISPER_MODEL`.
- If tracking is unavailable the app can fall back to simpler checks. Review hands, faces, mouth motion and scene boundaries. Export resolution does not guarantee native frame detail.

[Maintenance](MAINTENANCE.md) · [Architecture and roadmap](docs/architecture.md) · [Contributing](CONTRIBUTING.md) · [Release notes](CHANGELOG.md)

## License

Copyright © 2026 savasdeneme99-hub

Stop Motion Lab is free software under the [GNU Affero General Public License, version 3 only](LICENSE) (`AGPL-3.0-only`). You may use, modify and redistribute the software, including commercially, under the terms of that license. The software comes without warranty.

If you modify the program and users interact with your version over a network, you must prominently offer those users free access to the corresponding source of your version under section 13.

You can sell or monetize videos you make with Stop Motion Lab. Running the software does not by itself put your videos under the AGPL. Third-party software, models, services, voices and sample media remain subject to their own terms.
