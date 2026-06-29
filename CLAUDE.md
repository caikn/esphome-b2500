# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

Two things live side-by-side in one repo:

1. **A React web app** (`src/`) hosted on GitHub Pages at `tomquist.github.io/esphome-b2500/`. It is a config generator: the user fills out a form, the app renders a Jinja2 template into an ESPHome `device.yaml`, encrypts that config, and triggers a GitHub `repository_dispatch` to build firmware in the cloud.
2. **An ESPHome external component** (`components/b2500/`) — C++ code plus Python `__init__.py` files that ESPHome loads as a custom component. This is what the generated YAML targets when `template_version == "v2"` or `v2-minimal`. The legacy `v1` template (`src/template.jinja2`) is a pure-YAML ESPHome config that does not use the C++ component.

The two halves are connected by **three Jinja2 templates** (`src/template.jinja2`, `src/template_v2.jinja2`, `src/template_v2_minimal.jinja2`). The React app and the GitHub Actions build pipeline (`scripts/render.js`) both consume these — the web build inlines them via a custom `raw-loader` webpack rule (`config-overrides.js`). When changing a template, remember it must work in **both** rendering paths.

## Commands

### Web app (React, CRA + `react-app-rewired`)
- `npm start` — dev server
- `npm run build` — production build to `build/`
- `npm test` — Jest via `react-app-rewired test`
- `npm run lint` / `npm run lint:fix` — ESLint with Prettier

### ESPHome component (Python + C++)
- `pip install esphome pytest` — install once
- `pytest -q` — runs `tests/component_tests/b2500/test_b2500.py`, which feeds the YAML fixtures (`test_b2500.yaml`, `test_b2500_v2.yaml`, `test_b2500_v2_actions.yaml`) through `esphome.__main__.generate_cpp_contents` and asserts the right C++ class is instantiated. CI runs this against both `esphome==latest` and a pinned version (currently `2025.12.4`).
- Single test: `pytest tests/component_tests/b2500/test_b2500.py::test_b2500_component_generation -k v2`

### End-to-end firmware build (what CI does in `.github/workflows/pr.yml`)
```bash
cat examples/basic-v2.json | jq '.template_version = "v2" | .mqtt.enabled = true' > config.json
ENCRYPTED_CONFIG=$(npx ts-node ./scripts/encrypt-config.ts config.json "<password>")
PASSWORD=<password> ENCRYPTED_CONFIG=$ENCRYPTED_CONFIG node scripts/render.js  # → device.yaml
esphome compile device.yaml
```
`secrets.yaml` is expected next to `device.yaml` with `hame_certificate_authority`, `hame_client_certificate`, `hame_client_certificate_key`, `hame_broker` (CI populates from repo secrets).

For the **local** path that bypasses encryption (and avoids sending WiFi credentials to the cloud build), use the `b2500-firmware` project skill — it wraps render / compile / flash / OTA / logs / restart end-to-end.

## Project skills

Two project-scoped skills live under `.claude/skills/` and are loaded automatically by Claude Code when working in this repo:

- **`b2500-firmware`** — render `device.yaml` from a JSON config, compile, USB/OTA flash (incl. the ESP32-S3 BOOT+RESET dance), tail logs, restart the ESP or the B2500. Use whenever you need to rebuild or operate the image locally.
- **`b2500-cell-health`** — query the live `/events` stream, report per-cell mV / SOC / temps / pack delta, classify peaks vs stragglers, and surface remediation suggestions. Use for any "is the pack balanced?" / "should I rebalance?" question.

## ESPHome component architecture

The `b2500` component is a **hub + platforms** design. One central hub (`B2500ComponentBase` in `b2500_base.{h,cpp}`, subclassed into `B2500ComponentV1` and `B2500ComponentV2`) owns the BLE client, polling, and state. Platform sub-components (`sensor/`, `switch/`, `binary_sensor/`, `select/`, `number/`, `button/`, `text_sensor/`, `datetime/`) each declare `b2500_id:` to attach to the hub and surface entities to Home Assistant.

- `b2500_codec.{h,cpp}` — encode/decode of the proprietary BLE protocol (this is what `@noone2k` reverse-engineered).
- `b2500_state.{h,cpp}` — parsed device state shared with platform components.
- `b2500_const.h` — packet IDs and protocol constants.
- `automation.h` — action classes for `b2500.set_wifi`, `set_mqtt`, `set_timer`, etc.
- `__init__.py` — ESPHome config schema, codegen, action registration. Branches V1 vs V2 by the **required** `generation:` key (every platform repeats it; the hub validates consistency).

**Generation gating.** V1 and V2 devices speak different dialects. Every platform's schema is two schemas keyed on `generation` — adding a new entity means adding it to the right generation only, in both `__init__.py` schema and the `*_v1.cpp`/`*_v2.cpp` implementation.

**ESPHome version compatibility** is a recurring concern — see `register_action_compat` and `_get_max_connections` in `__init__.py`, plus the regex in `test_b2500.py` accepting both `new b2500::X()` (2025.x) and placement-new `new(<id>) b2500::X()` (2026.4+). When touching codegen or actions, check both ESPHome versions still pass `pytest`.

## Template architecture

Three templates, three capability sets (`src/templates.ts` declares which UI fields each enables):
- **`template.jinja2` (v1, "Legacy")** — pure YAML using `lambda` and `mqtt.publish`. No C++ component. Predates `components/b2500/`.
- **`template_v2.jinja2` (v2, "Native ESPHome component")** — uses `external_components: source: ...` to load `components/b2500/` and exposes the full set of sensors/switches/etc.
- **`template_v2_minimal.jinja2` (v2-minimal)** — same component, leaner entity set, designed for the `ESP32-C3` and similar memory-constrained boards.

The form-to-template binding lives in `src/components/ConfigForm.tsx` and `src/types.ts`. When adding a new config option:
1. Add it to `types.ts` (`Config` type) and the relevant section component in `src/components/`.
2. Add the field to one or more `*.jinja2` templates.
3. Add the capability flag to `src/templates.ts` so the form hides it for templates that don't support it.
4. Update `examples/*.json` if the new field belongs in the test matrix.

## Build & deploy pipelines

- **`.github/workflows/deploy.yml`** — on push to `main`: `npm run build` → GitHub Pages.
- **`.github/workflows/pr.yml`** — matrix-builds firmware for every (example × template × mqtt × esphome_version) combo on PRs that touch `examples/`, `src/**/*.jinja2`, or `components/**`. Also runs `pytest` for the component.
- **`.github/workflows/build-esphome.yml`** — `repository_dispatch` trigger fired by the deployed web app. Decrypts the user's config with `PRIVATE_KEY`, renders, builds, uploads to S3 (`esphome-b2500-images` bucket). The web app's "Build Image" button is what calls this.

The encryption flow: web app generates a random password, AES-256-GCM-encrypts the JSON config with it (`src/crypto.ts` / `scripts/encrypt-config.ts`), then RSA-encrypts the password with the public key bundled in the app. The Action decrypts with `PRIVATE_KEY`. Don't break this without updating both sides.

## Talking to a running device — web_server v3 REST quirks

The templates pin `web_server: version: 3`. The v3 server is **not** a drop-in for the v2 REST API the [ESPHome docs](https://esphome.io/web-api/) describe; the routing rules differ enough to be a footgun:

- **The URL path is `{domain}/{device-name}/{full-entity-name}/{action}`.** It is *not* the slug you see in the SSE `id:` field. The right path is in the SSE `name_id:` field — copy it verbatim. Example for a switch named `B2500 - 1 - B2500: Surplus Feed-in Enabled` under device `B2500`:

  ```
  POST /switch/B2500/B2500 - 1 - B2500: Surplus Feed-in Enabled/turn_off
  ```
  URL-encode the spaces and `:` but **keep the `/` separators raw**.

- **Empty POSTs must set `Content-Length: 0` explicitly.** `curl -X POST <url>` returns `HTTP 411`. Use `curl -X POST --data "" <url>` (curl then sets length and `application/x-www-form-urlencoded` for you).

- **Discovery is via the SSE stream**, not a REST index. There is no `/switch` listing endpoint. Pull `/events` for a few seconds and parse `data:` lines — each entity announces itself with `name_id`, `id`, `domain`, `name`, `value`, `state`. Use that to drive any automation. mDNS resolves the device as `{esphome.name}.local` (here `b2500.local`).

- **Action endpoints use different query-parameter names per domain.** The CLI-level discovery is the v3 web_server source (`web_server.cpp::handle_*_request`):
  - `switch`: `POST /switch/<...>/turn_on|turn_off|toggle` — no query args.
  - `number`: `POST /number/<...>/set?value=<n>`.
  - `time`: `POST /time/<...>/set?value=HH:MM:SS` (note: `value`, not `time`; empty arg returns `HTTP 409`).
  - `select`: `POST /select/<...>/set?option=<label>`.
  - `button`: `POST /button/<...>/press`.

- **HTTP 200 doesn't mean "the device accepted it".** It means the BLE write was queued. The B2500 always restores its remembered config from the Marstek cloud via the FC41D WiFi-MQTT submodule. Any write to a setting the cloud "owns" (timer enabled/start/end/power, DoD beyond what was app-set, etc.) will be silently reverted within ~10–20 s. The only reliable way to clear timer/discharge schedules is to **edit them in the Marstek app** — the cloud's saved profile is the source of truth, and BLE writes only stick when they don't conflict with it. The exception: writes the cloud doesn't push back (e.g. `surplus_feed_in_enabled`, the `b2500.reboot` button) do stick.

End-to-end working example (used to confirm BMS balancing setup):

```bash
# 1. Find the entity (any single field from /events is enough)
curl -s --max-time 5 http://b2500.local/events | head -50 | grep "Surplus"
# → "name_id":"switch/B2500/B2500 - 1 - B2500: Surplus Feed-in Enabled" ...

# 2. URL-encode the name_id parts (keep `/`) and call the action
ENC="B2500/B2500%20-%201%20-%20B2500%3A%20Surplus%20Feed-in%20Enabled"
curl -X POST --data "" "http://b2500.local/switch/${ENC}/turn_off"   # → HTTP 200
```

The B2500 protocol exposes **no rebalance/equalize command** (see `b2500_const.h` for the full command set, all reverse-engineered by `@noone2k`). Balancing is BMS-internal and only runs at top-of-charge — the workaround is to keep the pack sitting at 100% with no discharge and let the bleeders run. The `b2500-cell-health` skill automates the live measurement + verdict + remediation playbook; load it instead of hand-rolling the analysis.

