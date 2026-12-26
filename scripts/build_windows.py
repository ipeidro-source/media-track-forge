"""Isolated onedir/onefile recipe shared by local verification and CI."""

import argparse
import os
import shutil
import subprocess
import sys
from importlib.metadata import distribution
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]


def main() -> None:
    """Build the requested distribution and place the license notices next to it."""
    from mediatrack_forge.build_identity import RESOURCE, checkout_identity
    from mediatrack_forge.distribution_metadata import version_resource
    from mediatrack_forge.infrastructure.subprocess_options import quiet_creation_flags

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("onedir", "onefile"), required=True)
    args = parser.parse_args()
    if sys.platform != "win32":
        raise SystemExit("Windows builds require native Windows x64 Python.")
    resources = ROOT / "build" / args.mode
    resources.mkdir(parents=True, exist_ok=True)
    version = resources / "version.txt"
    version.write_text(version_resource(), encoding="utf-8")
    spec = resources / "application.spec"
    notices = resources / "notices"
    icon = ROOT / "src/mediatrack_forge/app.ico"
    identity = resources / RESOURCE
    identity.write_bytes(checkout_identity(ROOT, packaged=True).encoded())
    assets = [(str(path), "mediatrack_forge") for path in (icon, identity)]
    # The application reads its version from here. The rest of the installed metadata contains
    # the path of the checkout.
    package = distribution("mediatrack-forge")
    metadata = Path(str(package.locate_file(f"mediatrack_forge-{package.version}.dist-info")))
    assets.append((str(metadata / "METADATA"), metadata.name))
    # This generated spec is private build input; absolute analysis paths never ship.
    prefix = f"import sys\nsys.path[:0] = {[str(ROOT), str(ROOT / 'src')]!r}\n"
    prefix += (
        "from PyInstaller.utils.hooks import collect_data_files\n"
        "from scripts.windows_licenses import prepare\nfrom pathlib import Path\n"
    )
    prefix += (
        f"a = Analysis([{str(ROOT / 'scripts/desktop_entry.py')!r}], "
        f"pathex={[str(ROOT / 'src')]!r}, datas=collect_data_files('customtkinter') + {assets!r}, "
        "excludes=['pytest','mypy','pip','pefile','PyInstaller','setuptools','build','wheel'])\n"
    )
    prefix += f"prepare(Path({str(ROOT)!r}), Path({str(notices)!r}), a.pure, a.binaries, a.datas)\n"
    prefix += f"a.datas += Tree({str(notices)!r}, prefix='notices')\npyz = PYZ(a.pure)\n"
    options = (
        f"name='MediaTrackForge', console=False, icon={str(icon)!r}, "
        f"version={str(version)!r}, upx=False"
    )
    if args.mode == "onedir":
        spec.write_text(
            prefix
            + f"exe = EXE(pyz, a.scripts, [], exclude_binaries=True, {options})\n"
            + "coll = COLLECT(exe, a.binaries, a.datas, name='MediaTrackForge', upx=False)\n",
            encoding="utf-8",
        )
    else:
        spec.write_text(
            prefix + f"exe = EXE(pyz, a.scripts, a.binaries, a.datas, {options})\n",
            encoding="utf-8",
        )
    log_path = ROOT / ".tools" / ("pyinstaller-" + args.mode + ".log")
    log_path.parent.mkdir(exist_ok=True)
    with log_path.open("wb") as log:
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "PyInstaller",
                "--noconfirm",
                "--clean",
                "--distpath",
                str(ROOT / "dist" / args.mode),
                "--workpath",
                str(resources / "work"),
                str(spec),
            ],
            cwd=ROOT,
            stdout=log,
            stderr=subprocess.STDOUT,
            timeout=600,
            env=os.environ.copy(),
            creationflags=quiet_creation_flags(),
        )
    if result.returncode:
        raise SystemExit("Windows construction failed; inspect the private build log locally.")
    companion = ROOT / "dist" / args.mode
    if args.mode == "onedir":
        companion /= "MediaTrackForge"
    for notice in notices.iterdir():
        shutil.copyfile(notice, companion / notice.name)
    print(
        "Constructed "
        + args.mode
        + " distribution; private analysis logs are not publication artifacts."
    )


if __name__ == "__main__":
    main()
