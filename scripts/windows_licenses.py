"""Inventory actual analysis inputs and retain their installed redistribution notices."""

import hashlib
import json
import ssl
import sys
import tkinter
from importlib.metadata import distribution, packages_distributions
from pathlib import Path
from typing import Any


def prepare(
    root: Path, target: Path, pure: list[Any], binaries: list[Any], data: list[Any]
) -> None:
    """Write the notices and the component inventory of the analyzed files.

    Raises:
        ValueError: If a redistributed component has no license notice.
    """
    target.mkdir(parents=True, exist_ok=True)
    owners = packages_distributions()
    names = {name for item in pure for name in owners.get(item[0].split(".")[0], [])}
    names.discard("mediatrack-forge")
    names.add("pyinstaller")  # The bootloader and frozen runtime support are redistributed.
    sections = []
    components: list[dict[str, Any]] = []
    for name in sorted(names):
        package = distribution(name)
        files = [
            p
            for p in package.files or []
            if ".dist-info/" in str(p).replace("\\", "/")
            and p.name.lower().startswith(("license", "copying", "notice"))
        ]
        if not files:
            raise ValueError("An analyzed distribution has no installed license notice: " + name)
        digests = []
        for item in sorted(files):
            raw = Path(str(package.locate_file(item))).read_bytes()
            sections.append((name + " " + package.version + " / " + item.name, raw.decode("utf-8")))
            digests.append(hashlib.sha256(raw).hexdigest())
        components.append({"name": name, "version": package.version, "notice_sha256": digests})
    base = Path(sys.base_prefix)
    python_license = base / "LICENSE.txt"
    tk_licenses = list((base / "tcl").glob("tk*/license.terms"))
    if not python_license.is_file() or not tk_licenses:
        raise ValueError("The Windows Python distribution must include Python and Tk notices.")
    sections.append(
        (
            "Python " + sys.version.split()[0] + " and bundled third-party notices",
            python_license.read_text(encoding="utf-8"),
        )
    )
    components.append({"name": "Python runtime", "version": sys.version.split()[0]})
    components.append({"name": "Tcl", "version": str(tkinter.Tcl().call("info", "patchlevel"))})
    components.append({"name": "Tk", "version": str(tkinter.TkVersion)})
    for tk_license in tk_licenses:
        sections.append(("Installed Tk license", tk_license.read_text(encoding="utf-8")))
    for name in ("Tcl", "Roboto", "OpenSSL"):
        sections.append(
            (
                name + " redistribution notice",
                (root / "licenses" / (name + "-LICENSE.txt")).read_text(encoding="utf-8"),
            )
        )
    components.append(
        {"name": "OpenSSL", "version": ssl.OPENSSL_VERSION, "scope": "CPython crypto runtime"}
    )
    font_files = [item for item in data if str(item[0]).lower().endswith((".ttf", ".otf"))]
    components.append(
        {
            "name": "CustomTkinter fonts",
            "files": [str(item[0]).replace("\\", "/") for item in font_files],
        }
    )
    (target / "THIRD_PARTY_NOTICES.txt").write_text(
        "\n\n".join(title + "\n" + text for title, text in sections), encoding="utf-8"
    )
    inventory = {
        "components": components,
        "python_modules": sorted(item[0] for item in pure),
        "runtime_files": sorted(str(item[0]).replace("\\", "/") for item in binaries + data),
    }
    (target / "THIRD_PARTY_COMPONENTS.json").write_text(
        json.dumps(inventory, indent=2) + "\n", encoding="utf-8"
    )
    (target / "LICENSE.txt").write_bytes((root / "LICENSE").read_bytes())
    (target / "PORTABLE-USAGE.md").write_bytes((root / "docs/PORTABLE-USAGE.md").read_bytes())
