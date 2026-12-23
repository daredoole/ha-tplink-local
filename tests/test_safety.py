import asyncio
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock

import pytest
from cryptography.fernet import InvalidToken

from custom_components.tplink_local import config_flow as cf
from custom_components.tplink_local import vault
from custom_components.tplink_local.discovery import candidates

MAC = "02:00:00:00:00:08"
HOST = "192.168.57.90"
IP = "172.20.19.90"


def discovery(
    host=HOST,
    mac=MAC,
    model="S500D",
    source="dhcp",
    step="discovery_auth_confirm",
    fid="f",
):
    return {
        "flow_id": fid,
        "handler": "tplink",
        "step_id": step,
        "context": {
            "source": source,
            "unique_id": mac,
            "title_placeholders": {"host": host, "model": model},
        },
    }


@pytest.mark.parametrize(
    "kwargs",
    [
        {"host": "::1"},
        {"host": "169.254.169.254"},
        {"host": "127.0.0.1"},
        {"host": "224.0.0.2"},
        {"host": "8.8.8.8"},
        {"host": "example.org"},
        {"mac": "00:00:00:00:00:00"},
        {"mac": "01:00:00:00:00:00"},
        {"mac": "x"},
        {"model": "C210"},
        {"model": "P100; reboot"},
        {"step": "reauth_confirm"},
        {"source": "user"},
        {"source": "reconfigure"},
    ],
)
def test_skip(kwargs):
    assert not candidates([discovery(**kwargs)], [])


def test_collisions():
    f = discovery()
    assert not candidates([f, discovery(host=IP, fid="g")], [])
    assert not candidates([f, discovery(mac="02:00:00:00:00:10", fid="g")], [])
    assert not candidates([f], [NS(unique_id=MAC, data={})])
    assert not candidates([f], [NS(unique_id=None, data={"host": HOST})])
    assert candidates([discovery(host=IP)], [])["f"].host == IP


def test_key(tmp_path):
    path = tmp_path / "key"
    token = vault.seal(path, "one", "sample-only")
    assert path.stat().st_mode & 0o777 == 0o600
    assert vault.open_account(path, token)["username"] == "one"
    assert (
        vault.open_account(path, vault.seal(path, "two", "other"))["username"] == "two"
    )
    with pytest.raises(InvalidToken):
        vault.open_account(path, token[3:])
    link = tmp_path / "link"
    link.symlink_to(path)
    with pytest.raises(OSError):
        vault.open_account(link, token)
    path.chmod(0o644)
    with pytest.raises(ValueError):
        vault.open_account(path, token)
    with pytest.raises(FileNotFoundError):
        vault.open_account(tmp_path / "absent", token)


@pytest.mark.parametrize(
    ("mode", "reason"),
    [
        ("missing", "account"),
        ("badkey", "key"),
        ("stale", "stale"),
        ("changed", "stale"),
        ("rejected", "native"),
        ("crash", "native"),
        ("mismatch", "verify"),
        ("busy", "stale"),
        ("none", "none"),
    ],
)
def test_options(tmp_path, mode, reason):
    async def run():
        flow = cf.Enroll()
        flow.handler = "test"
        flow.context = {"source": "init"}
        flow.flow_id = "test"
        fs = [] if mode == "none" else [discovery()]
        native = Mock()
        native.async_progress_by_handler.return_value = fs
        native.async_configure = AsyncMock(
            return_value={"type": "form" if mode == "rejected" else "create_entry"}
        )
        if mode == "crash":
            native.async_configure.side_effect = ValueError("sample-only")
        entry = NS(data={}, options={}, runtime_data=asyncio.Lock())
        if mode != "missing":
            entry.data["sealed"] = (
                "bad"
                if mode == "badkey"
                else vault.seal(tmp_path / cf.KEY, "one", "sample-only")
            )

        async def job(fn, *args):
            if mode == "changed":
                fs[0] = discovery(host=IP)
            return fn(*args)

        flow.hass = NS(
            config=NS(path=lambda name: tmp_path / name),
            async_add_executor_job=job,
            config_entries=NS(
                async_get_known_entry=lambda _: entry,
                flow=native,
                async_entries=lambda _: [],
                async_entry_for_domain_unique_id=lambda *_: NS(data={"host": IP}),
            ),
        )
        result = await flow.async_step_init()
        if mode == "stale":
            fs.clear()
        if mode == "busy":
            await entry.runtime_data.acquire()
        if mode == "none":
            assert result["step_id"] == "settings"
            return
        result = await flow.async_step_init({"device": "f"})
        assert result["reason"] == reason and "sample-only" not in repr(result)
        assert native.async_configure.await_count == int(reason in ("verify", "native"))

    asyncio.run(run())


def test_setup(tmp_path):
    async def run():
        f = cf.Setup()
        f.handler = cf.DOMAIN
        f.hass = Mock()
        f.context = {"source": "user"}
        f.hass.config_entries.async_entries.return_value = [NS()]
        assert (await f.async_step_user())["reason"] == "already_configured"
        f.hass.config_entries.async_entries.return_value = []
        assert (await f.async_step_user({"username": "demo"}))["errors"][
            "base"
        ] == "incomplete"
        assert (await f.async_step_user({}))["data"] == {}
        f.hass.async_add_executor_job = AsyncMock(side_effect=OSError())
        assert (await f.async_step_user({"username": "demo", "password": "x"}))[
            "errors"
        ]["base"] == "key"
        f._get_reconfigure_entry = Mock()
        f.async_update_reload_and_abort = Mock()
        assert (await f.async_step_reconfigure({}))["errors"]["base"] == "choose_action"
        assert (
            await f.async_step_reconfigure(
                {"username": "user", "password": "test", "forget": True}
            )
        )["errors"]["base"] == "choose_action"
        await f.async_step_reconfigure({"forget": True})
        assert f.async_update_reload_and_abort.call_args.kwargs["data"] == {}

    asyncio.run(run())


@pytest.mark.parametrize(
    "ip", ["10.2.3.4", "172.16.1.99", "172.31.255.12", "192.168.43.62"]
)
def test_private_networks(ip):
    assert candidates([discovery(host=ip)], [])
    assert not candidates([discovery(host=ip)], [], "192.168.80.0/24")


def test_network_scope():
    from custom_components.tplink_local.discovery import networks

    assert candidates([discovery()], [], "10.0.0.0/8, 192.168.57.90/32")
    assert not candidates([discovery(host="192.168.57.255")], [], "192.168.57.0/24")
    assert not candidates([discovery(fid="")], [])
    for value in [
        "0.0.0.0/0",
        "192.168.57.5/24",
        "bad",
        "8.8.8.8",
        "::1",
        ",".join(["10.0.0.1"] * 17),
    ]:
        with pytest.raises(ValueError):
            networks(value)


def test_preferences():
    from custom_components.tplink_local.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    async def run():
        f = cf.Enroll()
        f.context = {"source": "init"}
        f.handler = "sample"
        f.flow_id = "options"
        f.hass = Mock()
        entry = NS(data={"sealed": "private-example"}, options={})
        ce = f.hass.config_entries
        ce.async_get_known_entry.return_value = entry
        ce.async_entries.return_value = []
        ce.async_loaded_entries.return_value = []
        ce.flow.async_progress_by_handler.return_value = [discovery()]
        form = await f.async_step_init()
        choice = form["data_schema"]({"device": "settings"})
        prefs = await f.async_step_init(choice)
        assert prefs["step_id"] == "settings"
        assert prefs["description_placeholders"]["account"] == "Saved"
        data = prefs["data_schema"]({"networks": "8.8.8.8/32"})
        assert (await f.async_step_settings(data))["errors"][
            "networks"
        ] == "invalid_network"
        result = await f.async_step_settings(
            {**data, "networks": " 10.0.0.0/8 ", "reuse": False}
        )
        entry.options = result["data"]
        assert entry.options["networks"] == "10.0.0.0/8"
        diag = await async_get_config_entry_diagnostics(f.hass, entry)
        assert diag["pending"] == 0 and not diag["reuse_enabled"]
        assert all(
            x not in repr(diag) for x in ["private-example", MAC, HOST, "10.0.0.0"]
        )

    asyncio.run(run())
