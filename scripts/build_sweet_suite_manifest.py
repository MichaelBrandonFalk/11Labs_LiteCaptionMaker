"""Publish only the latest verified, public desktop installers for Sweet Suite."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from elevenlabs_helper.packaging_metadata import (
    APP_ID, ARTIFACTS, BUNDLE_ID, DISPLAY_NAME, PACKAGE_NAME, release_version,
)

REPOSITORY = "MichaelBrandonFalk/11Labs_LiteCaptionMaker"


def fetch_json(url: str):
    with urlopen(Request(url, headers={"User-Agent": "SweetSuiteRelease/1"}), timeout=60) as response:
        return json.load(response)


def public_sha256(url: str) -> str:
    if not url.startswith("https://github.com/" + REPOSITORY + "/releases/download/"):
        raise ValueError("Installer URL is not a direct public repository download")
    digest = hashlib.sha256()
    with urlopen(Request(url, headers={"User-Agent": "SweetSuiteRelease/1"}), timeout=120) as response:
        if response.status != 200 or not response.geturl().startswith("https://"):
            raise ValueError("Installer is not available through public HTTPS")
        while chunk := response.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def validate_evidence(evidence: dict, filename: str, version: str) -> None:
    os_name, arch, package_format = ARTIFACTS[filename]
    for key, expected in {"verified": True, "filename": filename, "version": version,
                          "os": os_name, "arch": arch, "format": package_format}.items():
        if evidence.get(key) != expected:
            raise ValueError(f"Package evidence mismatch: {filename} {key}")
    if not re.fullmatch(r"[0-9a-f]{64}", evidence.get("sha256", "")):
        raise ValueError("Missing or invalid verified checksum")
    metadata = evidence["metadata"]
    if os_name == "macos":
        expected_arch = ["arm64"] if arch == "arm64" else ["x86_64"]
        valid = (metadata.get("CFBundleIdentifier") == BUNDLE_ID
                 and metadata.get("CFBundleShortVersionString") == version
                 and metadata.get("binaryArchitectures") == expected_arch)
    elif os_name == "windows":
        valid = (metadata.get("ProductVersion") == version and metadata.get("FileVersion") == version
                 and metadata.get("ProductName") == DISPLAY_NAME and metadata.get("peMachine") == "0x8664"
                 and metadata.get("portable") == {"appId": APP_ID, "version": version})
    else:
        valid = (metadata.get("Package") == PACKAGE_NAME and metadata.get("Version") == version
                 and metadata.get("Architecture") == "amd64" and metadata.get("elfMachine") == 62)
    if not valid:
        raise ValueError(f"Installed metadata is unverified: {filename}")


def build_manifest(releases: list[dict], local_evidence: list[dict],
                   read_json=fetch_json, checksum=public_sha256) -> dict:
    latest = {}
    for release in releases:
        if release.get("draft") or release.get("prerelease"):
            continue
        try:
            version = release_version(release["tag_name"].removeprefix("v"))
        except (KeyError, ValueError):
            continue
        for asset in release.get("assets", []):
            filename = asset["name"]
            if filename not in ARTIFACTS:
                continue  # Browser, CLI/source archives, checksums, and reports are not downloads.
            key = ARTIFACTS[filename]
            numeric = tuple(map(int, version.split(".")))
            if key not in latest or numeric > latest[key][0]:
                latest[key] = (numeric, version, release, asset)
    if {item[3]["name"] for item in latest.values()} != set(ARTIFACTS):
        raise ValueError("A supported desktop installer is missing from public releases")
    downloads = []
    for key, (_, version, release, asset) in sorted(latest.items()):
        filename = asset["name"]
        url = asset["browser_download_url"]
        expected_url = f"https://github.com/{REPOSITORY}/releases/download/{release['tag_name']}/{filename}"
        if url != expected_url or asset.get("state") != "uploaded":
            raise ValueError(f"Non-public or unexpected installer URL: {filename}")
        report = next((item for item in release["assets"]
                       if item["name"] == filename + ".verified.json"), None)
        if report:
            if report["browser_download_url"] != expected_url + ".verified.json":
                raise ValueError("Unexpected evidence URL")
            evidence = read_json(report["browser_download_url"])
        else:
            evidence = next((item for item in local_evidence
                             if item.get("filename") == filename and item.get("version") == version), None)
        if evidence is None:
            raise ValueError(f"Latest installer has no verified metadata: {filename} {version}")
        validate_evidence(evidence, filename, version)
        actual = checksum(url)  # Public GET verifies availability and the exact published bytes.
        api_digest = asset.get("digest")
        if actual != evidence["sha256"] or (api_digest is not None and api_digest != "sha256:" + actual):
            raise ValueError(f"Published installer checksum mismatch: {filename}")
        downloads.append(dict(version=version, os=key[0], arch=key[1], format=key[2], url=url, sha256=actual))
    return {"schemaVersion": 1, "appId": APP_ID, "name": DISPLAY_NAME, "downloads": downloads}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "docs/sweet-suite-release.json")
    args = parser.parse_args()
    releases = fetch_json(f"https://api.github.com/repos/{REPOSITORY}/releases?per_page=100")
    evidence = [json.loads(path.read_text()) for path in (ROOT / "packaging/sweet-suite/verified").glob("*.json")]
    manifest = build_manifest(releases, evidence)
    serialized = json.dumps(manifest, indent=2) + "\n"
    if json.loads(serialized) != manifest:
        raise ValueError("Manifest JSON round trip failed")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(".json.tmp")
    temporary.write_text(serialized, encoding="utf-8", newline="\n")
    temporary.replace(args.output)  # A failed verification never overwrites the last good manifest.
    print(f"Verified {len(manifest['downloads'])} public desktop downloads: {args.output}")


if __name__ == "__main__":
    main()
