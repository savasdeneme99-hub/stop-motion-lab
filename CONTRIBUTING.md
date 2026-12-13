# Contributing

Read the [license](LICENSE) before contributing. Submit focused pull requests with a short reproduction, expected result and tests. Use synthetic inputs. Keep credentials, real projects, model files and generated exports out of commits.

Run from the repository root with Node.js, Python 3.13, FFmpeg and FFprobe available.

```bash
bash setup.sh
node --check lab.js
.venv/bin/python -m unittest discover -v
```

For integration changes, document the Mac and CLI versions tested and whether an external service was used. Do not require paid accounts in automated tests.
