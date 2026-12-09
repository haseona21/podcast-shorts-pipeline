import array
import shutil
import subprocess

import pytest

import render_short
from caption.transcribe import build_clip_audio


pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is required")


def make_source(path, frequency, mute_when):
    subprocess.run(
        [
            "ffmpeg", "-v", "error",
            "-f", "lavfi", "-i", "color=s=160x90:d=4",
            "-f", "lavfi", "-i", f"sine=f={frequency}:d=4",
            "-af", f"volume=0:enable='{mute_when}'",
            "-c:v", "libx264", "-c:a", "aac", str(path),
        ],
        check=True,
    )


def has_audio(path, offset):
    pcm = subprocess.check_output(
        [
            "ffmpeg", "-v", "error", "-ss", str(offset), "-i", str(path),
            "-t", "0.25", "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "-",
        ]
    )
    return max(map(abs, array.array("h", pcm)), default=0) > 500


@pytest.mark.parametrize(
    ("layout", "include_host"),
    [("guest_only", True), ("ali_only", True), ("guest_only", False)],
)
def test_solo_render_and_caption_audio_include_available_speakers(
    tmp_path, monkeypatch, layout, include_host,
):
    guest = tmp_path / "guest.mp4"
    make_source(guest, 440, "gte(t,2)")
    sources = {"guest_video": str(guest)}
    if include_host:
        ali = tmp_path / "ali.mp4"
        make_source(ali, 880, "lt(t,2)")
        sources["ali_video"] = str(ali)

    # Leave the production cut/mix in place and skip the unrelated visual work.
    monkeypatch.setattr(render_short, "reframe", lambda source, out, _: shutil.copyfile(source, out))
    monkeypatch.setattr(render_short, "caption", lambda source, _, out: shutil.copyfile(source, out))
    short = {
        "layout": layout,
        "render_segments": [{"start": 1.0, "end": 3.0}],
        "canonical_output": "solo.mp4",
        "words": [],
    }
    caption_audio = build_clip_audio(short, sources, tmp_path)
    rendered = render_short.render_short(short, sources, tmp_path)

    for path in (caption_audio, rendered):
        assert has_audio(path, 0.35)  # Guest turn
        assert has_audio(path, 1.35) == include_host  # Host turn
