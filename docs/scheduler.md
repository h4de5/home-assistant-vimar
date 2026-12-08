# Climate scheduler

The VIMAR 01945 climate scheduler is **not** implemented by the Home Assistant
integration. Temperature changes made through `climate.set_temperature`, `climate.set_hvac_mode`
or this integration are only writes to `setpoint`, `funzionamento`, `stagione`,
`centralizzato`, `unita` and related fields. They do not edit the 01945 weekly scheduler.
A plain `climate.set_temperature` in this integration writes `funzionamento=manual`.

## What can be scheduled with Home Assistant

Home Assistant has built-in scheduling, but it is separate from the schedule stored in the
VIMAR web server:

1. Add a **`schedule`** helper (or `timer` helper) under **Settings → Devices & services → Helpers**.
2. Create an automation or script that listens to schedule slot changes or timer completion.
3. Use `climate.set_temperature`, `climate.set_hvac_mode`, `climate.set_fan_mode`, etc. as actions.

For the user's requested "one hour, +0.1 °C, then restore" pattern, a `timer` helper or a
`script` with `delay` plus automation can work, but it does not write a one-off schedule into
01945. The pattern is:

```yaml
actions:
  - action: climate.set_temperature
    target:
      entity_id: climate.<thermostat>
    data:
      temperature: "{{ states('sensor.original_temperature') | float(0) + 0.1 }}"
  - delay:
      hours: 1
  - action: climate.set_temperature
    target:
      entity_id: climate.<thermostat>
    data:
      temperature: "{{ states('sensor.original_temperature') | float(0) }}"
```

In practice, snapshot the current setpoint in a `trigger_variables`, `variables`, `input_number`
helper or automation trace instead of reading a custom `sensor.original_temperature`, unless that
helper actually exists. Verify `state_attr(entity_id, 'temperature')`, not `current_temperature`,
because `current_temperature` is room temperature while `temperature` is target temperature.

### Conflict with 01945 scheduler

A one-hour HA change can still be overwritten earlier or restored to a different value if 01945
has a schedule event. The observed conflict is real: a setpoint that HA changes can return to the
scheduled value after a scheduler update. The live test on Bar Untergeschoss verified that a
`setpoint` change sent by Home Assistant can first read back as changed and later be reverted to
the value that 01945 schedules.

To make an HA override win:

* disable or suspend the 01945 scheduler for this thermostat, or
* implement a handover: on HA start, set 01945 `funzionamento` to a mode that disables scheduler
  writes, or set scheduler slots to the desired temperature first, or
* use the 01945 scheduler itself instead of an HA one-hour override.

The original Home Assistant `set_temperature` logic writes `funzionamento=manual`; if the
scheduler conflict comes from `funzionamento=auto`, manual may already avoid it. Verify on
the actual installation before relying on it. It is not safe to infer scheduler processing
from other thermostats. Bar Untergeschoss has modes
`0 off`, `8 auto`, `6 manual`, `7 manual+timer`, `3`, `4`, `2`, `5` recorded from the template;
only `0`, `8`, `6`, `7` are practical candidates for testing. `7` + `temporizzazione=60` is a
possible native timed override, but it was **not** verified in this test run.

### Native VIMAR timed mode

If it applies to the installed thermostat, `funzionamento=7` (manual + timer) may provide a
native temporary override, often restoring scheduler/auto operation after `temporizzazione`
minutes. Check the VIMAR documentation or a reversible test. `temporizzazione` is written as a
number; the recorded web UI type allows `1..99`, and other pages render it as minutes. The
current Home Assistant variant does not expose `7`, and it does not write a one-hour override.
In this integration, plain `set_temperature` writes `funzionamento=manual`, not `7`.

## VIMAR web scheduler requests

The VIMAR web UI's **Scheduler** button opens:

```text
GET .../modules/system/loadtemplate.php?tpl=scheduler&tag=climate&mode=weekly|id=<object-id>
```

The scheduler id is the climate object id, not a child object id.

### Read one weekly schedule

SOAP operation: `service-vimarclimateeventgettimeschedule`

```xml
<idobject>OBJECT_ID</idobject>
<mode>CLIMATE</mode>
<type>WEEKLY</type>
<weekday>0</weekday>          <!-- Monday; 0..6, depends on UI language but numeric ids are stable -->
<season>1</season>            <!-- Bar sn=1; query selector value inverted vs some UI flags -->
<waittime>300</waittime>
```

Successful result is `DPCM-0000`. `schedule` contains JSON:

```json
{
  "wd": 3,
  "sn": 1,
  "it": [
    {"s": 0,    "d": 540, "v": 0},
    {"s": 540,  "d": 660, "v": 1},
    {"s": 1200, "d": 240, "v": 0}
  ]
}
```

* `wd`: weekday, `0..6`, usually Monday `0`.
* `sn`: scheduler season selector. On Bar Untergeschoss, reading `sn=1` works.
* `it`: intervals; `s` = start minute in day `0..1439`, `d` = duration in minutes,
  `s + d` must not exceed `1440`, `v` = value.
* `v` is **not temperature**. For climate schedules, `v=0`, `v=1`, `v=2` selects `t1`, `t2`, `t3`.
* The temperature values for `t1`, `t2`, `t3` are separate scheduler fields, not inside `it`.
  On Bar Untergeschoss they can be read/written as `t1`, `t2`, `t3` child objects; recorded
  values were `t1=16`, `t2=17.5`, `t3=18.5`, but these are household defaults, not integration
  defaults.
* Gaps default to the last/current value in the web UI, not necessarily `0`.

### Write one weekly schedule

SOAP operation: `service-vimarclimateeventsettimeschedule`

```xml
<idobject>OBJECT_ID</idobject>
<mode>CLIMATE</mode>
<type>WEEKLY</type>
<schedule>{"wd":3,"sn":1,"it":[{"s":0,"d":540,"v":0},...]}</schedule>
<waittime>300</waittime>
```

Notes:

* `weekday` is **not** a request field for SET; `wd` inside `schedule` chooses the weekday.
* `schedule` is a JSON **string**, XML-escaped by SOAP, not nested JSON.
* `PERIODICAL` also exists in the template (`service-vimarclimateeventgettimeschedule` /
  `service-vimarclimateeventsettimeschedule` with `type=PERIODICAL`); details are not implemented
  in the integration and were not verified.
* Unknown weekday/season combinations return `DPWS-406 Unknown-Schedule`.
* A schedule response `DPCM-0000` does not prove final schedule shape unless followed by read-back.
  Always read the same `weekday` + `season`, verify, restore backup if testing.

### Full web-UI save sequence

For scheduler saves, `scheduler_schedule_save()` writes **only changed and loaded days**. For each
changed `wd`, it calls `scheduler_weekly_weekday_write`, then one call per scheduler `sn`, then it
optionally writes scheduler `t1`, `t2`, `t3` values for changed scheduler thermostat settings.
The schedule conversion used by the VIMAR web UI is:

```js
{"wd":weekday,"sn":season,"it":[{"s":start,"d":duration,"v":value}]}
```

where adjacent equal `v` intervals are merged. The web UI scheduler load uses `schedule.it`, not
`schedule.w`, `schedule.s`, or `schedule.d`; those are browser session notes, not 01945 format.

### Live test performed on Bar Untergeschoss

On the user-approved test thermostat, an inactive weekday (`wd=3`, `sn=1`) was read. The first
interval was changed (`v=0 → v=1`), read back after writing, then original schedule was restored
and read back again. Read-back after test:

```json
{"wd":3,"sn":1,"it":[{"s":0,"d":540,"v":0},{"s":540,"d":660,"v":1},{"s":1200,"d":240,"v":0}]}
```

Restore read-back had identical intervals. No schedule values remain changed. Bar Untergeschoss
must be left `off`.
