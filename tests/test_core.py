"""Run native TP-Link discovery against an isolated Home Assistant Core instance."""

import asyncio
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant import config_entries as ce
from homeassistant import loader
from homeassistant.components.persistent_notification.helpers import (
    _async_get_or_create_notifications,
)
from homeassistant.components.tplink.config_flow import TPLinkConfigFlow
from homeassistant.core import HomeAssistant
from kasa import AuthenticationError

from custom_components.tplink_local import (
    DOMAIN,
    async_setup_entry,
    async_unload_entry,
    pending,
)
from custom_components.tplink_local.config_flow import Setup

MAC = "02:12:34:56:78:90"
HOST = "192.168.57.111"


@pytest.mark.parametrize(
    ("auth", "second"), [(True, False), (False, False), (False, True)]
)
def test_native(tmp_path, auth, second):
    host = "172.20.19.111" if second else HOST

    async def run():
        hass = HomeAssistant(str(tmp_path))
        loader.async_setup(hass)
        entries = hass.config_entries = ce.ConfigEntries(hass, {})
        await entries.async_initialize()

        # Keep integration loading, hardware, and network traffic outside the test.
        async def create(manager, key, *, context, data):
            f = {"tplink": TPLinkConfigFlow, DOMAIN: Setup}[key]()
            f.hass = hass
            f.handler = key
            f.context = context
            f.init_step = context["source"]
            return f

        helper = Setup()
        helper.hass = hass
        helper.context = {"source": "user"}
        helper.handler = DOMAIN
        helper.flow_id = "local"
        form = await helper.async_step_user()
        answers = form["data_schema"](
            {"username": "lab@example.invalid", "password": "sample-pass"}
        )
        result = await helper.async_step_user(answers)
        assert "sample-pass" not in repr(result)
        events = []
        hass.bus.async_listen(
            "tplink_local_device_added", lambda event: events.append(event.data)
        )
        entry = NS(
            data=result["data"],
            options={"publish_event": auth},
            async_on_unload=lambda cb: None,
        )
        await async_setup_entry(hass, entry)
        device = NS(
            mac=MAC,
            host=host,
            alias="Test light",
            model="S500D",
            modules={},
            credentials_hash=None,
            config=NS(
                credentials=None,
                connection_type=NS(to_dict=dict),
                uses_http=True,
                aes_keys=None,
                port_override=None,
            ),
        )

        async def connect(dev, creds):
            if auth and not creds:
                raise AuthenticationError("test")
            if auth:
                assert creds.password == "sample-pass"
            return dev

        async def setup(entry_id):
            entries.async_get_entry(entry_id)._async_set_state(
                hass, ce.ConfigEntryState.LOADED, None
            )
            return True

        with (
            patch.object(ce.ConfigEntriesFlowManager, "async_create_flow", create),
            patch.object(TPLinkConfigFlow, "_async_try_connect", side_effect=connect),
            patch.object(
                ce.ConfigEntries,
                "async_setup",
                new_callable=AsyncMock,
                side_effect=setup,
            ),
            patch.object(ce.ConfigEntries, "async_get_known_entry", return_value=entry),
        ):
            native = await entries.flow.async_init(
                "tplink",
                context={"source": "integration_discovery"},
                data={"host": host, "mac": MAC, "device": device},
            )
            assert pending(hass, entry)[native["flow_id"]].auth == auth
            if second:
                other = NS(**vars(device))
                other.mac = "02:12:34:56:78:92"
                other.host = "192.168.57.112"
                await entries.flow.async_init(
                    "tplink",
                    context={"source": "integration_discovery"},
                    data={"host": other.host, "mac": other.mac, "device": other},
                )
            hass.bus.async_fire(ce.EVENT_FLOW_DISCOVERED)
            await hass.async_block_till_done()
            assert DOMAIN in _async_get_or_create_notifications(hass)
            options = Setup.async_get_options_flow(entry)
            options.handler = "id"
            options.hass = hass
            options.context = {"source": "init"}
            options.flow_id = "enroll"
            form = await options.async_step_init()
            submitted = form["data_schema"](
                {"device": native["flow_id"]} if second else {}
            )
            result = await options.async_step_init(submitted)
            assert result["type"] == "create_entry", result
            assert (
                entries.async_entry_for_domain_unique_id("tplink", MAC).data["host"]
                == host
            )
            assert len(pending(hass, entry)) == int(second)
            notes = _async_get_or_create_notifications(hass)
            assert (DOMAIN in notes) == second
            assert "sample-pass" not in repr(notes)
            await hass.async_block_till_done()
            assert len(events) == int(auth)
            assert "sample-pass" not in repr(events)
            assert result["data"] == entry.options
        await async_unload_entry(hass, entry)
        await hass.async_block_till_done()

    asyncio.run(run())
