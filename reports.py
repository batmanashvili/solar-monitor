"""Build Georgian-language Telegram messages: hourly, daily, magazia alert."""
from __future__ import annotations

from datetime import datetime

from analytics import (
    LOW_POWER_ALERT_KW,
    FleetTotals,
    LowPowerAlert,
    PlantDaily,
    PlantHourly,
    PlantMonthly,
    aggregate_magazia_daily,
    aggregate_magazia_hourly,
    aggregate_magazia_monthly,
    fleet_totals,
)
from locale_ge import (
    STATUS_EMOJI,
    fmt_diff,
    fmt_kw,
    fmt_kwh,
    fmt_percent_vs_avg,
    weather_to_georgian,
)

GEORGIAN_MONTHS = (
    "იანვარი", "თებერვალი", "მარტი", "აპრილი", "მაისი", "ივნისი",
    "ივლისი", "აგვისტო", "სექტემბერი", "ოქტომბერი", "ნოემბერი", "დეკემბერი",
)


def fmt_date_ge(when: datetime) -> str:
    return f"{when.day} {GEORGIAN_MONTHS[when.month - 1]}"


# Long values (ones with a parenthetical diff, e.g. "13.0 kW (3.0 kW ...)")
# get their own indented line below the bold label instead of trailing it,
# so the wrapped continuation is never confused with the next label.
_INDENT = "  "


def _field(label: str, value: str) -> str:
    if "(" in value:
        return f"<b>{label}:</b>\n{_INDENT}{value}"
    return f"<b>{label}:</b> {value}"


# --- Per-plant blocks ----------------------------------------------------

def _block_hourly(row: PlantHourly, weather_ge: str) -> str:
    em = STATUS_EMOJI[row.status]
    if row.current_kw is not None and row.expected_kw > 0:
        gen = fmt_kw(row.current_kw)
        avg = f"{fmt_kw(row.expected_kw)} ({fmt_diff(row.current_kw, row.expected_kw, 'kW')})"
    elif row.current_kw is not None:
        gen = fmt_kw(row.current_kw)
        avg = fmt_kw(row.expected_kw)
    else:
        gen = "—"
        avg = fmt_kw(row.expected_kw) if row.expected_kw > 0 else "—"
    name_val = f'"{row.plant.name}" {em}'
    status_val = f'"{row.status}"'
    return "\n".join((
        _field("სახელი", name_val),
        _field("სტატუსი", status_val),
        _field("გამოიმუშავა", gen),
        _field("მოსალოდნელი გამომუშავება", avg),
        _field("ამინდი", weather_ge),
    ))


def _block_daily(row: PlantDaily, weather_ge: str) -> str:
    em = STATUS_EMOJI[row.status]
    if row.actual_kwh is not None and row.expected_kwh > 0:
        gen = fmt_kwh(row.actual_kwh)
        avg = f"{fmt_kwh(row.expected_kwh)} ({fmt_diff(row.actual_kwh, row.expected_kwh, 'kWh')})"
    elif row.actual_kwh is not None:
        gen = fmt_kwh(row.actual_kwh)
        avg = fmt_kwh(row.expected_kwh)
    else:
        gen = "—"
        avg = fmt_kwh(row.expected_kwh) if row.expected_kwh > 0 else "—"
    name_val = f'"{row.plant.name}" {em}'
    status_val = f'"{row.status}"'
    return "\n".join((
        _field("სახელი", name_val),
        _field("სტატუსი", status_val),
        _field("გამოიმუშავა", gen),
        _field("მოსალოდნელი გამომუშავება", avg),
        _field("ამინდი", weather_ge),
    ))


def _block_monthly(row: PlantMonthly) -> str:
    em = STATUS_EMOJI[row.status]
    if row.actual_kwh is not None and row.expected_kwh > 0:
        gen = fmt_kwh(row.actual_kwh)
        avg = f"{fmt_kwh(row.expected_kwh)} ({fmt_diff(row.actual_kwh, row.expected_kwh, 'kWh')})"
    elif row.actual_kwh is not None:
        gen = fmt_kwh(row.actual_kwh)
        avg = fmt_kwh(row.expected_kwh) if row.expected_kwh > 0 else "—"
    else:
        gen = "—"
        avg = fmt_kwh(row.expected_kwh) if row.expected_kwh > 0 else "—"
    name_val = f'"{row.plant.name}" {em}'
    status_val = f'"{row.status}"'
    return "\n".join((
        _field("სახელი", name_val),
        _field("სტატუსი", status_val),
        _field("გამოიმუშავა", gen),
        _field("მოსალოდნელი გამომუშავება", avg),
    ))


# --- Top-level builders --------------------------------------------------

def build_hourly_report(
    when: datetime,
    hourly_rows: list[PlantHourly],
    weather_code: str | None,
) -> str:
    """Header + 3 standalone plants + combined magazia."""
    weather_ge = weather_to_georgian(weather_code)
    standalone = [r for r in hourly_rows if r.plant.group is None]
    magazia = aggregate_magazia_hourly(hourly_rows)
    header = f"🕐 {when:%H:%M} — {fmt_date_ge(when)}"
    blocks = [_block_hourly(r, weather_ge) for r in standalone]
    blocks.append(_block_hourly(magazia, weather_ge))
    return header + "\n\n" + "\n\n".join(blocks)


def build_daily_report(
    when: datetime,
    daily_rows: list[PlantDaily],
    weather_code: str | None,
) -> str:
    """Header + 3 standalone + combined magazia + fleet footer."""
    weather_ge = weather_to_georgian(weather_code)
    standalone = [r for r in daily_rows if r.plant.group is None]
    magazia = aggregate_magazia_daily(daily_rows)
    fleet = fleet_totals(daily_rows)
    header = f"☀ დღიური ანგარიში — {fmt_date_ge(when)}"
    blocks = [_block_daily(r, weather_ge) for r in standalone]
    blocks.append(_block_daily(magazia, weather_ge))
    footer = (
        f"<b>სულ ყველა სადგურიდან: {fmt_kwh(fleet.actual_kwh)}</b>\n"
        f"მოლოდინი: {fmt_kwh(fleet.expected_kwh)}\n"
        f"შეფასება: {fmt_percent_vs_avg(fleet.actual_kwh, fleet.expected_kwh)}"
    )
    return header + "\n\n" + "\n\n".join(blocks) + "\n\n" + footer


def build_monthly_report(when: datetime, monthly_rows: list[PlantMonthly]) -> str:
    """Header + 3 standalone + combined magazia + fleet footer, month-to-date."""
    standalone = [r for r in monthly_rows if r.plant.group is None]
    magazia = aggregate_magazia_monthly(monthly_rows)
    fleet = fleet_totals(monthly_rows)
    header = f"📅 თვიური ანგარიში — {GEORGIAN_MONTHS[when.month - 1]} {when.year}"
    blocks = [_block_monthly(r) for r in standalone]
    blocks.append(_block_monthly(magazia))
    footer = (
        f"<b>სულ ყველა სადგურიდან: {fmt_kwh(fleet.actual_kwh)}</b>\n"
        f"მოლოდინი: {fmt_kwh(fleet.expected_kwh)}\n"
        f"შეფასება: {fmt_percent_vs_avg(fleet.actual_kwh, fleet.expected_kwh)}"
    )
    return header + "\n\n" + "\n\n".join(blocks) + "\n\n" + footer


def build_low_power_alert(alert: LowPowerAlert, when: datetime) -> str:
    parts = [
        "⚠ <b>დაბალი გამომუშავება</b>",
        f"{when:%H:%M} — {fmt_date_ge(when)}",
        "",
    ]
    for row in alert.offenders:
        kw = fmt_kw(row.current_kw) if row.current_kw is not None else "—"
        parts.append(f"⛔ {row.plant.name}: {kw} (ზღვარი {LOW_POWER_ALERT_KW:.0f} kW)")
    return "\n".join(parts)
