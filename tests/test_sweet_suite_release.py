"""Release metadata must identify the exact final public desktop packages."""

import copy
import json

import pytest

from elevenlabs_helper import __version__
from elevenlabs_helper.packaging_metadata import (
    APP_ID, ARTIFACTS, BUNDLE_ID, DISPLAY_NAME, PACKAGE_NAME,
    check_release_tag, release_version, write_portable_version,
)
from scripts.build_sweet_suite_manifest import build_manifest, validate_evidence


def sample_evidence(filename, version):
    os_name, arch, package_format = ARTIFACTS[filename]
    metadata = {
        "macos": {"CFBundleIdentifier": BUNDLE_ID, "CFBundleShortVersionString": version,
                  "binaryArchitectures": ["arm64" if arch == "arm64" else "x86_64"]},
        "windows": {"ProductVersion": version, "FileVersion": version, "ProductName": DISPLAY_NAME,
                    "peMachine": "0x8664", "portable": {"appId": APP_ID, "version": version}},
        "linux": {"Package": PACKAGE_NAME, "Version": version, "Architecture": "amd64", "elfMachine": 62},
    }[os_name]
    return dict(verified=True, filename=filename, version=version, os=os_name, arch=arch,
                format=package_format, sha256="a" * 64, metadata=metadata)


def release_fixture():
    assets = [dict(name=name, state="uploaded", digest="sha256:" + "a" * 64,
                   browser_download_url=f"https://github.com/MichaelBrandonFalk/11Labs_LiteCaptionMaker/releases/download/v0.1.11/{name}")
              for name in ARTIFACTS]
    releases = [dict(tag_name="v0.1.11", draft=False, prerelease=False, assets=assets)]
    evidence = [sample_evidence(name, "0.1.11") for name in ARTIFACTS]
    return releases, evidence


def test_manifest_supports_independent_platform_versions_and_ignores_cli():
    releases, evidence = release_fixture()
    windows = "ElevenLabs-Helper-windows-x86_64.zip"
    newer_asset = dict(releases[0]["assets"][2])
    newer_asset["browser_download_url"] = newer_asset["browser_download_url"].replace("v0.1.11", "v0.1.12")
    releases.append(dict(tag_name="v0.1.12", draft=False, prerelease=False,
                         assets=[newer_asset, {"name": "standalone-cli.zip"}, {"name": "browser-tool.zip"}]))
    evidence.append(sample_evidence(windows, "0.1.12"))
    manifest = build_manifest(releases, evidence, checksum=lambda url: "a" * 64)
    assert manifest["appId"] == "11labs_litecaptionmaker"
    assert manifest["schemaVersion"] == 1
    assert len(manifest["downloads"]) == 4
    assert {item["version"] for item in manifest["downloads"] if item["os"] == "windows"} == {"0.1.12"}
    assert {item["version"] for item in manifest["downloads"] if item["os"] != "windows"} == {"0.1.11"}
    assert all(set(item) == {"version", "os", "arch", "format", "url", "sha256"} for item in manifest["downloads"])


@pytest.mark.parametrize("change,expected", [
    ("checksum", "checksum mismatch"),
    ("identity", "metadata is unverified"),
    ("version", "evidence mismatch"),
    ("missing", "no verified metadata"),
    ("url", "unexpected installer URL"),
])
def test_manifest_refuses_unverified_installer(change, expected):
    releases, evidence = release_fixture()
    checksum = "a" * 64
    if change == "checksum":
        checksum = "b" * 64
    elif change == "identity":
        evidence[0]["metadata"]["CFBundleIdentifier"] = "wrong.id"
    elif change == "version":
        evidence[0]["metadata"]["CFBundleShortVersionString"] = "9.9.9"
        expected = "metadata is unverified"
    elif change == "missing":
        evidence.pop(0)
    else:
        releases[0]["assets"][0]["browser_download_url"] = "http://example.com/file.dmg"
    with pytest.raises(ValueError, match=expected):
        build_manifest(releases, evidence, checksum=lambda url: checksum)


def test_latest_unverified_build_does_not_fall_back_to_old_version():
    releases, evidence = release_fixture()
    newer = copy.deepcopy(releases[0])
    newer["tag_name"] = "v0.1.12"
    newer["assets"] = [newer["assets"][0]]
    newer["assets"][0]["browser_download_url"] = newer["assets"][0]["browser_download_url"].replace("v0.1.11", "v0.1.12")
    releases.append(newer)
    with pytest.raises(ValueError, match="no verified metadata"):
        build_manifest(releases, evidence, checksum=lambda url: "a" * 64)


def test_portable_version_is_beside_executable_and_uses_canonical_version(tmp_path):
    write_portable_version(tmp_path)
    assert json.loads((tmp_path / "app-version.json").read_text()) == {"appId": APP_ID, "version": __version__}


@pytest.mark.parametrize("value", ["0.0.0", "01.2.3", "1.2", "1.2.3-beta", "v1.2.3"])
def test_canonical_version_rejects_placeholder_and_non_triplets(value):
    with pytest.raises(ValueError):
        release_version(value)


def test_tag_must_match_canonical_version(monkeypatch):
    monkeypatch.setenv("GITHUB_REF", "refs/tags/v9.9.9")
    with pytest.raises(ValueError, match="canonical"):
        check_release_tag()


def test_portable_wrong_app_id_is_rejected():
    name = "ElevenLabs-Helper-windows-x86_64.zip"
    evidence = sample_evidence(name, "0.1.12")
    evidence["metadata"]["portable"]["appId"] = "renamed-app"
    with pytest.raises(ValueError, match="unverified"):
        validate_evidence(evidence, name, "0.1.12")
