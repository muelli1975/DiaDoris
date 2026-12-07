"""Compare DiaDoris' reader on the same plain and doubly marked clips."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))

from diadoris.video import VideoReader, inspect_video
from transcora.core.toolchain import Toolchain

def tools(path):
    directory = root / path / "tools" / "ffmpeg" / "bin"
    return Toolchain(directory / "ffmpeg.exe", directory / "ffprobe.exe")

baseline, newer = tools("base"), tools(".")
results = []
with tempfile.TemporaryDirectory() as folder:
    for marker in (False, True):
        for suffix in ("mkv", "mp4"):
            path = Path(folder) / f"clip-{marker}.{suffix}"
            flags = ["-metadata:s:v:0", "stereo_mode=left_right", "-x264-params", "frame-packing=3"] if marker else []
            subprocess.run([
                str(baseline.ffmpeg), "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=320x90:r=30:d=0.5",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", *flags, str(path)
            ], check=True, timeout=60)
            for version, tool in (("7.1.1", baseline), ("9.1", newer)):
                with patch.object(Toolchain, "find", return_value=tool):
                    info = inspect_video(str(path))
                    reader = VideoReader(SimpleNamespace(path=str(path), info=info, layout="full_sbs", swap=False),
                                         (160, 90), 30, "fit")
                    try:
                        left, right = reader.get(0)
                        assert left.size == right.size == (160, 90)
                        outcome = {"status": "passed"}
                    except ValueError as exc:
                        repro = subprocess.run([
                            str(tool.ffmpeg), "-v", "error", "-i", str(path),
                            "-vf", "null", "-frames:v", "1", "-f", "null", "-"
                        ], text=True, capture_output=True, timeout=60)
                        outcome = {"status": "failed", "error": str(exc), "ffmpeg_log": repro.stderr}
                    finally:
                        reader.close()
                results.append(dict(version=version, container=suffix, double_marked=marker, **outcome))
print(json.dumps(results, indent=2))
assert all(row["status"] == "passed" for row in results if row["version"] == "7.1.1")
