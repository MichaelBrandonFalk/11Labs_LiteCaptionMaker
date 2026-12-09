# Sweet Suite Desktop Integration

The catalog app ID is **`11labs_litecaptionmaker`**. The public producer manifest is
`https://michaelbrandonfalk.github.io/11Labs_LiteCaptionMaker/sweet-suite-release.json`.
There is one desktop edition. The browser tool and standalone CLI are not manifest downloads.

## Installed Identities

| Platform | Stable identity and installed name | Version detection |
| --- | --- | --- |
| macOS arm64 / x64 | `com.elevenlabshelper.app`; `ElevenLabs Helper.app`; CFBundleName and CFBundleDisplayName `ElevenLabs Helper` | CFBundleShortVersionString; existing v0.1.11 is correct |
| Windows x64 portable ZIP | `ElevenLabs Helper/ElevenLabs Helper.exe`; ProductName `ElevenLabs Lite Caption Maker` from v0.1.12 | EXE ProductVersion and FileVersion, plus sibling `app-version.json` containing appId and version |
| Linux Mint x64 DEB | Package `elevenlabs-helper`; launcher `elevenlabs-helper.desktop`, Name `ElevenLabs Lite Caption Maker`; executable `/opt/elevenlabs-helper/ElevenLabs Helper` | DPKG Package and Version; existing v0.1.11 is correct |

Sweet Suite should recognize the display-name aliases **ElevenLabs Helper** and
**ElevenLabs Lite Caption Maker**. Distribution filenames also retain the
`ElevenLabs-Helper` prefix. These are aliases of the same app, not separate editions.
The Python distribution name is `elevenlabs-helper`; its CLI is not a desktop installer.

Windows has always been portable: there is no MSI ProductCode, installer AppId,
uninstaller, or uninstall-registry entry to preserve. Consequently DisplayName and
DisplayVersion in the Windows uninstall registry do not exist. Do not create a
fake uninstall registration for the ZIP. v0.1.11 and older Windows executables have
no PE version resource or portable version file; they cannot provide a trustworthy
installed version through these mechanisms. v0.1.12 and later support both.
The `_internal` directory stays next to the EXE. The new `app-version.json` is
also in that directory beside the EXE, not inside `_internal`.

## Version Source

`elevenlabs_helper.__version__` is the only canonical MAJOR.MINOR.PATCH value.
Setuptools reads it through dynamic version metadata. Package builders derive
macOS plist fields, Windows version resources, portable metadata and the DEB
Version from it. Tag builds require an exact `v<version>` match. Versions never
fall back to `0.0.0`.

```bash
python scripts/set_version.py 0.1.13
```

The manifest stores a version on every download. The initial integration reuses
the unchanged v0.1.11 macOS DMGs and Linux DEB and publishes only a new v0.1.12
Windows ZIP. Correct existing installers are not repackaged just for the manifest.

## Verification and Publication

`scripts/verify_desktop_package.py` inspects the final DMG, ZIP or DEB and emits
`<installer>.verified.json`. It checks package identity, installed version,
binary architecture, and the exact final file's SHA-256. Windows CI also reads
the extracted EXE using PowerShell VersionInfo and checks the portable JSON.
Linux builds check the installed DPKG version; macOS checks both DMG architectures.

Existing v0.1.11 macOS/Linux verification records are retained under `verified/`.
They were generated from downloaded public installers, without modifying those
installers. DMGs were mounted read-only and checked with plist parsing and lipo.
The DEB control metadata and the executable's ELF architecture were inspected;
the existing DEB was not reinstalled during this integration audit.

`scripts/build_sweet_suite_manifest.py` selects the newest published stable build
for each known desktop OS/architecture/format. It requires matching verification
evidence, downloads the final public HTTPS file to recompute SHA-256, validates
the record's installed metadata and emits the shared schema at
`docs/sweet-suite-release.json`. A missing or failed check aborts publication and
leaves the last good manifest intact; an unverified newer build is not silently
replaced with an older record.

Normal version tags build all platforms. For an intentionally platform-specific
release, push the release commit/tag with `[skip ci]` in the commit message, then
manually dispatch **Build Windows and Linux apps** at the tag with `platform` set
to `windows` or `linux`. This avoids rebuilding correct existing packages.
The initial v0.1.12 release uses this Windows-only path.

The **Publish Sweet Suite manifest** workflow runs after successful desktop build
workflows or on manual dispatch. It checks the final public assets and evidence,
commits only the generated manifest to the existing `main:/docs` Pages source,
and explicitly requests a Pages build. It does not install Sweet Suite, implement
its reader, or add any updater to this app.
