# Climate variants

VIMAR ships several families of climate devices. They do not share the same states,
the same mode codes, or the same way of expressing heating and cooling, which is why
one flat implementation cannot cover them. Each family lives in its own file under
`custom_components/vimar/climate_variants/`; `climate.py` only wires the Home Assistant
interface to the variant that matches the device.

## Files

| File | Content |
|---|---|
| `climate_variants/base.py` | Shared logic: HA mode mapping, state helpers, building the ordered save plan, `StateWrite` |
| `climate_variants/thermostat.py` | Thermostats with heating **and** cooling (`stagione`), mode codes of the old generation |
| `climate_variants/fancoil.py` | Fancoil devices (`regolazione`, `modalita_fancoil`, `velocita_fancoil`), mode codes of the new generation |
| `climate.py` | `VimarClimate` entity, delegates every property and service call to `self._variant` |

## Detection

`climate_variants.detect_variant(entity)` walks the variant list in order and takes the
first match:

1. `FancoilClimate` – the device has `regolazione`, `velocita_fancoil`, or `modalita_fancoil`.
2. `ThermostatClimate` – default for anything else that reaches the climate platform.

Detection is based on state names, never on object ids, because ids differ per
installation while the names come from the VIMAR profile.

## State names per variant

| state | thermostat | fancoil | meaning |
|---|---|---|---|
| `funzionamento` | yes | yes | operating mode |
| `setpoint` | yes | yes | target temperature |
| `temporizzazione` | yes | yes | timer |
| `temperatura` / `temperatura_misurata` | yes | yes | measured temperature |
| `unita` | yes | yes | unit (`0` °C, `1` °F) |
| `centralizzato` | yes | optional | centralized control |
| `stagione` | yes (heat + cool) | – | season, `0` winter `1` summer |
| `regolazione` | – | yes | heating/cooling/neutral zone, `2`/`1`/`0` |
| `on/off` | optional | optional | output state, `0` idle |
| `umidita` | optional | optional | humidity |
| `modalita_fancoil`, `velocita_fancoil` | – | yes | fan mode and speed |
| `stato_boost on/off` | – | not yet read | optional output / boost in source history |

## Mode codes

Thermostat (old generation):

| HA mode | `funzionamento` | `stagione` |
|---|---|---|
| off | `0` | unchanged |
| heat | `8` (auto) | `0` |
| cool | `8` (auto) | `1` |
| auto | `8` | unchanged |
| manual | `6` | unchanged |

Fancoil (new generation):

| HA mode | `funzionamento` | `regolazione` |
|---|---|---|
| off | `6` | unchanged |
| heat | `1` (manual) | `2` |
| cool | `1` (manual) | `1` |
| auto | `0` | unchanged |
| manual | `1` | unchanged |

The constants live in `const.py` (`VIMAR_CLIMATE_*_I` for the thermostat,
`VIMAR_CLIMATE_*_II` for the fancoil).

Readback checks `off`, then `auto`, then uses `stagione`/`regolazione` to choose
`heat` or `cool`. On the thermostat, setting `heat` or `cool` writes `auto`, not
VIMAR's `manual`; consequently `funzionamento=auto` reads back as HA `auto`, not which
of `heat`, `cool`, or `auto` selected it. The fancoil writes `manual` for `heat` and
`cool`: in `auto` it follows its weekly program and the selected season has no visible
effect. With a non-off, non-auto `funzionamento`, readback falls back to `heat`/`cool`
based on the season state.

`HVACMode.MANUAL` does not exist in Home Assistant. `manual` above is the VIMAR
`funzionamento` code, and a plain `set_temperature` request selects it. A plain
`set_temperature` request preserves currently selected `stagione`, sends `centralizzato=1`,
and writes `setpoint` with `SYNCDB`. The fancoil writes `setpoint` with `NO-OPTIONALS`
(see [Fancoil plan](#fancoil-plan)).

## Save plan

Home Assistant allows changing exactly one aspect at a time (mode, temperature, fan).
The web UI does not have that restriction: it edits a copy of the object and saves the
whole tuple. The variants follow the web UI, because a thermostat that receives only
one field can end up in a state that is not reachable through the UI.

`base.ClimateVariant.save_plan()` therefore always returns an ordered list of
`StateWrite(state, value, pause)` and the entity sends it through
`VimarEntity.async_change_state_sequence()`. Missing states are skipped, so one plan
works for devices with and without `centralizzato`, `unita` or `on/off`.

Thermostat plan, as recorded from the web UI (see [bus-protocol.md](bus-protocol.md)):

| # | state | value | optionals | pause |
|---|---|---|---|---|
| 1 | `temporizzazione` | `1`… for timed modes, else `0` | `SYNCDB` | 0 |
| 2 | `setpoint` | new or current setpoint | `SYNCDB` | 0.2 s |
| 3 | `unita` | current | `SYNCDB` | 0.2 s |
| 4 | `stagione` | new or current | `SYNCDB` | 0.2 s |
| 5 | `centralizzato` | `1` | `SYNCDB` | 0.2 s |
| 6 | `funzionamento` | new or current mode | `NO-OPTIONALS` | 0.5 s |

Writing the mode last and with a delay is not cosmetic. The web UI keeps a one second
poll running; if the mode arrives before its parameters, both the thermostat and any
open browser tab can observe a combination the UI would never produce.

### Fancoil plan

The fancoil does not take the whole tuple: it reacts to every single write, and any
`setpoint` write switches it back to manual (= on). `FancoilClimate.save_plan()`
therefore sends only the states that belong to the requested change:

| change | writes |
|---|---|
| off | `funzionamento=6` |
| auto | `regolazione` (current season), `funzionamento=0` |
| heat / cool | `regolazione` (`2`/`1`), `funzionamento=1`, `setpoint` (current) if it is ≥ 7 °C |
| temperature | `setpoint` (new), `temporizzazione=1` |
| fan mode | `modalita_fancoil`, `velocita_fancoil` |

`setpoint` is sent with `NO-OPTIONALS`, as the web UI does for this family
(`StateWrite.optionals`); with `SYNCDB` the web server stores the value but does not
forward it to the physical thermostat. `temporizzazione=1` after the setpoint makes the
web server forward it. While the device is off the web server reports the antifreeze
setpoint (e.g. `4.5`); `heat`/`cool` do not write that value back.

`velocita_fancoil` reads back rounded by the bus (`66` comes back as `67`), so the fan
mode splits halfway between the written speeds `33`/`66`/`100`. `modalita_fancoil=0`
is automatic speed in "Interblocco" mode and is not reported as fan `off`.

Requests to the web server are serialized in `VimarLink.set_device_status()`: the web
server drops or reorders `SETVALUE` requests that arrive concurrently, e.g. from a
script that switches off several climates at once.

## Supported modes

`hvac_modes` is derived from the states the device actually has:

* `FancoilClimate` → `heat`, `cool`, `auto`, `off`
* `ThermostatClimate` with `stagione` → `heat`, `cool`, `auto`, `off`
* `ThermostatClimate` without `stagione` → `heat`, `auto`, `off` (heating only)

This is a heuristic: see issue #66, "Not all HVACs support all hvac modes". The web UI
decides the same question from a per-device capability list it reads from the web
server, not from the presence of a state. The state list is the closest signal
available through the SQL interface, and the integration logs the detected variant and
mode list at `INFO` level so a wrong classification can be reported.

## Open points

* The thermostat variant has been verified against a live device (heating and
  cooling, `stagione`, mode codes of the old generation). The fancoil variant has been
  verified on `CH_HVAC_NoZonaNeutra` 2-pipe fancoils behind a 01946 web server
  (heating, off, temperature, fan speed). Cooling and fancoils with a neutral zone
  have not been exercised.
* Issue #100 reports that `current_temperature` gets stuck while the browser keeps
  working. The web UI refreshes the measured temperature through its own poll plus a
  `GETVALUE` on the temperature object, so the value is not only delivered by the
  `DPADD_OBJECT` poll the integration uses. Worth checking whether the object needs an
  explicit read to be woken up.
* Issue #70, "impossible to set cooling mode in manual", is the old single-field write:
  `async_set_temperature` forced mode `manual` and left `stagione` alone. The full save
  plan removes the cause, but the behaviour still has to be confirmed by the reporter.
