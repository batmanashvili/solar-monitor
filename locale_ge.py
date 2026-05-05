"""Georgian-language strings + Solarman→Georgian weather translation.

Group-chat reports use these strings exclusively. The DM-side bot
replies (different audience, conversational) can still use English.
"""
from __future__ import annotations

# Status labels (severity ascending: offline → high). The numeric value is
# used to pick the worst status when we aggregate magazia30+50.
STATUS_OFFLINE = "გათიშული"
STATUS_PARTIAL = "ნაწილობრივი"
STATUS_NORMAL = "მუშაობს"
STATUS_HIGH = "მაღალი"

SEVERITY: dict[str, int] = {
    STATUS_OFFLINE: 0,
    STATUS_PARTIAL: 1,
    STATUS_NORMAL: 2,
    STATUS_HIGH: 3,
}

STATUS_EMOJI: dict[str, str] = {
    STATUS_OFFLINE: "⛔",
    STATUS_PARTIAL: "⚠️",
    STATUS_NORMAL: "✅",
    STATUS_HIGH: "🌟",
}

# Solarman weatherPic codes seen so far: sunny, cloudy. Others mapped on
# best guess; edit freely as new codes appear.
WEATHER_GE: dict[str, str] = {
    "sunny":          "მზიანი",
    "clear":          "მზიანი",
    "partly_cloudy":  "ნაწილობრივ ღრუბლიანი",
    "cloudy":         "ღრუბლიანი",
    "overcast":       "მოღრუბლული",
    "rainy":          "წვიმიანი",
    "rain":           "წვიმიანი",
    "drizzle":        "ჟინჟღვლა",
    "thunderstorm":   "ჭექა-ქუხილი",
    "snow":           "თოვლიანი",
    "snowy":          "თოვლიანი",
    "fog":            "ნისლიანი",
    "foggy":          "ნისლიანი",
    "windy":          "ქარიანი",
}

UNKNOWN_WEATHER = "უცნობი ამინდი"


def weather_to_georgian(code: str | None) -> str:
    if not code:
        return UNKNOWN_WEATHER
    return WEATHER_GE.get(code.lower(), UNKNOWN_WEATHER)


# --- Number formatters for report bodies ---------------------------------

def fmt_kw(value: float | None) -> str:
    return "—" if value is None else f"{value:.1f} kW"


def fmt_kwh(value: float | None) -> str:
    return "—" if value is None else f"{value:.1f} kWh"


def fmt_diff(actual: float, expected: float, unit: str) -> str:
    """e.g. '25.4 kW მოსალოდნელზე მაღალი' or '50.2 kWh მოსალოდნელზე დაბალი'."""
    diff = actual - expected
    direction = "მოსალოდნელზე მაღალი" if diff >= 0 else "მოსალოდნელზე დაბალი"
    return f"{abs(diff):.1f} {unit} {direction}"


def fmt_percent_vs_avg(actual: float, expected: float) -> str:
    """e.g. 'საშუალოზე 12% მაღალი' / 'საშუალოზე 8% დაბალი' / 'საშუალოს დონეზე'."""
    if expected <= 0:
        return ""
    pct = (actual - expected) / expected * 100.0
    if abs(pct) < 1.0:
        return "საშუალოს დონეზე"
    if pct >= 0:
        return f"საშუალოზე {pct:.0f}% მაღალი"
    return f"საშუალოზე {abs(pct):.0f}% დაბალი"
