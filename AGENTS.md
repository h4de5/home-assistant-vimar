# GitHub-Vimar-Platform

Home Assistant custom integration for VIMAR By-Me / By-Web. It controls lights,
climates, covers, switches, sensors, media players, scenes, and related entities
on VIMAR 01945/01946 web servers.

## Workspace rules

Apply all workspace-wide rules in `/workspace/development/AGENTS.md`, including
task scope, documentation, Git, subagent, testing, and file-permission rules.
Project-specific rules here do not weaken them.

- Do not act without a clear order; keep changes scoped; preserve unrelated work.
- Read `docs/` before changing code. Known issues, workarounds, protocol details,
  and prior decisions are not rediscovered from scratch.
- Documentation and code comments are written in English. User responses follow
  the user's language.
- **Git and GitHub:** only `git-proxy` for Git operations including commits;
  `github-mcp` for remote pushes/pulls. No bash `git`, `gh`, SSH, clone, or
  fallback. Without `git-proxy`, no Git access; without `github-mcp`, no remote
  push/pull. See workspace section "Git via MCP".
- Run relevant tests and report exactly what ran and what failed. Do not call
  work complete when checks failed or were not run.
- Apply `99:100`, group-writable permissions only to files created for the
  current task; never recursively change an existing project.

## Canonical files

- `AGENTS.md` - canonical project agent/developer instructions.
- `CLAUDE.md` - short pointer to `AGENTS.md`; do not maintain a second copy.
- `README.md` - user installation, configuration, limitations, troubleshooting.
- `CONTRIBUTING.md` - new VIMAR devices, HA log inspection, webserver request
  capture, contribution pointers.
- `docs-internal/` - private local investigation; never publishable.
- `secrets.env`, `.env`, `opencode.json`, `.vscode`, caches, `.venv`, `venv` -
  local artifacts; not repository documentation or commits.
- `pyproject.toml`, `pyrightconfig.json`, `requirements_dev.txt`,
  `requirements.txt`, `hacs.json`, `custom_components/vimar/manifest.json` -
  packaging, testing, and dependency configuration.

### Main integration

- `custom_components/vimar/` - integration package, domain `vimar`.
- `custom_components/vimar/climate.py` - `VimarClimate`; wires HA climate to
  `_variant`.
- `custom_components/vimar/climate_variants/` - one module per climate family:
  - `base.py` - `ClimateVariant`, `StateWrite`, modes, reads, `save_plan()`,
    `mode_value()`, `season_value()`, ordered output.
  - `thermostat.py` - `ThermostatClimate`, old-generation VIMAR thermostat;
    `funzionamento`, `stagione`, `setpoint`, `temporizzazione`, `unita`;
    optional `centralizzato`, `on/off`, `umidita`, measured temperature;
    heat/cool `stagione` or heat-only operation.
  - `fancoil.py` - `FancoilClimate`, regulation-zone / fancoil;
    `regolazione`, optional `modalita_fancoil`, `velocita_fancoil`, fan output;
    no `stagione`.
  - `__init__.py` - `VARIANTS`, `detect_variant()`.
- `custom_components/vimar/vimar_entity.py` - `VimarEntity`, local state,
  `change_state()`, `async_change_state_sequence()`, `SETVALUE`, `SYNCDB`,
  `NO-OPTIONALS`, HA update scheduling; `vimar_setup_entry()`.
- `custom_components/vimar/vimar_coordinator.py` - `VimarDataUpdateCoordinator`,
  connection, polling, discovery, registration, re-login, reload/unload support.
- `custom_components/vimar/vimarlink/vimarlink.py` - `VimarLink`, `VimarProject`,
  HTTP(S), XML, SOAP, SQL, device mapping, TLS, session; actual protocol details
  are in `docs/bus-protocol.md`. `VimarProject`, not `VimarEntity`, maps VIMAR
  objects to HA platforms.
- `custom_components/vimar/vimarlink/` - protocol and authentication helpers.
- `custom_components/vimar/const.py` - domain, configuration keys, platform
  mappings, VIMAR mode constants.
- `custom_components/vimar/config_flow.py` - GUI setup/options, import,
  multi-step flows.
- `custom_components/vimar/__init__.py` - setup/unload, YAML import, reload,
  services `vimar.update_entities`, `vimar.exec_vimar_sql`, `vimar.reload`.
- `custom_components/vimar/vimar_device_customizer.py` - regex device-type
  overrides.
- `custom_components/vimar/reproduce_state.py` - HA reproduce-state support.
- `custom_components/vimar/sensor.py`, `binary_sensor.py`, `light.py`,
  `cover.py`, `switch.py`, `climate.py`, `media_player.py`, `scene.py` -
  platforms.
- `custom_components/vimar/light.py` - lights and RGB dimmers.
- `custom_components/vimar/cover.py` - covers/shutters/blinds.
- `custom_components/vimar/switch.py` - switches/outlets.
- `custom_components/vimar/media_player.py` - audio players.
- `custom_components/vimar/scene.py` - scenes.
- `examples/` - standalone VIMAR debug tools; require only basic runtime
  dependencies where marked; never commit `examples/credentials.cfg`.
- `tests/` - unit/regression tests; climate variants in
  `tests/unit/test_climate_variants.py`.

## Architecture

1. `async_setup_entry()` builds `VimarDataUpdateCoordinator`, initializes
   `VimarLink` / `VimarProject`, first refresh, registers devices/platforms,
   installs reload listeners. Unload unloads platforms, removes registered
   listeners, pops the coordinator; no explicit VIMAR disconnect is called.
2. `VimarLink.login()` obtains a session. `check_login()` re-logs in when no
   session id exists. `VimarProject.update()` reads VIMAR; coordinator
   distributes updates.
3. VIMAR channels use `CH_*`. HA device type is inferred from VIMAR mapping.
   Unknown object types are logged for diagnosis. Never hardcode per-install
   object ids; discover state names and objects.
4. Protocol: XML over HTTP(S), SOAP `DML-SQL`, `GETVALUE`, `PROPREAD`, `SETVALUE`
   with `SYNCDB` / `NO-OPTIONALS`; `/cgi-bin/dpadws`; login via
   `/vimarbyweb/modules/system/user_login.php`. Login may use `SYNCDB`. Exact
   envelopes, SQL rewriting, mode codes, write order, and polling are in
   `docs/bus-protocol.md`; do not duplicate them here.
5. Polling `CONF_SCAN_INTERVAL`, default `DEFAULT_SCAN_INTERVAL` (8 seconds),
   per config entry. HA receives polling-resolution updates; physical changes can
   take up to one interval. Polling pages the project; browser polling differs.
   See `docs/bus-protocol.md`.
6. Device state keys are state names. Child values contain `status_id`,
   `status_value`, `status_range`. Writes target `status_id`. Local values are
   updated immediately; later VIMAR polls can restore actual hardware/scheduler
   state. Only one VIMAR session per user may be active; a second login can drop
   the first. Use a separate VIMAR user for HA.
7. Synchronous VIMAR I/O runs in HA executor jobs. Never block the event loop.
8. Climate uses `native_*`, `hvac_mode`, `hvac_action`, target temperature,
   current temperature, fan mode, unit, and supported-feature properties supplied
   by `VimarClimate`. `async_set_hvac_mode()`, `async_set_temperature()`, and
   `async_set_fan_mode()` call `save_plan()` / `fan_plan()`; do not reimplement
   mode mapping in `climate.py`.
9. HA can change one aspect at a time; VIMAR receives a complete ordered,
   paced sequence. `save_plan()` returns `StateWrite`; parameters first,
   `funzionamento` last; `SAVE_GAP` / `MODE_GAP`. Missing states are skipped.
   `centralizzato` is `1`; setpoint, season/regulation, unit, timer, current
   values are preserved or updated as implemented. See
   `docs/climate-variants.md`.
10. `ThermostatClimate`: `funzionamento` `0` off, `8` auto, `6` manual, `7`
    manual-timed; readable legacy/timed/frost/night codes; `stagione` `0`
    heat / `1` cool. HA `heat`, `cool`, `auto`, `off` where supported. HA
    `heat` / `cool` writes `funzionamento=8` + matching `stagione`, not manual.
    `mode_manual` is `6`. `set_temperature` uses `mode_manual`, sends
    `setpoint`, `centralizzato`, current `stagione`, `unita`, `temporizzazione`,
    mode last; it does not restore the previous mode. Exact mapping belongs in
    `docs/climate-variants.md`.
11. `FancoilClimate`: `funzionamento` `0` auto, `1` manual, `2` reduction,
    `3` absence, `5` manual-timed, `6` off; HA `heat`, `cool`, `auto`, `off`.
    `regolazione` heat `2`, cool `1`, neutral `0`. `mode_auto=0`,
    `mode_manual=1`, `mode_off=6`. Fan modes `on`, `off`, `low`, `medium`,
    `high` where `velocita_fancoil` exists; `FAN_SPEED_BY_MODE` low `33`,
    medium `66`, high `100`; `modalita_fancoil` optional. Verified vs inferred
    status is in `docs/climate-variants.md`.
12. Temperature changes are not necessarily permanent. VIMAR 01945 scheduler can
    overwrite `setpoint`, `funzionamento`, `stagione`, or related fields. HA
    `schedule` / `timer` + automation implements HA-side timing but cannot write
    VIMAR weekly schedules. Native timed modes are only exposed where
    implemented. See `docs/scheduler.md`.
13. Multiple config entries are supported. Entity uniqueness uses `DOMAIN`,
    `entry.unique_id` prefix, platform, VIMAR object id; device identity uses
    domain, entry prefix, object id. `entity_unique_id_prefix` selects prefix.
14. SSL/TLS: `HTTPAdapter` permits legacy VIMAR TLSv1, uses `AES256-SHA`,
    disables hostname checking in its pool context, verifies according to
    `_certificate`. Optional CA certificate can be downloaded from VIMAR and
    saved. Do not weaken TLS for non-VIMAR use.
15. HACS or manual `custom_components/vimar/`; restart HA; add **VIMAR By-Me
    Hub**. GUI configuration preferred; YAML can be imported. `logger` config for
    `custom_components.vimar: debug`. HA and VIMAR backups before risky changes.

## Climate variant rules

- `detect_variant()` checks `FancoilClimate`, then `ThermostatClimate`.
- `FancoilClimate` matches `regolazione`, `velocita_fancoil`, or
  `modalita_fancoil`.
- `ThermostatClimate` is default; heating-only devices need no `stagione`;
  cooling requires `stagione`.
- `hvac_action` uses output / heating / conditioning when present; not every
  installation exposes every optional state.
- Do not assume every VIMAR installation has a fancoil.

### Add a climate variant

1. Confirm actual states, mode codes, generated web-UI templates, full save
   order, optionals, pauses; verified facts in `docs/bus-protocol.md`, not
   guessing. Keep unverified investigation in `docs-internal/`.
2. Add a module; implement `matches()`, readback, `save_plan`, supported
   modes/fan as needed.
3. Register order in `VARIANTS`; detection uses states, never ids.
4. Add regression tests for mapping, order, missing optionals, modes,
   temperature, fan. Update `docs/climate-variants.md`.
5. Run focused tests, then full tests + Ruff + Black + Pyright.

### Add or change a device type

1. Find actual object type, states, meanings from HA debug output or VIMAR;
   unknown objects are logged; see `CONTRIBUTING.md`.
2. Update VIMAR mapping, add platform if needed, preserve entity ids and
   registry compatibility.
3. Add tests, update relevant docs, run HACS/hassfest checks.

### Change state updates

- Climate `save_plan()` ordered writes go through `async_change_state_sequence`,
  never parallel per-field writes.
- `change_state()` sends simple updates; missing states are skipped; sync local
  values; invent no states.
- Preserve multi-instance, reload/unload, authentication, platform registration,
  config-entry isolation.
- `vimar.exec_vimar_sql` is admin/raw SQL. No experiments on production data
  without explicit approval; reversible read-only checks or a copy.

### Scheduler work

Read `docs/scheduler.md`. Distinguish VIMAR scheduler from HA scheduling. For
reversible scheduler changes: backup, read, write, read-back verify, restore,
verify restore. Leave no test values. HA has no native VIMAR 01945 weekly
schedule bridge.

## Development

**Requirements:** Python **3.13+**; Home Assistant custom integration.
Current version constraints are repository truth: `hacs.json` lists HACS minimum
Home Assistant **2025.10.2**; `custom_components/vimar/manifest.json` lists
**2026.1.0**; `requirements_dev.txt` pins **homeassistant==2026.1.3** for
development. Check `hacs.json`, `custom_components/vimar/manifest.json`,
`requirements_dev.txt`, `pyproject.toml`, `pyrightconfig.json`, and `docs/`
before version changes. Requirements, HA, and
`pytest-homeassistant-custom-component` pins must remain compatible. Verified
local environment for checks: **Home Assistant 2026.2.3 + Python 3.13.18**.
Do not silently replace pinned versions with older versions.

**Style:** Black `100`; Ruff `100`; Pyright `basic`; Python 3.13. Comments only
for non-obvious why/how, not obvious what. Follow surrounding style.

Run from repository root in an existing `.venv`:

> **Location:** Project root

```bash
.venv/bin/python -m pytest -q
.venv/bin/ruff check custom_components/vimar
.venv/bin/black --check --line-length 100 custom_components/vimar
.venv/bin/pyright --pythonpath .venv/bin/python custom_components/vimar
```

Focused checks:

> **Location:** Project root

```bash
.venv/bin/python -m pytest tests -q
.venv/bin/python -m pytest tests/unit/test_climate_variants.py -q
.venv/bin/ruff check custom_components/vimar tests/unit/test_climate_variants.py
.venv/bin/black --check --line-length 100 custom_components/vimar tests/unit/test_climate_variants.py
```

Creating an environment: Python 3.13, install `requirements_dev.txt`, run tests
and quality tools. Standalone `vimarlink` simple read-only probing needs only
`requests`; integration tests need Home Assistant. Use `--pythonpath` for Pyright
in a virtual environment.

**Safety:** No real user data. Safe read-back/write tests require explicit
approval, reversible test device, backup, read-back, restore; leave no test
changes. Bar Untergeschoss `climate.untergeschoss_bar_4`, when explicitly
requested, must be `off` at end. Live VIMAR hosts/credentials are private and
never go into committed docs, logs, commits, or test data. Use `secrets.env`,
`docs-internal`, HA secrets. Full checks on `tests/` may require cleaning or
separating pre-existing style issues; do not modify unrelated tests just to
make checks green.

## Documentation

`docs/` contains publishable documentation only, no private infrastructure,
secrets, local test setups, issue analysis, history, contradictions, or duplicate
content. `docs-internal/` holds local private notes. `docs/*-local.md` is local.
Repo documentation is English. `docs/` findings require current verified work;
keep unverified investigation in `docs-internal/`. No placeholders.

| File | Content |
|---|---|
| `docs/bus-protocol.md` | VIMAR By-Web requests, SOAP envelopes, `DML-SQL`, `SETVALUE`, `SYNCDB`, `NO-OPTIONALS`, SQL quirks, climate object model, mode codes, write order, polling, login, permissions, open points. |
| `docs/climate-variants.md` | Climate variant files, detection, states, HA/VIMAR mode mapping, ordered save plan, supported modes, verified status, open points. |
| `docs/scheduler.md` | VIMAR scheduler vs HA scheduling, temporary changes, conflicts, native timed modes, weekly scheduler SOAP format, safe restore test, live test status. |

Update existing sections rather than append conflicting notes; update this table
when adding/removing `docs/`. Reference topics instead of copying. Workspace-wide
findings go in workspace `AGENTS_*.md`, not project `docs/`. User docs belong in
`README.md`, contribution instructions in `CONTRIBUTING.md`.

## Compatibility

- Home Assistant custom integration `vimar`, VIMAR By-Me Hub; VIMAR hardware
  01945 / 01946; By-Me / By-Web.
- Currently forwarded platforms: binary sensor, light, cover, switch, climate,
  media player, scene, sensor. A reserved `fan` type does not create a HA `fan`
  platform. Limitations are in `README.md`; no separate HA fan platform is
  implemented.
- Check current VIMAR firmware; no unverified compatibility claims.
- Unimplemented VIMAR devices/channels are not supported merely because they
  appear on the bus.
