"""Check native wheel availability before the optional Windows compatibility jobs.

Run with the interpreter under test. Only a successful package index query can
classify a missing wheel as an expected platform limitation. Installation,
imports and the supported Windows matrix remain separate, mandatory checks.
"""
import json
import os
from pathlib import Path
import sys
from urllib.request import Request, urlopen

from packaging.specifiers import SpecifierSet
from packaging.tags import sys_tags
from packaging.utils import canonicalize_name, parse_wheel_filename


# PySide6 is a direct dependency. The two native speech packages are required
# by faster-whisper 1.x. Leave full dependency resolution and versions to pip.
NATIVE = ("PySide6", "onnxruntime", "ctranslate2")


def has_wheel(project, index, tags, python_version):
    """Use the target's tags (including abi3) and each wheel's Requires-Python."""
    name = canonicalize_name(project)
    if canonicalize_name(index["name"]) != name or not index["files"]:
        raise ValueError(f"Invalid or empty package index for {project}")
    for file in reversed(index["files"]):
        filename = file["filename"]
        if not filename.endswith(".whl") or file.get("yanked", False) is not False:
            continue
        package, version, _, wheel_tags = parse_wheel_filename(filename)
        if package != name or version.is_prerelease or tags.isdisjoint(wheel_tags):
            continue
        if SpecifierSet(file.get("requires-python") or "").contains(python_version):
            return True
    return False


def fetch_index(project):
    request = Request(f"https://pypi.org/simple/{canonicalize_name(project)}/",
                      headers={"Accept": "application/vnd.pypi.simple.v1+json"})
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def probe(expected):
    minor = f"{sys.version_info.major}.{sys.version_info.minor}"
    tags = set(sys_tags())
    if minor != expected or not any(t.platform == "win_amd64" for t in tags):
        raise RuntimeError(f"Expected Python {expected} on Windows x64, got {sys.version}")
    version = f"{minor}.{sys.version_info.micro}"
    missing = [p for p in NATIVE if not has_wheel(p, fetch_index(p), tags, version)]
    if missing:
        message = ("Missing compatible Windows x64 wheels for " + ", ".join(missing)
                   + ". Full install and imports skipped. The installer fallback is tested on Python 3.14.")
    else:
        message = "Native wheels found. Proceeding with the full install and import checks."
    print(f"Python {minor}: {message}")
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as summary:
        summary.write(f"### Python {minor} on Windows x64\n\n{message}\n")
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
        output.write(f"ready={'false' if missing else 'true'}\n")


if __name__ == "__main__":
    probe(sys.argv[1])
