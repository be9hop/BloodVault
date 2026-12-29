"""Build an ad-hoc signed local macOS app with the Blood toolchain and Xcode CLT."""
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"


def run(*args):
    subprocess.run(args, cwd=ROOT, check=True)


def main():
    if sys.platform != "darwin":
        raise SystemExit("Build the app on macOS.")
    os.environ.setdefault("MACOSX_DEPLOYMENT_TARGET", "15.0")
    DIST.mkdir(exist_ok=True)
    destination = DIST / "BloodVault.app"
    with tempfile.TemporaryDirectory(dir=DIST) as temp:
        app = Path(temp) / destination.name
        contents = app / "Contents"
        binary = contents / "MacOS" / "BloodVault"
        resources = contents / "Resources"
        binary.parent.mkdir(parents=True)
        resources.mkdir()
        run("blood", "build", "-o", binary)
        helper = binary.with_name("BloodVaultBackup")
        run("xcrun", "swiftc", "-O", "tools/backup.swift", "-o", helper)
        run("codesign", "--force", "--sign", "-", "--timestamp=none", helper)
        version = subprocess.check_output([binary, "--version"], text=True).strip().split()[-1]
        iconset = Path(temp) / "BloodVault.iconset"
        iconset.mkdir()
        run("xcrun", "swift", "tools/mac_icon.swift", iconset)
        run("iconutil", "-c", "icns", "-o", resources / "BloodVault.icns", iconset)
        for companion in ("sync.py", "sync-requirements.txt", "pilot.py", "mcp_client.py"):
            shutil.copyfile(ROOT / "tools" / companion, resources / companion)
        shutil.copyfile(ROOT / "LICENSE", resources / "LICENSE")
        shutil.copyfile(ROOT / "vendor/quickjs/LICENSE", resources / "QuickJS-LICENSE")
        info = dict(
            CFBundleName="BloodVault", CFBundleDisplayName="BloodVault",
            CFBundleIdentifier="com.be9hop.bloodvault", CFBundleExecutable=binary.name,
            CFBundlePackageType="APPL", CFBundleIconFile="BloodVault.icns",
            CFBundleShortVersionString=version, CFBundleVersion=version,
            LSMinimumSystemVersion="15.0", NSHighResolutionCapable=True,
            LSApplicationCategoryType="public.app-category.productivity",
        )
        (contents / "Info.plist").write_bytes(plistlib.dumps(info))
        run("codesign", "--force", "--sign", "-", "--timestamp=none", app)
        run("codesign", "--verify", "--strict", app)
        if destination.exists():
            destination.rename(Path(temp) / "previous.app")
        app.rename(destination)
    print(destination)


if __name__ == "__main__":
    main()
