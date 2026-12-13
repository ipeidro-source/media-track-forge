"""Run actual frozen GUI/event-loop and media operations from fresh Unicode paths."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]


def smoke(executable: Path, mode: str, *, operation: bool = True) -> dict[str, object]:
    from mediatrack_forge.application.inspection import InspectionService
    from mediatrack_forge.infrastructure.ffmpeg_process import FFmpegProcessRunner
    from mediatrack_forge.infrastructure.ffprobe import FFprobeAdapter

    executable = executable.resolve(strict=True)
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if operation and (ffmpeg is None or ffprobe is None):
        raise ValueError("Packaged operation smoke requires real external media tools.")
    with tempfile.TemporaryDirectory(prefix="mtf-packaged-") as temporary:
        folder = Path(temporary) / "Portable test \u65e5\u672c\u8a9e with spaces"
        folder.mkdir()
        if mode == "onedir":
            shutil.copytree(executable.parent, folder / "application")
        else:
            (folder / "application").mkdir()
            shutil.copyfile(executable, folder / "application" / executable.name)
        relocated = folder / "application" / executable.name
        source, destination = folder / "synthetic.mp4", folder / "validated.mp4"
        if operation:
            assert ffmpeg is not None
            subprocess.run(
                [
                    ffmpeg,
                    "-nostdin",
                    "-v",
                    "error",
                    "-n",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=s=64x48:r=10:d=0.4",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=duration=0.4:sample_rate=48000",
                    "-map",
                    "0:v:0",
                    "-map",
                    "1:a:0",
                    "-c:v",
                    "libx264",
                    "-threads",
                    "1",
                    "-c:a",
                    "aac",
                    str(source),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=30,
            )
            digest = hashlib.sha256(source.read_bytes()).hexdigest()
        original_env = os.environ.copy()
        cwd = Path.cwd()
        empty_cwd = folder / "empty working folder"
        empty_cwd.mkdir()
        try:
            for key in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV"):
                os.environ.pop(key, None)
            tool_dirs = [str(Path(p).parent) for p in (ffmpeg, ffprobe) if p] if operation else []
            os.environ["PATH"] = os.pathsep.join(
                [*tool_dirs, str(Path(os.environ["SystemRoot"]) / "System32")]
            )
            os.environ["MTF_PACKAGED_SMOKE"] = "1"
            os.chdir(empty_cwd)
            for kind in ["startup", "operation"] if operation else ["startup"]:
                report = folder / (kind + "-report.json")
                request = folder / (kind + "-request.json")
                request.write_text(
                    json.dumps(
                        {
                            "mode": kind,
                            "source": str(source),
                            "destination": str(destination),
                            "report": str(report),
                        }
                    ),
                    encoding="utf-8",
                )
                result = FFmpegProcessRunner().run(
                    (str(relocated), "--internal-packaged-smoke", str(request)), 120
                )
                if result.return_code != 0 or result.error_code or not result.safe_to_cleanup:
                    if report.is_file():
                        print(report.read_text(encoding="utf-8"))
                    raise ValueError(
                        "The packaged process did not exit safely within its smoke deadline."
                    )
                evidence = json.loads(report.read_text(encoding="utf-8"))
                if evidence != {
                    "status": "ok",
                    "gui_event": True,
                    "normal_shutdown": True,
                    "mode": kind,
                }:
                    raise ValueError(
                        "The packaged GUI did not confirm event processing and normal shutdown."
                    )
        finally:
            os.chdir(cwd)
            os.environ.clear()
            os.environ.update(original_env)
        if operation:
            assert ffprobe is not None
            asset = InspectionService(FFprobeAdapter(ffprobe)).inspect(destination)
            if (
                [s.kind for s in asset.streams] != ["video"]
                or hashlib.sha256(source.read_bytes()).hexdigest() != digest
                or list(folder.glob(".mediatrack-*"))
            ):
                raise ValueError(
                    "Packaged operation publication, source preservation or cleanup failed."
                )
        return {
            "startup": "passed",
            "operation": "passed" if operation else "not_requested",
            "relocated_unicode_path": True,
            "python_on_path": False,
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--executable", type=Path, required=True)
    parser.add_argument("--mode", choices=("onedir", "onefile"), required=True)
    args = parser.parse_args()
    try:
        evidence = smoke(args.executable, args.mode)
    except Exception:
        raise SystemExit(
            "Packaged startup/operation smoke failed; private paths and logs are withheld."
        ) from None
    print(json.dumps(evidence, sort_keys=True))


if __name__ == "__main__":
    main()
