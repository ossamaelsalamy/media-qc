import subprocess
import pytest
import media_qc as mq


def make_video(path, size="320x240", rate=30, seconds=1, audio=True, color_seed=None):
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
           "-i", f"testsrc=size={size}:rate={rate}:duration={seconds}"]
    if audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={seconds}"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
    if audio:
        cmd += ["-c:a", "aac"]
    if color_seed:
        cmd += ["-vf", "negate"]
    cmd.append(str(path))
    subprocess.run(cmd, check=True)
    return path


@pytest.fixture(scope="module")
def video(tmp_path_factory):
    return make_video(tmp_path_factory.mktemp("media") / "a.mp4")


def test_summarize_reads_metadata(video):
    s = mq.summarize(mq.probe(video))
    assert (s["width"], s["height"]) == (320, 240)
    assert s["video_codec"] == "h264" and s["audio_codec"] == "aac"
    assert s["fps"] == 30 and s["sample_rate"] == 44100


def test_validate_passes_for_matching_spec(video):
    spec = {"width": 320, "height": 240, "fps": 30, "duration": 1.0, "require_audio": True}
    assert mq.validate(mq.summarize(mq.probe(video)), spec) == []


def test_validate_reports_every_problem(video):
    spec = {"width": 1920, "height": 1080, "fps": 24, "audio_codec": "mp3"}
    problems = mq.validate(mq.summarize(mq.probe(video)), spec)
    assert len(problems) == 4


def test_missing_audio_detected(tmp_path):
    silent = make_video(tmp_path / "silent.mp4", audio=False)
    problems = mq.validate(mq.summarize(mq.probe(silent)), {"require_audio": True})
    assert problems == ["audio track missing"]


def test_compare_identical_renders(video, tmp_path):
    copy = tmp_path / "copy.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-c", "copy", str(copy)], check=True)
    same, msg = mq.compare(video, copy)
    assert same, msg


def test_compare_detects_difference(video, tmp_path):
    other = make_video(tmp_path / "neg.mp4", color_seed=1)
    same, _ = mq.compare(video, other)
    assert not same


def test_missing_file_raises():
    with pytest.raises(mq.MediaError):
        mq.probe("does-not-exist.mp4")


def test_cli_exit_codes(video, tmp_path):
    good = tmp_path / "good.json"
    good.write_text('{"width": 320}')
    bad = tmp_path / "bad.json"
    bad.write_text('{"width": 640}')
    assert mq.main(["check", str(video), "--spec", str(good)]) == 0
    assert mq.main(["check", str(video), "--spec", str(bad)]) == 1
