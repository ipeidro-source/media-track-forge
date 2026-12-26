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
    """Run a relocated executable and return evidence of its startup and real operations."""
    from mediatrack_forge.application.inspection import InspectionService
    from mediatrack_forge.build_identity import checkout_identity
    from mediatrack_forge.infrastructure.ffmpeg_process import FFmpegProcessRunner
    from mediatrack_forge.infrastructure.ffprobe import FFprobeAdapter
    from mediatrack_forge.infrastructure.subprocess_options import quiet_creation_flags

    executable = executable.resolve(strict=True)
    build = checkout_identity(ROOT, packaged=True)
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
        compatible_source, compatible_output = folder / "two-ac3.avi", folder / "validated.mkv"
        subtitle = folder / "synthetic.srt"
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
                creationflags=quiet_creation_flags(),
            )
            digest = hashlib.sha256(source.read_bytes()).hexdigest()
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
                    "-map",
                    "1:a:0",
                    "-c:v",
                    "mpeg4",
                    "-c:a",
                    "ac3",
                    "-ac",
                    "2",
                    str(compatible_source),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=30,
                creationflags=quiet_creation_flags(),
            )
            subtitle.write_bytes(
                "1\n00:00:00,000 --> 00:00:00,200\nSynthetic caf\u00e9\n".encode("utf-16")
            )
            compatible_hash = hashlib.sha256(compatible_source.read_bytes()).hexdigest()
            subtitle_hash = hashlib.sha256(subtitle.read_bytes()).hexdigest()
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
            if shutil.which("git"):
                raise ValueError("Packaged smoke must run without Git on PATH.")
            os.environ["MTF_PACKAGED_SMOKE"] = "1"
            os.chdir(empty_cwd)
            console_counts = {}
            for kind in ["startup", "operation", "compatibility"] if operation else ["startup"]:
                report = folder / (kind + "-report.json")
                request = folder / (kind + "-request.json")
                request.write_text(
                    json.dumps(
                        {
                            "mode": kind,
                            "source": str(compatible_source if kind == "compatibility" else source),
                            "destination": str(
                                compatible_output if kind == "compatibility" else destination
                            ),
                            "subtitle": str(subtitle),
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
                        evidence = json.loads(report.read_text(encoding="utf-8"))
                        print(json.dumps({"mode": kind, "report": evidence}))
                    raise ValueError(
                        "The packaged process did not exit safely within its smoke deadline."
                    )
                evidence = json.loads(report.read_text(encoding="utf-8"))
                if evidence.pop("console_policy_verified", False) is not True:
                    raise ValueError("A real packaged child lacked console suppression.")
                count = evidence.pop("console_subprocesses", -1)
                if not isinstance(count, int) or (count != 0 if kind == "startup" else count < 1):
                    raise ValueError("Packaged console-policy evidence is missing.")
                console_counts[kind] = count
                if evidence != {
                    "status": "ok",
                    "gui_event": True,
                    "normal_shutdown": True,
                    "mode": kind,
                    "build": build.details,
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
            compatible = InspectionService(FFprobeAdapter(ffprobe)).inspect(compatible_output)
            if (
                [s.codec for s in compatible.streams] != ["mpeg4", "ac3", "ac3", "subrip"]
                or hashlib.sha256(compatible_source.read_bytes()).hexdigest() != compatible_hash
                or hashlib.sha256(subtitle.read_bytes()).hexdigest() != subtitle_hash
            ):
                raise ValueError("Packaged AC3/non-UTF-8 subtitle validation failed.")
        return {
            "startup": "passed",
            "operation": "passed" if operation else "not_requested",
            "compatibility_operation": "passed" if operation else "not_requested",
            "relocated_unicode_path": True,
            "python_on_path": False,
            "console_policy_verified": True,
            "console_subprocesses": console_counts,
        }


def main() -> None:
    """Test one executable and report failures without private details."""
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
