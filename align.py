"""Run inside the existing MLX Whisper environment on Apple Silicon."""
import json
import sys
from pathlib import Path
import mlx_whisper

audio, model, language, output = sys.argv[1:]
result = mlx_whisper.transcribe(audio, path_or_hf_repo=model, language=language,
                                word_timestamps=True, condition_on_previous_text=False,
                                verbose=False)
words = [word for segment in result['segments'] for word in segment.get('words', [])]
if not words:
    raise SystemExit('Whisper detected no speech.')
Path(output).write_text(json.dumps(words, ensure_ascii=False))
