"""media-qc: validate media files against a spec using FFmpeg/ffprobe.

Features
- probe():   read container/stream metadata with ffprobe
- validate(): compare metadata against a JSON spec and list every problem
- frame_hashes() / compare(): reproducibility check - decode both files and
  compare per-frame MD5 hashes (are two renders really identical?)
"""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path


class MediaError(Exception):
    """Raised when ffprobe/ffmpeg fails or the input is not valid media."""


def _run(cmd):
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    except FileNotFoundError as exc:
        raise MediaError(f"{cmd[0]} not found. Install FFmpeg and add it to PATH.") from exc
    if result.returncode != 0:
        raise MediaError(result.stderr.strip() or f"{cmd[0]} failed")
    return result.stdout


def probe(path):
    """Return ffprobe's JSON description of a media file."""
    if not Path(path).is_file():
        raise MediaError(f"File not found: {path}")
    out = _run(["ffprobe", "-v", "error", "-show_format", "-show_streams",
                "-of", "json", str(path)])
    return json.loads(out)


def _fraction(text):
    """Convert ffprobe frame rates like '30000/1001' to a float."""
    num, _, den = text.partition("/")
    return float(num) / float(den) if den and float(den) else float(num)


def summarize(info):
    """Reduce ffprobe output to the fields we check."""
    video = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    audio = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    summary = {"duration": float(info["format"].get("duration", 0)),
               "has_video": video is not None, "has_audio": audio is not None}
    if video:
        summary.update(video_codec=video["codec_name"], width=video["width"],
                       height=video["height"], fps=round(_fraction(video["r_frame_rate"]), 3))
    if audio:
        summary.update(audio_codec=audio["codec_name"],
                       sample_rate=int(audio["sample_rate"]),
                       channels=audio["channels"])
    return summary


def validate(summary, spec):
    """Return a list of human-readable problems (empty list = pass)."""
    problems = []
    for key in ("video_codec", "width", "height", "audio_codec", "sample_rate", "channels"):
        if key in spec and summary.get(key) != spec[key]:
            problems.append(f"{key}: expected {spec[key]}, got {summary.get(key)}")
    if "fps" in spec and abs(summary.get("fps", 0) - spec["fps"]) > 0.01:
        problems.append(f"fps: expected {spec['fps']}, got {summary.get('fps')}")
    tol = spec.get("duration_tolerance", 0.1)
    if "duration" in spec and abs(summary["duration"] - spec["duration"]) > tol:
        problems.append(f"duration: expected {spec['duration']}s +/-{tol}, got {summary['duration']:.2f}s")
    if spec.get("require_audio") and not summary["has_audio"]:
        problems.append("audio track missing")
    if spec.get("require_video") and not summary["has_video"]:
        problems.append("video track missing")
    return problems


def frame_hashes(path):
    """MD5 of every decoded video frame, in order."""
    out = _run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v:0",
                "-f", "framemd5", "-"])
    return [line.split(",")[-1].strip() for line in out.splitlines()
            if line and not line.startswith("#")]


def compare(a, b):
    """Return (identical, message) comparing decoded frames of two files."""
    ha, hb = frame_hashes(a), frame_hashes(b)
    if len(ha) != len(hb):
        return False, f"frame count differs: {len(ha)} vs {len(hb)}"
    for i, (x, y) in enumerate(zip(ha, hb)):
        if x != y:
            return False, f"first difference at frame {i}"
    return True, f"identical ({len(ha)} frames)"


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv=None):
    parser = argparse.ArgumentParser(prog="media-qc", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="validate a file against a JSON spec")
    check.add_argument("file")
    check.add_argument("--spec", required=True)
    check.add_argument("--json", action="store_true", help="print a JSON report")
    cmp_ = sub.add_parser("compare", help="compare decoded frames of two files")
    cmp_.add_argument("a")
    cmp_.add_argument("b")
    args = parser.parse_args(argv)

    try:
        if args.command == "check":
            spec = json.loads(Path(args.spec).read_text())
            summary = summarize(probe(args.file))
            problems = validate(summary, spec)
            if args.json:
                print(json.dumps({"file": args.file, "summary": summary,
                                  "problems": problems, "passed": not problems}, indent=2))
            else:
                print("PASS" if not problems else "FAIL")
                for p in problems:
                    print(" -", p)
            return 0 if not problems else 1
        same, message = compare(args.a, args.b)
        print(("SAME: " if same else "DIFFERENT: ") + message)
        return 0 if same else 1
    except (MediaError, json.JSONDecodeError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
