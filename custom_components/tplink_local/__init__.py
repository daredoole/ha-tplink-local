"""Extend the native integration without replacing its entities or polling loop."""

import asyncio

from homeassistant.components import persistent_notification
from homeassistant.config_entries import EVENT_FLOW_DISCOVERED
from homeassistant.core import callback

from .discovery import candidates

DOMAIN = "tplink_local"
KEY = ".tplink_local.key"


def pending(hass, entry):
    return candidates(
        hass.config_entries.flow.async_progress_by_handler("tplink"),
        hass.config_entries.async_entries("tplink"),
        entry.options.get("networks", ""),
    )


async def async_setup_entry(hass, entry):
    entry.runtime_data = asyncio.Lock()

    @callback
    def notify(event=None):
        devices = pending(hass, entry)
        if devices and entry.options.get("notify", True):
            persistent_notification.async_create(
                hass,
                "Review model, IP and MAC in [TP-Link Local Assistant](/config/integrations/integration/tplink_local) → Configure. Only approve devices you recognize.",
                title="New TP-Link device detected",
                notification_id=DOMAIN,
            )
        else:
            persistent_notification.async_dismiss(hass, DOMAIN)

    entry.async_on_unload(hass.bus.async_listen(EVENT_FLOW_DISCOVERED, notify))
    notify()
    return True


async def async_unload_entry(hass, entry):
    persistent_notification.async_dismiss(hass, DOMAIN)
    return True
