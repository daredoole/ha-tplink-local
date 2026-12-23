# TP-Link Local Assistant

Save your TP-Link login once in Home Assistant. When Home Assistant discovers a new Tapo or Kasa light, switch or plug, check the device details and approve it.

The built-in [TP-Link Smart Home integration](https://www.home-assistant.io/integrations/tplink/) handles authentication, local control and device updates. Your existing entities and automations keep working if you remove the assistant.

## Before you start

- Tested with Home Assistant Core 2026.12.3. The assistant relies on the setup screens in the built-in integration, which can change between releases.
- Connect the device to Wi-Fi first. Home Assistant must be able to discover and reach it. The assistant cannot provision Wi-Fi, change router settings or discover devices across isolated networks.
- Some models require a TP-Link account even for local control. Saving a login is optional. You can always finish setup in TP-Link Smart Home.

## Install

Back up Home Assistant and choose one installation method.

**HACS**

1. Open HACS and select Custom repositories from the menu.
2. Add `https://github.com/daredoole/ha-tplink-local` as an Integration.
3. Find TP-Link Local Assistant in HACS and select Download.

**Manual**

Download `tplink-local-0.2.0.zip` from [Releases](https://github.com/daredoole/ha-tplink-local/releases/tag/v0.2.0). Extract it into your Home Assistant configuration directory. You should see `custom_components/tplink_local/manifest.json` next to your other custom integrations.

**Finish setup**

Restart Home Assistant. Go to Settings > Devices & services > Add integration and search for TP-Link Local Assistant. Enter one TP-Link email and password to reuse them, or leave both fields blank. Saving the account does not check the password.

## Add a device

1. Wait for Home Assistant to discover the device.
2. Open Settings > Devices & services > TP-Link Local Assistant > Configure.
3. Compare the model, IP address and MAC address with your router and device label. Discovery details can be spoofed. Only approve a device you recognize.
4. Select the device and submit. Check that it appears in TP-Link Smart Home.

If your dashboard or HomeKit bridge uses an allowlist, add the new entity there too.

## Settings

Open Configure. If you see a list of devices, choose Settings. Otherwise the settings appear immediately.

| Setting | Default | What it does |
| --- | --- | --- |
| Notifications | On | Shows one reminder when devices are ready for review. |
| Saved account | On | Uses your saved login if an approved device requests it. |
| Trusted networks | Blank | Accepts private IPv4 addresses. Enter up to 16 comma-separated networks such as `10.42.0.0/24` to narrow the list. |
| Enrollment event | Off | Sends `tplink_local_device_added` after setup succeeds. |

The optional event includes `model`, `mac`, `ip` and `entry_id`. Other event listeners and automations can read those values. Verify the device independently before changing network access.

## Account privacy

The assistant encrypts the saved login with a key stored in `.tplink_local.key` in the Home Assistant configuration directory. Anyone who can read both the saved entry and the key can recover the login. Protect your configuration and backups.

To replace a login, open Reconfigure. To remove it, leave both fields blank and select Forget saved account. Turning off reuse keeps the login saved. TP-Link Smart Home retains its own device credentials and may cache a login until Home Assistant restarts.

## Troubleshooting

- **No devices listed.** Check for a pending discovery in TP-Link Smart Home and review Trusted networks. The assistant skips existing devices, ambiguous matches and unsupported models. For cameras or manual IP setup, use TP-Link Smart Home directly.
- **Login failed.** Check the account in Reconfigure. Use TP-Link Smart Home for reauthentication. Keep existing device entries in place.
- **Something else went wrong.** [Open an issue](https://github.com/daredoole/ha-tplink-local/issues) with the model, software versions and steps to reproduce. Omit credentials, addresses, device identifiers and raw logs.

## Development

Use Python 3.14 in a virtual environment.

```sh
python -m pip install -r requirements-test.txt
ruff check .
ruff format --check .
python -m pytest -q --cov=custom_components.tplink_local --cov-branch --cov-fail-under=100
python build.py
python -I tests/package_smoke.py
```

The smoke test loads the packaged integration in two isolated Home Assistant processes. It checks that a synthetic account survives a restart without contacting hardware.

## Support

If the assistant saves you time, you can support development through [GitHub Sponsors](https://github.com/sponsors/daredoole) or [Buy Me a Coffee](https://buymeacoffee.com/daredoole).

Independent community project. No affiliation with TP-Link or Home Assistant. Released under the [MIT license](LICENSE).
