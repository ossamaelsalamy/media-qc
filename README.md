# media-qc

A small Python command-line tool that checks media files with FFmpeg.

- **check**: validate a video against a JSON spec (codec, resolution, frame rate, duration, audio track) and list every problem.
- **compare**: decode two files and compare every frame's MD5 hash to prove two renders are identical (a reproducibility check).

## Setup (Windows 10)

1. Install FFmpeg: `winget install Gyan.FFmpeg` (then reopen the terminal), or download from ffmpeg.org and add it to PATH. Check with `ffmpeg -version`.
2. Install Python 3.10+ and run `pip install -r requirements.txt`.

## Usage

```
python media_qc.py check my_video.mp4 --spec spec.example.json
python media_qc.py check my_video.mp4 --spec spec.example.json --json
python media_qc.py compare render_a.mp4 render_b.mp4
```

Exit codes: 0 = pass/identical, 1 = failed check/different, 2 = error (missing file, FFmpeg not installed).

## Tests

```
python -m pytest -q
```

The tests generate their own small videos with FFmpeg, so no sample files are needed.

## Ideas for next steps

- Audio loudness check (FFmpeg `ebur128`)
- Detect dropped frames and A/V sync drift
- Image checks with OpenCV
