"""Inspect final installer bytes without running the application; emit release evidence."""

from __future__ import annotations

import argparse
from email.parser import Parser
import hashlib
import json
from pathlib import Path
import plistlib
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from elevenlabs_helper.packaging_metadata import (
    APP_ID, ARTIFACTS, BUNDLE_ID, DISPLAY_NAME, PACKAGE_NAME, release_version,
)
from elevenlabs_helper import __version__


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def mac_metadata(path: Path, version: str, arch: str) -> dict:
    with TemporaryDirectory() as temporary:
        mount = Path(temporary) / "volume"
        subprocess.run(["hdiutil", "attach", "-readonly", "-nobrowse", "-mountpoint", str(mount), str(path)],
                       check=True, stdout=subprocess.DEVNULL)
        try:
            app = mount / "ElevenLabs Helper.app"
            metadata = plistlib.loads((app / "Contents/Info.plist").read_bytes())
            require(metadata.get("CFBundleIdentifier") == BUNDLE_ID, "macOS bundle ID changed")
            require(metadata.get("CFBundleShortVersionString") == version, "macOS installed version mismatch")
            binary = app / "Contents/MacOS" / metadata["CFBundleExecutable"]
            architectures = subprocess.check_output(["lipo", "-archs", str(binary)], text=True).split()
            require(set(architectures) == ({"arm64"} if arch == "arm64" else {"x86_64"}),
                    "macOS binary architecture mismatch")
            return {key: metadata.get(key) for key in (
                "CFBundleIdentifier", "CFBundleShortVersionString", "CFBundleVersion",
                "CFBundleName", "CFBundleDisplayName", "CFBundleExecutable",
            )} | {"binaryArchitectures": architectures, "bundleName": app.name}
        finally:
            subprocess.run(["hdiutil", "detach", str(mount)], check=True, stdout=subprocess.DEVNULL)


def deb_metadata(path: Path, version: str, arch: str) -> dict:
    members = subprocess.check_output(["ar", "-t", str(path)], text=True).splitlines()

    def member(prefix: str, name: str) -> bytes:
        archive = next(item for item in members if item.startswith(prefix))
        data = subprocess.check_output(["ar", "-p", str(path), archive])
        return subprocess.run(["tar", "-xOf", "-", name], input=data,
                              stdout=subprocess.PIPE, check=True).stdout

    control = Parser().parsestr(member("control.tar", "./control").decode())
    require(control["Package"] == PACKAGE_NAME, "DEB package identity changed")
    require(control["Version"] == version, "DEB installed version mismatch")
    require(control["Architecture"] == "amd64" and arch == "x64", "DEB architecture mismatch")
    executable = "/opt/elevenlabs-helper/ElevenLabs Helper"
    binary = member("data.tar", "." + executable)
    require(binary[:4] == b"\x7fELF", "DEB executable is not ELF")
    endian = "<" if binary[5] == 1 else ">"
    require(struct.unpack_from(endian + "H", binary, 18)[0] == 62, "DEB executable is not x64")
    return {key: control[key] for key in ("Package", "Version", "Architecture", "Description")} | {
        "executable": executable, "elfMachine": 62,
    }


def windows_metadata(path: Path, version: str, arch: str) -> dict:
    import pefile

    executable = "ElevenLabs Helper/ElevenLabs Helper.exe"
    with zipfile.ZipFile(path) as archive:
        pe = pefile.PE(data=archive.read(executable))
        require(pe.FILE_HEADER.Machine == 0x8664 and arch == "x64", "Windows binary is not x64")
        strings = {}
        for group in getattr(pe, "FileInfo", []):
            for item in group:
                for table in getattr(item, "StringTable", []):
                    strings.update({key.decode(): value.decode() for key, value in table.entries.items()})
        require(strings.get("ProductVersion") == version, "Windows ProductVersion mismatch or missing")
        require(strings.get("FileVersion") == version, "Windows FileVersion mismatch or missing")
        require(strings.get("ProductName") == DISPLAY_NAME, "Windows ProductName mismatch")
        fixed = pe.VS_FIXEDFILEINFO[0]
        actual = (fixed.ProductVersionMS >> 16, fixed.ProductVersionMS & 65535,
                  fixed.ProductVersionLS >> 16, fixed.ProductVersionLS & 65535)
        require(actual == tuple(map(int, version.split("."))) + (0,), "Windows fixed ProductVersion mismatch")
        portable = json.loads(archive.read("ElevenLabs Helper/app-version.json"))
        require(portable == {"appId": APP_ID, "version": version}, "Portable metadata mismatch")
        return {key: strings[key] for key in ("ProductVersion", "FileVersion", "ProductName", "OriginalFilename")} | {
            "executable": executable, "portable": portable, "peMachine": "0x8664",
        }


def verify(path: Path, version: str) -> dict:
    version = release_version(version)
    os_name, arch, package_format = ARTIFACTS[path.name]
    readers = {"macos": mac_metadata, "linux": deb_metadata, "windows": windows_metadata}
    metadata = readers[os_name](path.resolve(), version, arch)
    with path.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"verified": True, "filename": path.name, "version": version,
            "os": os_name, "arch": arch, "format": package_format,
            "sha256": checksum, "metadata": metadata}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--version", default=__version__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = json.dumps(verify(args.artifact, args.version), indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(result, encoding="utf-8", newline="\n")
    else:
        print(result, end="")
