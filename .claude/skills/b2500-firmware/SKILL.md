---
name: b2500-firmware
description: Build and flash ESPHome firmware for a Marstek B2500 BLE bridge running on an ESP32 / ESP32-S3 dev board, fully locally — without sending WiFi credentials to the GitHub cloud build. Covers (1) generating device.yaml from a JSON config via the project's Jinja2 templates, (2) compiling with esphome, (3) flashing over USB (incl. the BOOT+RESET dance for ESP32-S3 clones that don't auto-enter download mode), (4) flashing over OTA, (5) viewing live logs over USB or via the ESPHome API stream, and (6) restarting the device remotely via the web_server REST endpoint or `b2500.reboot` BLE action. Use when the user asks to build, render, flash, reflash, reboot, restart, view logs of, or otherwise manage the B2500 ESPHome image — including phrases like "rebuild the image", "flash the board", "OTA update", "show device logs", "restart the ESP", "regenerate device.yaml", or when iterating on a config change.
---

# B2500 Firmware Build & Flash

Local-only path for generating, compiling, flashing, and operating the
B2500 ESPHome firmware. Avoids the cloud build (which would expose WiFi
credentials in `repository_dispatch` payloads).

## Prerequisites — check once per session

```bash
[ -d node_modules ] || npm install                         # for render-local.js
[ -d .venv ] || python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
[ -f secrets.yaml ] || touch secrets.yaml                  # required even when MQTT off
```

Python **3.12+** is mandatory — older versions can't build `pyobjc-core`
on Apple Silicon.

The generated `device.yaml` and `secrets.yaml` contain WiFi/OTA
credentials and are in `.gitignore` — never commit them.

## End-to-end workflow

The four steps below cover ~95% of what's asked. Pick the one matching
the user's intent.

### 1 — Generate `device.yaml` from a config

```bash
node .claude/skills/b2500-firmware/scripts/render-local.js <config.json> device.yaml
```

`<config.json>` can be either:
- a copy of `examples/basic-v2.json` with the user's WiFi / BLE MAC / OTA fields filled in, or
- the web-app shape `{config: {...}, secrets: [...]}` — the wrapper is unwrapped automatically.

Always confirm the user actually wants WiFi credentials written to disk
before doing this; the file lives in the repo root and is `.gitignore`d
but still visible locally.

When a new config option is added (per `CLAUDE.md`), `examples/*.json`
must include it or rendering may fail with a `nunjucks` undefined error.

### 2 — Compile firmware

```bash
.venv/bin/esphome compile device.yaml
```

First compile downloads the ESP-IDF toolchain (~5–10 min, ~2 GB). Cached
under `~/.platformio/` afterwards.

### 3 — Flash

**USB flash** (first install, full firmware replace):

```bash
PORT=$(.claude/skills/b2500-firmware/scripts/find-port.sh)
.venv/bin/esphome upload device.yaml --device "$PORT"
```

If `esphome upload` fails with "Failed to connect", the board did not
auto-enter download mode — common on ESP32-S3 clones without DTR/RTS
on USB-CDC. Tell the user:

> Hold **BOOT**, tap **RESET**, release **BOOT**. The port will re-enumerate.

Then re-run `find-port.sh` (number may change, e.g. `/dev/cu.usbmodem1401`)
and retry the upload. After flashing, tap **RESET** once to leave
download mode.

**OTA flash** (subsequent updates, board already on WiFi):

```bash
.venv/bin/esphome upload device.yaml --device <esphome-name>.local
# e.g. b2500.local
```

OTA uses the password from the `ota:` block in `device.yaml`. If it
prompts, paste the same value the user originally chose.

### 4 — Logs

**Over USB** (during/after flashing):

```bash
.venv/bin/esphome logs device.yaml --device "$PORT"
```

**Over network** (board already up):

```bash
.venv/bin/esphome logs device.yaml --device <esphome-name>.local
```

Default templates enable `web_server v3` only — the **ESPHome native
API** must be `enabled: true` in the config for network logs to work.
If the logs command fails with `connect: timeout`, the API is off;
fall back to SSE streaming for state, or attach over USB.

Quick state stream (no API needed, works with default config):

```bash
curl -sN http://<host>.local/events | head -100
```

## Restarting the device

| Method | When to use | How |
|---|---|---|
| `Restart Controller` button (REST) | Soft restart of the ESP32 itself (firmware lockup, post-config-change) | `curl -X POST --data "" "http://<host>.local/button/<name>/Restart Controller/press"` (URL-encode spaces / `:`, **keep `/`**) |
| `B2500: Reboot` button (REST) | Restart the B2500 unit itself over BLE | Same shape; entity name `<name> - 1 - <name>: Reboot B2500`. **Do not** confuse with `Reset to Factory Settings` (wipes Marstek profile). |
| Hardware power-cycle | Last resort if WiFi/BLE both unresponsive | unplug & re-plug the ESP USB-C |

Find the correct entity path by reading **one event** from
`http://<host>.local/events` and copying the `name_id` field verbatim
— the path slugging is **not** what's in the `id` field. Full
description of this quirk lives in the project's `CLAUDE.md`.

## More detail when needed

For the deeper "why" — version pinning rationale, ESP-IDF toolchain
quirks, when to clear the build cache, post-flash sanity checks,
`secrets.yaml` schema — load
[references/build-and-flash.md](references/build-and-flash.md).
