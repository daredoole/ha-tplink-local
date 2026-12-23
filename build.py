"""Build the manual-install ZIP from a strict allowlist."""

import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

base = Path(__file__).resolve().parent
src = base / "custom_components" / "tplink_local"
version = json.loads((src / "manifest.json").read_text())["version"]
(base / "dist").mkdir(exist_ok=True)
target = base / "dist" / f"tplink-local-{version}.zip"
stage = target.with_suffix(".tmp")
with ZipFile(stage, "w", ZIP_DEFLATED) as archive:
    for file in [
        src / "__init__.py",
        src / "config_flow.py",
        src / "diagnostics.py",
        src / "discovery.py",
        src / "vault.py",
        src / "manifest.json",
        src / "strings.json",
        src / "translations/en.json",
        src / "brand/icon.png",
    ]:
        if not file.is_file() or file.is_symlink():
            raise ValueError(file.name)
        info = ZipInfo(file.relative_to(base).as_posix())
        info.create_system = 3
        info.external_attr = 0o100644 << 16
        archive.writestr(info, file.read_bytes(), compress_type=ZIP_DEFLATED)
stage.replace(target)
