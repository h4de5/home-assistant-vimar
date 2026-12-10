# GitHub-Vimar-Platform

Home Assistant custom integration for VIMAR By-Me / By-Web automation. It controls
lights, climates, covers, switches, sensors, media players, scenes, and related
entities on VIMAR 01945/01946 web servers through HTTP/HTTPS and XML polling.

## Workspace rules

Apply workspace-wide rules in `/workspace/development/AGENTS.md`, including task
scope, documentation, Git, subagent, testing, and file-permission rules. Project
rules here do not weaken them.

- Do not act without a clear order; keep changes scoped; preserve unrelated work.
- Read `docs/` before changing code. Known issues, workarounds, protocol details,
  and prior decisions are not rediscovered from scratch.
- Documentation and code comments are written in English. User responses follow
  the user's language.
- Run relevant tests and report exactly what ran and what failed. Do not call work
  complete when checks failed or were not run.
- No private infrastructure, credentials, secrets, local test setups, issue
  analysis, history, outdated alternatives, or contradictions in publishable
  documentation. Keep private investigation in `docs-internal/`; never commit
  `opencode.json`, `.vscode`, `.venv`, `venv`, `secrets.env`, `session.pid`, or
  other local artifacts.
- `AGENTS.md` is canonical. `CLAUDE.md` is only a short pointer. `README.md` holds
  user installation/configuration/usage/troubleshooting; `CONTRIBUTING.md` holds
  contributor guidance. Application details belong in `docs/`, not here.
- Home Assistant custom integration `vimar`, **VIMAR By-Me Hub**; hardware
  01945/01946; By-Me / By-Web. Currently forwarded platforms: binary sensor,
  light, cover, switch, climate, media player, scene, sensor. No separate `fan`
  platform is implemented. Multiple VIMAR instances are supported.
- Python **3.13+**. Current HACS minimum Home Assistant version: **2025.10.2**.
  Check current repository version pins in `hacs.json`, `requirements_dev.txt`,
  `custom_components/vimar/manifest.json`, `pyproject.toml`,
  `pyrightconfig.json`, and `docs/` before version changes; keep Home Assistant,
  test, and tooling pins compatible.
- `custom_components/vimar/` - main integration.
- `custom_components/vimar/climate_variants/` - one module per climate family.
- `custom_components/vimar/vimarlink/vimarlink.py` - VIMAR communication
  (HTTP/XML, TLSv1 compatibility); see `docs/bus-protocol.md`.
- `examples/` - standalone debug tools; never commit real
  `examples/credentials.cfg`.

## Development

Run from repository root in an existing `.venv`:

> **Location:** Project root

```bash
.venv/bin/python -m pytest -q
.venv/bin/ruff check custom_components/vimar
.venv/bin/black --check --line-length 100 custom_components/vimar
.venv/bin/pyright --pythonpath .venv/bin/python custom_components/vimar
```

Creating an environment: Python 3.13, install `requirements_dev.txt`, run checks.
Style: Black `100`, Ruff `100`, Pyright `basic`. Safety: no real user data;
safe read-back/write tests require explicit approval, reversible test device,
backup, read-back, restore, and no leftover test changes. If
`climate.untergeschoss_bar_4` is explicitly tested, leave `off`.

## Documentation

`docs/` contains currently verified, publishable, non-duplicated documentation
only. `docs-internal/` contains local private notes. `docs/*-local.md` is local.
Update existing sections rather than add conflicting notes. Update this table
when adding/removing `docs/`; keep it complete. Project findings do not go in
workspace `AGENTS_*.md`. Workspace-wide findings belong there, not project docs.

| File | Content |
|---|---|
| `docs/bus-protocol.md` | VIMAR By-Web requests, SOAP envelopes, `DML-SQL`, `SETVALUE`, `SYNCDB`, `NO-OPTIONALS`, SQL quirks, climate object model, mode codes, write order, polling, login, permissions, open points. |
| `docs/climate-variants.md` | Climate variant files, detection, states, HA/VIMAR mode mapping, ordered save plan, supported modes, verified status, open points. |
| `docs/scheduler.md` | VIMAR scheduler vs HA scheduling, temporary changes, conflicts, native timed modes, weekly scheduler SOAP format, safe restore test, live test status. |
