# solar-monitor

Hourly low-output alerts and an end-of-day total for the Solarman Business
dashboard, delivered over Telegram.

## How it works

We do not drive a browser — Solarman's anti-bot rejects every flavor of
Playwright we tried. Instead, we replay the dashboard's own XHR calls
directly with `requests`, using a JWT bearer token captured once from
DevTools. Both the realtime check and the daily total come from a single
endpoint:

```
GET /maintain-s/history/power/{plantId}/record?year=Y&month=M&day=D
Authorization: Bearer <token>
```

`statistics.generationValue` is today's total kWh; `records[]` is an array
of hourly readings — the last one with `generationPower != null` is the
most recent live power.

## Layout

```
solar-monitor/
├── lib.py        # env, telegram, fetch_day_record
├── check.py      # hourly threshold check
├── summary.py    # 21:00 daily total
├── logs/         # cron output
└── .venv/        # Python venv (playwright unused now, just requests + dotenv)
```

## Env vars (in `~/.env`)

```
TELEGRAM_BOT_TOKEN=...
TELEGRAM_CHAT_ID=...
SOLARMAN_BASE_URL=https://globalpro.solarmanpv.com
SOLARMAN_PLANT_ID=65773310
SOLARMAN_TOKEN=<JWT bearer>
```

## Refreshing the bearer token (once every ~2 months)

The JWT lifetime is roughly two months (see the `exp` field). When the
cron jobs start sending `⚠ Solar monitor: ... 401 ...`:

1. Open `globalpro.solarmanpv.com` in Chrome, sign in.
2. F12 → Network → Fetch/XHR → reload.
3. Right-click any `/maintain-s/...` request → Copy → Copy as cURL (bash).
4. From the `authorization: Bearer ...` line, copy the token (everything
   after `Bearer `).
5. Replace the value of `SOLARMAN_TOKEN` in `~/.env`.

That's the entire maintenance loop — no browser automation, no app keys,
no emails to support.

## Running

```bash
.venv/bin/python check.py     # hourly threshold check
.venv/bin/python summary.py   # daily total
```

## Cron entries

```
# hourly low-output check, daylight only (script also enforces window)
0 * * * * cd $HOME/agents/solar-monitor && .venv/bin/python check.py >> logs/check.log 2>&1
# daily summary at 21:00
0 21 * * * cd $HOME/agents/solar-monitor && .venv/bin/python summary.py >> logs/summary.log 2>&1
```
