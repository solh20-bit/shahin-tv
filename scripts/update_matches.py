#!/usr/bin/env python3
"""Auto-updates matches.json with today's football schedule (Cairo time)
and merges any authorized/custom HLS links defined in custom_links.json.
"""

from __future__ import annotations

import datetime as dt
import json
import pathlib
import urllib.request
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent.parent
CUSTOM_LINKS_PATH = ROOT / "custom_links.json"
OUTPUT_PATH = ROOT / "matches.json"

CAIRO_TZ = ZoneInfo("Africa/Cairo")

LEAGUES = [
    ("eng.1", "الدوري الإنجليزي"),
    ("esp.1", "الدوري الإسباني"),
    ("uefa.champions", "دوري أبطال أوروبا"),
    ("ita.1", "الدوري الإيطالي"),
    ("egy.1", "الدوري المصري"),
    ("ksa.1", "الدوري السعودي"),
]

HEADERS = {
    "User-Agent": "ShahinTV-ScheduleBot/1.0 (+https://github.com/solh20-bit/shahin-tv)"
}


def load_custom_links() -> dict:
    if CUSTOM_LINKS_PATH.exists():
        try:
            return json.loads(CUSTOM_LINKS_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"match_links": {}, "channels": []}


def fetch_league_events(slug: str, league_ar: str, date_str: str) -> list[dict]:
    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard?dates={date_str}"
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    results = []
    for ev in data.get("events", []):
        comps = ev.get("competitions", [])
        if not comps:
            continue
        comp = comps[0]
        competitors = comp.get("competitors", [])
        if len(competitors) < 2:
            continue

        home = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0])
        away = next((c for c in competitors if c.get("homeAway") == "away"), competitors[1])

        home_name = home.get("team", {}).get("shortDisplayName") or home.get("team", {}).get("displayName", "")
        away_name = away.get("team", {}).get("shortDisplayName") or away.get("team", {}).get("displayName", "")
        home_score = home.get("score", "0")
        away_score = away.get("score", "0")

        state = ev.get("status", {}).get("type", {}).get("state", "pre")
        if state == "in":
            status = "live"
            score = f"{home_score} - {away_score}"
        elif state == "post":
            status = "finished"
            score = f"{home_score} - {away_score}"
        else:
            status = "upcoming"
            score = "vs"

        iso_date = ev.get("date", "")
        time_cairo = "--:--"
        if iso_date:
            try:
                parsed = dt.datetime.fromisoformat(iso_date.replace("Z", "+00:00"))
                time_cairo = parsed.astimezone(CAIRO_TZ).strftime("%H:%M")
            except Exception:
                pass

        broadcasts = comp.get("broadcasts", [])
        channel_name = "القناة الناقلة الرسمية"
        if broadcasts and broadcasts[0].get("names"):
            channel_name = " / ".join(broadcasts[0]["names"][:2])

        results.append(
            {
                "id": str(ev.get("id", f"{slug}_{home_name}_{away_name}")),
                "league": league_ar,
                "home_team": home_name,
                "away_team": away_name,
                "score": score,
                "time_cairo": time_cairo,
                "status": status,
                "channel": channel_name,
                "links": [],
            }
        )
    return results


def merge_links(matches: list[dict], custom_data: dict) -> None:
    rules = custom_data.get("match_links", {})
    for m in matches:
        haystack = f"{m['home_team']} {m['away_team']} {m['league']}".lower()
        for key, links in rules.items():
            if key.lower() in haystack and isinstance(links, list):
                m["links"].extend(links)


def main() -> None:
    now_cairo = dt.datetime.now(CAIRO_TZ)
    date_str = now_cairo.strftime("%Y%m%d")
    custom_data = load_custom_links()

    all_matches: list[dict] = []
    for slug, league_ar in LEAGUES:
        try:
            all_matches.extend(fetch_league_events(slug, league_ar, date_str))
        except Exception as exc:
            print(f"[warn] failed {slug}: {exc}")

    order = {"live": 0, "upcoming": 1, "finished": 2}
    all_matches.sort(key=lambda x: (order.get(x["status"], 9), x["time_cairo"]))

    merge_links(all_matches, custom_data)

    payload = {
        "updated_at_cairo": now_cairo.strftime("%Y-%m-%d %H:%M"),
        "matches": all_matches,
        "channels": custom_data.get("channels", []),
    }
    OUTPUT_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {len(all_matches)} matches to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
