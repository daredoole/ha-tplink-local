"""Return only allowlisted counts and settings. No device or account identifiers."""

from . import pending


async def async_get_config_entry_diagnostics(hass, entry):
    return {
        "native_loaded": len(hass.config_entries.async_loaded_entries("tplink")),
        "pending": len(pending(hass, entry)),
        "custom_network_filter": bool(entry.options.get("networks")),
        "notifications": entry.options.get("notify", True),
        "account_configured": bool(entry.data.get("sealed")),
        "reuse_enabled": entry.options.get("reuse", True),
        "event_enabled": entry.options.get("publish_event", False),
    }
