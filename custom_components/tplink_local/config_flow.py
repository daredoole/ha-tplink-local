"""Admin-only enrollment through Home Assistant's existing device flows."""

import probatio as vol
from cryptography.fernet import InvalidToken
from homeassistant import config_entries
from homeassistant.components import persistent_notification
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResultType

from . import DOMAIN, KEY, pending
from .discovery import networks
from .vault import open_account, seal

ACCOUNT = vol.Schema(
    {vol.Optional("username"): str, vol.Optional(vol.Secret("password")): str}
)


REPLACE = vol.Schema({**ACCOUNT.schema, vol.Optional("forget", default=False): bool})


class Setup(config_entries.ConfigFlow, domain=DOMAIN):
    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return Enroll()

    async def account(self, user_input, step):
        error = {}
        if user_input is not None:
            username = user_input.get("username", "").strip()
            password = user_input.get("password", "")
            forget = user_input.get("forget", False)
            if step == "reconfigure" and (forget == bool(username or password)):
                error["base"] = "choose_action"
            elif bool(username) != bool(password):
                error["base"] = "incomplete"
            else:
                try:
                    data = (
                        {
                            "sealed": await self.hass.async_add_executor_job(
                                seal, self.hass.config.path(KEY), username, password
                            )
                        }
                        if username
                        else {}
                    )
                except (OSError, ValueError):
                    error["base"] = "key"
                else:
                    if step == "reconfigure":
                        return self.async_update_reload_and_abort(
                            self._get_reconfigure_entry(), data=data
                        )
                    return self.async_create_entry(
                        title="TP-Link Local Assistant", data=data
                    )
        return self.async_show_form(
            step_id=step,
            data_schema=REPLACE if step == "reconfigure" else ACCOUNT,
            errors=error,
        )

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="already_configured")
        return await self.account(user_input, "user")

    async def async_step_reconfigure(self, user_input=None):
        return await self.account(user_input, "reconfigure")


class Enroll(config_entries.OptionsFlowWithReload):
    displayed = None

    async def async_step_init(self, user_input=None):
        entry = self.config_entry
        if user_input is None:
            self.displayed = pending(self.hass, entry)
            if not self.displayed:
                return await self.async_step_settings()
            choices = {k: d.label for k, d in self.displayed.items()}
            choices["settings"] = "Settings…"
            return self.async_show_form(
                step_id="init",
                data_schema=vol.Schema(
                    {
                        vol.Required(
                            "device",
                            default=next(iter(choices))
                            if len(self.displayed) == 1
                            else vol.UNDEFINED,
                        ): vol.In(choices)
                    }
                ),
            )
        if user_input.get("device") == "settings":
            return await self.async_step_settings()
        selected = (self.displayed or {}).get(user_input.get("device"))
        if not selected or entry.runtime_data.locked():
            return self.async_abort(reason="stale")
        async with entry.runtime_data:
            if pending(self.hass, entry).get(selected.flow) != selected:
                return self.async_abort(reason="stale")
            answer = {}
            if selected.auth:
                if not entry.options.get("reuse", True) or not entry.data.get("sealed"):
                    return self.async_abort(reason="account")
                try:
                    answer = await self.hass.async_add_executor_job(
                        open_account, self.hass.config.path(KEY), entry.data["sealed"]
                    )
                except (ValueError, OSError, InvalidToken, TypeError):
                    return self.async_abort(reason="key")
            if pending(self.hass, entry).get(selected.flow) != selected:
                return self.async_abort(reason="stale")
            try:
                result = await self.hass.config_entries.flow.async_configure(
                    selected.flow, answer
                )
            except Exception:  # noqa: BLE001
                # Never propagate third-party errors or form payloads into logs.
                return self.async_abort(reason="native")
            if result.get("type") != FlowResultType.CREATE_ENTRY:
                return self.async_abort(reason="native")
            created = self.hass.config_entries.async_entry_for_domain_unique_id(
                "tplink", selected.mac
            )
            if (
                not created
                or created.data.get("host") != selected.host
                or created.data.get("model") != selected.model
                or created.state is not config_entries.ConfigEntryState.LOADED
            ):
                return self.async_abort(reason="verify")
            if not pending(self.hass, entry):
                persistent_notification.async_dismiss(self.hass, DOMAIN)
            if entry.options.get("publish_event", False):
                self.hass.bus.async_fire(
                    "tplink_local_device_added",
                    {
                        "model": selected.model,
                        "ip": selected.host,
                        "mac": selected.mac,
                        "entry_id": created.entry_id,
                    },
                )
            return self.async_create_entry(title="", data=dict(entry.options))

    async def async_step_settings(self, user_input=None):
        """The same screen is accessible even when the discovery queue is empty."""
        entry = self.config_entry
        errors = {}
        if user_input is not None:
            data = dict(user_input)
            data["networks"] = data.get("networks", "").strip()
            try:
                networks(data["networks"])
            except ValueError:
                errors["networks"] = "invalid_network"
            else:
                return self.async_create_entry(title="", data=data)
        current = user_input if user_input is not None else entry.options
        return self.async_show_form(
            step_id="settings",
            data_schema=vol.Schema(
                {
                    vol.Required("notify", default=current.get("notify", True)): bool,
                    vol.Required("reuse", default=current.get("reuse", True)): bool,
                    vol.Required(
                        "publish_event", default=current.get("publish_event", False)
                    ): bool,
                    vol.Optional("networks", default=current.get("networks", "")): str,
                }
            ),
            errors=errors,
            description_placeholders={
                "count": str(len(pending(self.hass, entry))),
                "account": "Saved" if entry.data.get("sealed") else "Not saved",
            },
        )
