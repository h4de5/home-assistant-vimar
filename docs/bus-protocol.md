# VIMAR By-Web request protocol

Behaviour of the By-Web web application as seen on the wire, recorded from a real
installation by driving the web UI in a browser and capturing every request. Use this
as the reference for what the integration should send.

## Endpoints

| Purpose | Request |
|---|---|
| Login | `POST /vimarbyweb/modules/system/user_login.php` |
| Session check | `POST /vimarbyweb/modules/system/dpadaction.php` (`op=getjScriptEnvironment&context=runtime`) |
| Server time | `POST /vimarbyweb/modules/system/dpadaction.php` (`op=getserverlocaltime`) |
| Data channel | `POST /cgi-bin/dpadws` (SOAP/XML, `SOAPAction: dbSoapRequest`) |
| UI templates | `GET /vimarbyweb/modules/system/loadtemplate.php?tpl=<name>&mode=auto\|id=<id>` |

Everything that reads or writes device data goes through `/cgi-bin/dpadws`.
The browser uses jQuery 1.7.1 and polls roughly once per second.

## Login

The browser posts the credentials in the **body**, not in the query string:

```
POST /vimarbyweb/modules/system/user_login.php
Content-Type: application/x-www-form-urlencoded

sessionid=&username=<user>&password=<password>&remember=1&op=login
```

The response carries the session id used by every later SOAP request:

```xml
<user_login><result>0</result><username>…</username>
<sessionid>…</sessionid><operation>login</operation></user_login>
```

`result` `0` means success, anything else is an error code.

The integration calls the same endpoint as `GET` with the password in the query string
(`remember=0`). It works, but the password ends up in the server's access log and in
browser history. Prefer `POST`.

## Write permission

Writing data is a **second, per-action login**, not part of the session:

```
POST /vimarbyweb/modules/system/user_login.php
sessionid=<session>&username=<user>&password=<password>&remember=0&op=promotion&permission=permission_vimar_level_1
```

The web UI sends this when the user confirms a change (a password dialog appears before
the first write). `result` `21` means the account has no write permission. The SOAP
`SETVALUE` operation itself does **not** enforce this, so an integration can write with
an account that the web UI refuses. See "open points" below.

## SOAP envelopes

Read (SQL against the internal database):

```xml
<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/">
 <soapenv:Body><service-databasesocketoperation xmlns="urn:xmethods-dpadws">
  <payload>NO-PAYLOAD</payload><hashcode>NO-HASCHODE</hashcode>
  <optionals>NO-OPTIONAL</optionals>
  <callsource>WEB-DOMUSPAD_SOAP</callsource>
  <sessionid>SESSION</sessionid><waittime>5</waittime>
  <function>DML-SQL</function><type>SELECT</type>
  <statement>SELECT … ;</statement><statement-len>LEN</statement-len>
 </service-databasesocketoperation></soapenv:Body>
</soapenv:Envelope>
```

Note `NO-OPTIONAL` (singular) for SQL, `NO-OPTIONALS` (plural) for element writes.

Write:

```xml
<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/">
 <soapenv:Body><service-runonelement xmlns="urn:xmethods-dpadws">
  <payload>NEW_VALUE</payload><hashcode>NO-HASHCODE</hashcode>
  <optionals>SYNCDB | NO-OPTIONALS</optionals>
  <callsource>WEB-DOMUSPAD_SOAP</callsource>
  <sessionid>SESSION</sessionid><waittime>10</waittime>
  <idobject>OBJECT_ID</idobject>
  <operation>SETVALUE</operation>
 </service-runonelement></soapenv:Body>
</soapenv:Envelope>
```

A successful write answers `<result>DPCM-0000</result>` and carries no payload.
SQL answers `<result>DPCM-0000</result>` plus `NextRows` and `Row000001…` lines with
quoted columns.

Other element operations seen in the web UI but unused by the integration:
`GETVALUE` (reads a single object; the browser sends it for the measured temperature)
and `PROPREAD` (reads a hardware property, e.g. `optionals=ParametriTermostato` for a
thermostat). Both are optional.

### `SYNCDB` vs `NO-OPTIONALS`

* `SYNCDB` – the value is written to the database **and** sent to the bus. Used for all
  "parameters" of a climate object (setpoint, season, unit, timer, centralized flag,
  channel, source).
* `NO-OPTIONALS` – plain write, no explicit DB sync. Used for the thermostat mode
  (`funzionamento`) and for simple actuators such as lights.

Rule of thumb for climates: everything with `SYNCDB`, except the mode.

## SQL quirks

The SQL engine treats **double quotes as identifiers, not string literals**:

```sql
SELECT … WHERE OPTIONALP LIKE "%category=%"     -- returns NextRows: 0, silently
SELECT … WHERE OPTIONALP LIKE '%category=%'     -- works
```

`vimarlink._request_vimar_sql()` rewrites `"` to `&apos;` before sending, so the
integration's Python-side double quotes work by accident of that replacement. A query
written by hand must use single quotes.

`LIMIT 0, 300` works as expected. Column aliases are fine as long as they are unique;
duplicate aliases silently produce empty results.

## Polling

The web UI polls only the objects that are actually displayed:

```sql
SELECT ID,NAME,STATUS_ID,CURRENT_VALUE FROM DPADD_OBJECT WHERE ID IN (<ids of the visible widgets>);
```

Measured: **42 rows / ~1.8 kB** every ~1022 ms while one room is open.

The integration polls the whole project in 2 paged queries every `DEFAULT_SCAN_INTERVAL`
(8 s), measured at **284 rows / ~46 kB**. That is ~25x the payload of a browser poll per
request and 8x less frequent. Consequences:

* A physical change is visible in HA up to 8 s late.
* An update cycle pushes ~5.8 kB/s into the web server instead of ~1.8 kB/s.

## Climate object model

A climate device is a parent object (e.g. `CH_Clima`) with one child object per state,
linked through `DPADD_OBJECT_RELATION` (`RELATION_WEB_TIPOLOGY = 'BYME_IDXOBJ_RELATION'`).
The child names are the stable identifier — ids differ per installation.

Thermostat with heating and cooling (variant `thermostat`, see
[climate-variants.md](climate-variants.md)):

| state name | meaning | values |
|---|---|---|
| `funzionamento` | operating mode | see below |
| `stagione` | season / heating or cooling | `0` winter, `1` summer |
| `setpoint` | target temperature | float |
| `temporizzazione` | timer | minutes, `0` = off |
| `temperatura` | measured temperature | float |
| `unita` | unit | `0` = °C, `1` = °F |
| `centralizzato` | centralized control on/off | `0`/`1` |
| `on/off` | output state (optional) | `0` idle, `1` active |
| `umidita` | humidity (optional) | float |

Mode codes (`funzionamento`), old generation — the 01945/01946 web servers:

| value | mode |
|---|---|
| `0` | off |
| `2` | off with timer |
| `3` | frost protection |
| `4` | night / reduced |
| `5` | night with timer |
| `6` | manual |
| `7` | manual with timer |
| `8` | automatic |

New generation (Vimar 330 thermostats) uses a different numbering: `0` auto, `1` manual,
`2` reduction, `3` absence, `4` protection, `5` timer manual, `6` off, and
`stagione` `0` neutral, `1` summer, `2` winter. The web UI keeps both tables and picks
one by a `generation` flag inside the thermostat template.

## Writing a climate object

The web UI never writes a single field. It applies the user's edit locally and then
saves the **whole tuple** so that the thermostat receives a consistent picture.
Order, optionals and the delay between the requests are part of the protocol:

1. `temporizzazione` – kept when the mode is one of the timed modes (`2`, `5`, `7`) and
   raised from `0` to `1`; written as `0` for every other mode
2. `setpoint`
3. `unita`
4. `stagione`
5. fan states (fancoil devices only): `modalita_fancoil`, `velocita_fancoil`
6. `centralizzato` – always `1`
7. **500 ms later** `funzionamento` with `NO-OPTIONALS`

Steps 1–6 use `SYNCDB` and are sent back to back; the mode follows after the delay, so
the thermostat never sees a new mode combined with stale parameters. The newer
"generation II" template instead enqueues only the fields that changed, 200 ms apart,
mode last.

Writing a single field (which is what the integration does) therefore has two failure
modes: the device can receive an inconsistent tuple, and an open web UI can read it
while it is half written.

## Comparing with the integration

| Aspect | Web UI | Integration |
|---|---|---|
| login | `POST`, password in body | `GET`, password in query string |
| poll | 1 s, only visible objects (~1.8 kB) | 8 s, whole project (~46 kB) |
| climate write | full tuple, mode last, 500 ms delay | one `SETVALUE` per field, all in parallel |
| setpoint change | keeps the current mode | forces mode `manual` and `centralizzato=1` |
| `SYNCDB` | all parameter states | same (`VimarLink.get_optionals_param`) |
| `PROPREAD` / `GETVALUE` | used for temperature and thermostat parameters | not used |

## Open points

* Whether `SETVALUE` really bypasses the level-1 write permission of the web UI has not
  been verified against a restricted account. If it does not, a write from Home
  Assistant after the permission was granted once is enough for the whole session.
* `PROPREAD … ParametriTermostato` returns thermostat hardware parameters. It is not
  needed to control the device, but it may be the source of the mode list Home Assistant
  should offer (see `climate-variants.md` and issue #66).
