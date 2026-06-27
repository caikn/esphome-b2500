# B2500 firmware build & flash — deep reference

Loaded by Claude only when the workflow in `SKILL.md` is not enough.
Covers the "why" behind each step and the failure modes that have
actually been hit.

## Toolchain pins (current as of 2026-06)

| Tool | Version | Notes |
|---|---|---|
| Python | **3.12** (homebrew) | `pyobjc-core` doesn't build on 3.9; 3.10/3.11 may work but only 3.12 is tested. |
| esphome | 2026.3.0 | Pinned in `requirements.txt`. CI also tests against `latest` and `2025.12.4`. |
| Node.js | ≥18 (CRA build also works on 22) | Only used by `render-local.js`. |
| ESP-IDF | v5.5.x | Auto-installed by ESPHome on first compile. Cached at `~/.platformio/packages/framework-espidf`. |

If the user reports a `pyobjc` wheel build failure, the fix is
`python3.12 -m venv .venv` (recreate the venv), not `pip install
--upgrade pyobjc`.

## Configuration shape — what `render-local.js` accepts

The web app emits `{config, secrets}` (the encryption wrapper). The
CLI examples (`examples/*.json`) are the **flat** form — only the
`config` part. `render-local.js` handles both; it does
`raw.config || raw`. When in doubt, point the user at
`examples/basic-v2.json` as the canonical starting point — it covers:

| Key | Notes |
|---|---|
| `template_version` | `v1`, `v2`, `v2-minimal`. v2 = ESPHome external component. v1 = pure-YAML legacy. v2-minimal = stripped for ESP32-C3. |
| `board` | Must match a PlatformIO board id (`esp32-s3-devkitc-1`, `esp32dev`, `esp32-c3-devkitm-1`, …). |
| `variant` | `auto` works for most. For ESP32-S3 → set `esp32s3` explicitly. |
| `flash_size` | `4MB` for cheap boards, `16MB` for S3-N16R8. Wrong value → boot loop on flash detection. |
| `wifi.ssid` / `wifi.password` | Plain text — only ever rendered locally. |
| `mqtt.enable` | `false` for ESPHome-only use. Most fields in the block can stay defaults. |
| `native_api.enabled` | Set `true` to enable `esphome logs <host>.local`. Default templates ship with API **off**. |
| `bluetooth.b2500_macs` | List of B2500 BLE MACs. Find via the Marstek app → Settings → Device. |
| `enable_cellquery` | Set `true` to publish per-cell voltage via the `Cell Voltage` text_sensor (required by the `b2500-cell-health` skill). |
| `ota.password` | Used by both initial flash and subsequent OTA updates. Never commit. |

## Compile cache management

- **Keep the cache** across normal config edits. ESPHome incremental
  builds finish in <30 s once warm.
- **Wipe the cache** if PlatformIO complains about a stale lockfile
  or after changing `framework.type` / `esp32.variant`:
  ```bash
  .venv/bin/esphome clean device.yaml
  ```
  This nukes `.esphome/build/<name>/` only, not the IDF toolchain.
- **Full reset** (rare; only if `.platformio` itself is corrupted):
  ```bash
  rm -rf ~/.platformio
  .venv/bin/esphome compile device.yaml  # re-downloads everything
  ```

## USB flash quirks

| Symptom | Cause | Fix |
|---|---|---|
| `Failed to connect to ESP32: No serial data received` | Board didn't enter download mode (most ESP32-S3 clones lack auto-DTR/RTS on USB-CDC) | Hold **BOOT**, tap **RESET**, release **BOOT**, retry upload immediately. |
| Two USB-C ports, only one works | One port is power-only; the other is USB-CDC | Try the other one. |
| Port disappears after `esptool reset` | Some boards drop USB-CDC briefly when the new firmware boots | Re-run `find-port.sh` after 2–3 s. The new port number may differ. |
| `Permission denied: '/dev/cu.usbmodem...'` | Stale process holding the port (often `esphome logs` from a previous session) | `lsof | grep usbmodem` then kill the holder. |
| Flash succeeds but board stuck blinking | Wrong `flash_size` in config | Re-render with correct size, recompile, reflash. |

The first successful USB flash also wipes the bootloader, so subsequent
USB flashes don't need the BOOT+RESET dance — only the first time on a
fresh / previously Arduino-loaded board.

## OTA flash quirks

- OTA only works while the board is on WiFi and reachable on
  `<esphome-name>.local`. Verify with `ping <name>.local` first.
- OTA password lives in `device.yaml` under `ota:` — the `password:`
  string is matched against what `esphome upload` prompts for (or
  `OTA_PASSWORD` env var).
- If OTA repeatedly fails with "Authentication invalid", the board
  has a *different* password than `device.yaml` claims — usually
  because the user changed the password in the config but forgot to
  reflash via USB first.
- OTA does **not** restart automatically on framework downgrade
  (e.g. `arduino` → `esp-idf`). When changing framework, USB flash.

## Post-flash sanity checks

After every flash, confirm these in order:

1. **mDNS resolves**: `ping -c 1 <esphome-name>.local`
2. **Web server is up**: `curl -s http://<name>.local/ | head -20` returns HTML.
3. **BLE handshake**: `curl -sN http://<name>.local/events | grep -m1 ble_ok`
   should eventually show `"state":"ON"`. May take 30–60 s after boot.
4. **B2500 fresh data**: `curl -sN http://<name>.local/events | grep -m1 Battery\\ Level` returns a numeric value.

If step 3 never goes ON: BLE MAC is wrong, the B2500 is out of range,
or the Marstek app is currently connected (the B2500 only allows one
BLE master). Disconnect the app and wait ~30 s.

## `secrets.yaml` schema

Templates reference these keys (only when MQTT is enabled):

```yaml
hame_certificate_authority: |
  -----BEGIN CERTIFICATE-----
  ...
  -----END CERTIFICATE-----
hame_client_certificate: |
  -----BEGIN CERTIFICATE-----
  ...
hame_client_certificate_key: |
  -----BEGIN RSA PRIVATE KEY-----
  ...
hame_broker: "ssl://mqtt-eu-1.hamedata.com:8883"
```

When MQTT is off (`mqtt.enable: false`), an **empty** `secrets.yaml`
is enough — ESPHome only fails if a referenced key is missing **and**
actually used by the rendered YAML.

## Where the templates and component live

- Templates: `src/template.jinja2`, `src/template_v2.jinja2`,
  `src/template_v2_minimal.jinja2`. The external_components ref in
  `v2*` templates points at `github.com/tomquist/esphome-b2500@main`
  — local changes to `components/b2500/` will **not** be picked up
  unless the template is patched to use `source: ../components` or
  a local path. For active development on the C++ side, edit
  `device.yaml` after rendering to swap the `external_components`
  block.
- Component: `components/b2500/*.{h,cpp,py}`. Modifying any of these
  requires a full `esphome compile` (no incremental).
- Component tests: `pytest tests/component_tests/b2500/` — must pass
  before sending a PR. Tests run against both pinned and latest
  ESPHome.
