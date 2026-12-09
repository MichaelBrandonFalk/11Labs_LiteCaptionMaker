"""Stable desktop identities and metadata used only by release tooling."""

import json
import os
import re
from pathlib import Path

from . import __version__

APP_ID = "11labs_litecaptionmaker"
DISPLAY_NAME = "ElevenLabs Lite Caption Maker"
BUNDLE_ID = "com.elevenlabshelper.app"
PACKAGE_NAME = "elevenlabs-helper"
EXECUTABLE_NAME = "ElevenLabs Helper"
ARTIFACTS = {
    "ElevenLabs-Helper-arm64.dmg": ("macos", "arm64", "dmg"),
    "ElevenLabs-Helper-x86_64.dmg": ("macos", "x64", "dmg"),
    "ElevenLabs-Helper-windows-x86_64.zip": ("windows", "x64", "zip"),
    "ElevenLabs-Helper-linux-amd64.deb": ("linux", "x64", "deb"),
}


def release_version(value: str = __version__) -> str:
    if not re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", value):
        raise ValueError("Release version must be MAJOR.MINOR.PATCH")
    if value == "0.0.0":
        raise ValueError("0.0.0 is not a release version")
    return value


def write_portable_version(directory: Path) -> None:
    (directory / "app-version.json").write_text(
        json.dumps({"appId": APP_ID, "version": release_version()}, indent=2) + "\n",
        encoding="utf-8", newline="\n",
    )


def check_release_tag() -> None:
    tag = os.environ.get("GITHUB_REF", "")
    if tag.startswith("refs/tags/") and tag != "refs/tags/v" + release_version():
        raise ValueError("Release tag does not match the canonical package version")


def windows_version_resource():
    from PyInstaller.utils.win32.versioninfo import (
        FixedFileInfo, StringFileInfo, StringStruct, StringTable,
        VarFileInfo, VarStruct, VSVersionInfo,
    )

    version = release_version()
    numbers = tuple(int(part) for part in version.split(".")) + (0,)
    return VSVersionInfo(
        ffi=FixedFileInfo(filevers=numbers, prodvers=numbers, mask=0x3F,
                          flags=0, OS=0x40004, fileType=1, subtype=0, date=(0, 0)),
        kids=[StringFileInfo([StringTable("040904B0", [
            StringStruct("FileDescription", DISPLAY_NAME),
            StringStruct("ProductName", DISPLAY_NAME),
            StringStruct("InternalName", PACKAGE_NAME),
            StringStruct("OriginalFilename", EXECUTABLE_NAME + ".exe"),
            StringStruct("FileVersion", version),
            StringStruct("ProductVersion", version),
        ])]), VarFileInfo([VarStruct("Translation", [1033, 1200])])],
    )
