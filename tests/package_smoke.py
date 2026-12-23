"""Load the release ZIP in two clean, isolated HA Core processes."""

import asyncio
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

DOMAIN = "tplink_local"


async def check(root, phase):
    from homeassistant import bootstrap, loader
    from homeassistant import config_entries as ce
    from homeassistant.core import HomeAssistant

    hass = HomeAssistant(root)
    loader.async_setup(hass)
    hass.config.skip_pip = True
    manager = hass.config_entries = ce.ConfigEntries(hass, {})
    assert await bootstrap.async_load_base_functionality(hass)
    # Keep discovery broadcasts and native hardware setup out of this smoke test.
    hass.config.components.update({"tplink", "persistent_notification"})
    if phase == "create":
        form = await manager.flow.async_init(DOMAIN, context={"source": "user"})
        assert form["step_id"] == "user"
        result = await manager.flow.async_configure(
            form["flow_id"],
            {"username": "example@example.invalid", "password": "test-only"},
        )
        assert result["type"] == "create_entry"
    else:
        (saved,) = manager.async_entries(DOMAIN)
        assert await manager.async_setup(saved.entry_id)
    (entry,) = manager.async_entries(DOMAIN)
    assert entry.state is ce.ConfigEntryState.LOADED, entry.state
    from custom_components.tplink_local import KEY, vault

    assert Path(vault.__file__).is_relative_to(root)
    account = await hass.async_add_executor_job(
        vault.open_account, hass.config.path(KEY), entry.data["sealed"]
    )
    assert account["password"] == "test-only"
    options = await manager.options.async_init(entry.entry_id)
    assert options["step_id"] == "settings"
    if phase == "create":
        data = options["data_schema"]({"networks": "10.24.0.0/16", "notify": False})
        saved_options = await manager.options.async_configure(options["flow_id"], data)
        assert saved_options["type"] == "create_entry", saved_options
        await hass.async_block_till_done()
    assert entry.options["networks"] == "10.24.0.0/16"
    assert not entry.options["notify"]
    assert entry.state is ce.ConfigEntryState.LOADED
    assert await manager.async_unload(entry.entry_id)
    await hass.async_stop(force=True)
    print(phase, "passed", flush=True)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        asyncio.run(check(*sys.argv[1:]))
    else:
        with tempfile.TemporaryDirectory() as directory:
            base = Path(__file__).resolve().parents[1]
            manifest = base / "custom_components" / DOMAIN / "manifest.json"
            version = json.loads(manifest.read_text())["version"]
            with ZipFile(base / f"dist/tplink-local-{version}.zip") as archive:
                assert {
                    str(p.relative_to(base))
                    for p in (base / "custom_components" / DOMAIN).rglob("*")
                    if p.suffix in {".json", ".py", ".png"}
                } == set(archive.namelist())
                for n in archive.namelist():
                    assert (
                        n.startswith("custom_components/tplink_local/")
                        and ".." not in Path(n).parts
                    )
                    assert (base / n).read_bytes() == archive.read(n)
                archive.extractall(directory)
            for phase in ("create", "restart"):
                subprocess.run(
                    [
                        sys.executable,
                        "-I",
                        str(Path(__file__).resolve()),
                        directory,
                        phase,
                    ],
                    cwd=directory,
                    check=True,
                    timeout=60,
                )
