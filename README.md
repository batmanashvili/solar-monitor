# solar-monitor

Telegram bot that watches a 5-plant Solarman Business fleet, posts an hourly
Georgian status report and a daily summary to a group, and answers `/s` and
`/m` on demand. Runs unattended on a single Linux box with cron + systemd.

```
                          ┌──────────────────────────────────────────┐
   cron 10:00–16:00  ─►   │ check.py    →  build_hourly_report  ─►   │
                          │                                          │
   cron 20:00        ─►   │ summary.py  →  build_daily_report   ─►   │  Telegram
                          │                                          │   group
   systemd long-poll ─►   │ bot.py      →  /s  /summary  /m  /help ─►│
                          │                /mode (group), /power (DM)│
                          └──────────────────────────────────────────┘
                                    │                  │
                                    ▼                  ▼
                          Solarman HTTP API     PVGIS averages
                          (JWT bearer, 2mo)      (data/*.json)
```

---

## The fleet

| Name        | Solarman ID | Peak  | Region | Mount         | Slope | Baseline file        |
|-------------|-------------|------:|--------|---------------|------:|----------------------|
| sabajo      | 65363679    |  50 kW| Vale   | flat roof     |   0°  | `pvgis_roof_3.json`  |
| naokhrebi   | 65363631    |  50 kW| Vale   | ground        |  37°  | `pvgis_ground_37.json`|
| EMPA        | 65355538    | 500 kW| Arali  | ground        |  37°  | `pvgis_ground_37.json`|
| magazia50   | 66605360    |  50 kW| Arali  | flat roof     |   3°  | `pvgis_roof_3.json`  |
| magazia30   | 66605349    |  30 kW| Arali  | flat roof     |   3°  | `pvgis_roof_3.json`  |

`magazia50` and `magazia30` share the same roof. They are **combined into a
single virtual `magazia` block** for the hourly and daily reports, but
**named separately** in the low-power alert so the operator can tell which
inverter has the fault.

The 0°-roof plant (sabajo) reuses the 3°-roof PVGIS baseline; per
operational decision, the 3° difference is acceptable for 1-kWp expectations.

---

## What the bot does

- **Every hour, 10:00–16:00** — posts a Georgian status report to the group:
  per-plant block (name, status, current kW, expected kW with delta,
  weather), 4 blocks total (3 standalone + combined `magazia`).
- **Every day at 20:00** — posts a Georgian end-of-day summary: per-plant
  kWh totals + a fleet footer
  (`სულ ყველა სადგურიდან: … kWh / მოლოდინი … / შეფასება …`).
- **`/s` or `/summary` in the group** — replies on demand with the same
  daily summary. Open to anyone in the group.
- **`/m` in the group** — replies on demand with a month-to-date summary:
  per-plant kWh totals for the current calendar month so far + a fleet
  footer, same shape as the daily report. Expected output is prorated to
  the number of days elapsed in the month (via Solarman's
  `.../stats/month` endpoint, which returns one record per day so far), so
  a plant performing normally reads as "normal" whether it's the 1st or
  the 28th. Open to anyone in the group.
- **`/mode` in the group** — shows inline buttons to switch the hourly
  notifications between *all* (full report every hour) and *warnings only*
  (the hourly report is posted only when a plant is offline/partial; the
  low-power alert and error messages always go out). Any group member can
  switch it. Silent in DMs. The choice is stored in `data/settings.json`
  and read by the hourly cron job. The daily summary is unaffected.
- **`/power` in DM, authorized users only** — live per-plant kW dump in
  English, useful for ad-hoc spot checks. Silent in groups.
- **Low-power alert (any plant)** — if any plant in the fleet is producing
  below 5 kW between 10:00 and 18:00 (and is reporting at all), a separate
  Georgian alert lists every offender by name. Because `magazia30` and
  `magazia50` are catalogued separately in `plants.py`, the alert names
  the specific failed inverter even though they share the daily/hourly
  combined "magazia" block.

Unrecognized commands and unauthorized `/power` attempts are dropped silently.

---

## Architecture

Flat Python modules. Each entry point is thin and orchestrates the same
shared building blocks.

| Module        | Responsibility                                                  |
|---------------|-----------------------------------------------------------------|
| `config.py`   | Single `.env` loader; exports constants used everywhere.         |
| `plants.py`   | Typed catalog of the 5 plants + magazia grouping.                |
| `solarman.py` | Thin HTTP client: `fetch_day_record`, `fetch_month_record`, `fetch_weather`, `TokenExpired`, `PlantAccessDenied`. |
| `pvgis.py`    | PVGIS baseline lookups + cosine-bell synthetic hourly expected.  |
| `analytics.py`| Status classifier, magazia aggregation, fleet totals, magazia low-alert. |
| `locale_ge.py`| Georgian status labels, weather translation, number formatters.  |
| `reports.py`  | Builds the actual Telegram message bodies.                       |
| `telegram.py` | `send_to_group`, `reply` helpers.                                |
| `check.py`    | Hourly cron entry point.                                         |
| `summary.py`  | Daily cron entry point.                                          |
| `bot.py`      | Long-poll listener; runs as systemd user service.                |

**Data flow per cron run:** read `.env` once via `config`, fetch all 5
plants + weather via `solarman`, run `analytics.build_hourly_rows` (or
`build_daily_rows`), pass to `reports.build_*_report`, send via `telegram`.

The directory is intentionally flat — at this size, packaging it adds
friction without payoff.

---

## Quickstart

```bash
# clone, then:
cd solar-monitor

# 1. python venv + deps
python3 -m venv .venv
.venv/bin/pip install -U pip
.venv/bin/pip install requests python-dotenv

# 2. fill in secrets
cp .env.example .env
$EDITOR .env          # bot token, group chat id, authorized users, Solarman JWT

# 3. dry-run summary (sends one message to the group)
.venv/bin/python summary.py

# 4. install cron (hourly check, daily summary)
( crontab -l 2>/dev/null | grep -v 'agents/solar-monitor' ;
  echo "0 20 * * * cd \$HOME/agents/solar-monitor && .venv/bin/python summary.py >> logs/summary.log 2>&1" ;
  echo "0 * * * * cd \$HOME/agents/solar-monitor && .venv/bin/python check.py >> logs/check.log 2>&1"
) | crontab -

# 5. install systemd user service (long-poll bot)
mkdir -p ~/.config/systemd/user
cp solar-bot.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now solar-bot.service

# 6. (optional, recommended) keep the bot running across logout/reboot
sudo loginctl enable-linger "$USER"
```

---

## Operations

### Refreshing the Solarman JWT (every ~2 months)

The bearer token in `.env` lives ~2 months. When it expires, the cron jobs
will post `⚠ ... 401 ...` to the group. To refresh:

1. In Chrome, open `globalpro.solarmanpv.com` and sign in.
2. F12 → Network → Fetch/XHR → reload the page.
3. Right-click any request related to solarman → **Copy → Copy as cURL (bash)**.
4. From the `authorization: Bearer ...` line, copy everything after `Bearer `.
5. Replace the value of `SOLARMAN_TOKEN` in `.env`.
6. `systemctl --user restart solar-bot` (so the bot picks up the new token). asd

The cron jobs read `.env` on every invocation, so they pick up the new token
on their next scheduled run automatically.

### Looking at logs

```bash
# bot
journalctl --user -u solar-bot.service -f          # live tail
journalctl --user -u solar-bot.service -n 200      # last 200 lines

# cron
tail -f logs/check.log
tail -f logs/summary.log
```

### Restarting / reloading

```bash
systemctl --user restart solar-bot.service          # reload bot.py
crontab -e                                          # adjust schedules
```

### Updating the fleet

Add/remove plants in `plants.py`. Reports adapt automatically — no other
file needs editing for a new standalone plant. Adding to the magazia
cluster just means a new entry with `group="magazia"`.

---

## Languages

- **Telegram group** — Georgian only. Hourly and daily reports, `/s` and
  `/summary` replies, `/m` replies, `/help` are all in Georgian.
- **Direct messages** — multilingual. `/help` and `/power` reply in English.
  `/s` and `/m` still return the canonical Georgian report (it's the data
  format, not conversational text).
- **Logs and error messages on the host** — English (developer-facing).

To extend Georgian coverage to new weather codes as Solarman returns them,
add entries to `WEATHER_GE` in `locale_ge.py`.

---

## Average baselines (PVGIS)

`data/pvgis_*.json` are exports from PVGIS-SARAH3 monthly averages, both
for **1 kWp** of capacity. The agent multiplies the relevant `E_d` by each
plant's `peak_kw`. Two files cover all five plants:

- `pvgis_ground_37.json` — for 37° free-standing ground arrays
  (EMPA, naokhrebi).
- `pvgis_roof_3.json` — for low-slope rooftops (sabajo, magazia50,
  magazia30); the 0°/3° difference is treated as negligible.

To swap in a fresh export, drop a replacement JSON into `data/` keeping the
same filename. The `_load` cache in `pvgis.py` is per-process; the bot
reload will pick up the new baseline.

---

## Roadmap / known limitations

- **Hourly volume** — 7 long messages/day in the group. Easily dialed back
  to "every 2 hours" in `check.py` if the noise becomes a problem.
- **Synthetic hourly expected** is a cosine bell from 06:00 to 19:00 — not
  astronomically correct. Wide enough to cover summer; the bell normalises
  to the daily total. The Solarman weather endpoint actually returns real
  sunrise/sunset, so a future patch could replace the hardcoded window.
- **Account weather geography** — Solarman returns one weather feed per
  account; ours is configured for `regionNationId=81 / Asia/Muscat` which
  doesn't match the plants' actual location in Georgia. Operator confirmed
  this is acceptable for now; if the reported `weatherPic` codes drift
  from real conditions, we'll re-capture the cURL with a Georgia-correct
  region or wire a different weather provider.
- **Minimal persistence** — only the `/mode` choice (`data/settings.json`); every run hits the API fresh. A 5-plant call is ~1s
  total; not worth caching.

---

## File map (after Phase 5 cleanup)

```
solar-monitor/
├── README.md                 ← this file (only top-level doc)
├── .env.example
├── .gitignore
├── solar-bot.service         ← systemd unit, copy into ~/.config/systemd/user/
├── data/
│   ├── pvgis_ground_37.json
│   └── pvgis_roof_3.json
├── analytics.py              ┐
├── bot.py                    │
├── check.py                  │
├── config.py                 │  flat module layout — see Architecture
├── locale_ge.py              │
├── plants.py                 │
├── pvgis.py                  │
├── reports.py                │
├── solarman.py               │
├── summary.py                │
├── telegram.py               ┘
├── logs/                     ← gitignored, cron output
└── .venv/                    ← gitignored
```

`SOLAR_PLANTS.md`, `AVARAGE_STATISTICS.md`, `SUMMARY_FORMAT.md` were the
input specs for this rewrite; their content is now folded into the
sections above and they have been removed.
