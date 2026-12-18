"""Evaluates whether today's Shorts slot should run based on audience retention & response."""
import argparse
import datetime
import json
import os
import urllib.request
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.abspath(__file__))
METRICS_PATH = os.path.join(ROOT, "audience_metrics.json")


def fetch_recent_public_count(channel_id: str) -> int | None:
    if not channel_id:
        return None
    try:
        with urllib.request.urlopen(f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}", timeout=8) as resp:
            root = ET.fromstring(resp.read())
        return len(root.findall("{http://www.w3.org/2005/Atom}entry"))
    except Exception:
        return None


def detect_slot(utc_hour: int | None = None, profile: str = "global_wildlife") -> int:
    if utc_hour is None:
        utc_hour = datetime.datetime.now(datetime.timezone.utc).hour
    if profile == "us_americas_peak":
        return 1 if 12 <= utc_hour < 20 else (2 if (utc_hour >= 21 or utc_hour < 2) else 3)
    if profile == "india_asia_peak":
        return 1 if 8 <= utc_hour < 13 else (2 if 13 <= utc_hour < 16 else 3)
    return 1 if 11 <= utc_hour < 17 else (2 if 17 <= utc_hour < 22 else 3)


def evaluate_slot(slot: int | None = None, force: bool = False) -> tuple[bool, str]:
    if force:
        return True, "Manual dispatch / forced run."
    if not os.path.exists(METRICS_PATH):
        return True, "No audience_metrics.json found — allowing run."
    data = json.load(open(METRICS_PATH, encoding="utf-8"))
    mode = str(data.get("daily_shorts_mode", "auto")).lower()
    if slot is None:
        slot = detect_slot(profile=str(data.get("timing_profile", "global_wildlife")))
    if slot in (1, 2):
        return True, f"Baseline slot {slot}/2 enabled (min 2 Shorts/day)."
    if mode == "2":
        return False, "daily_shorts_mode is locked to 2 Shorts/day; skipping 3rd slot."
    if mode == "3":
        return True, "daily_shorts_mode is set to 3 Shorts/day; running 3rd slot."

    rules, obs = data.get("boost_rules", {}), data.get("observed_metrics", {})
    ret, eng = float(obs.get("shorts_feed_avg_view_pct", 0.0)), float(obs.get("engagement_rate_pct", 0.0))
    min_ret, min_eng = float(rules.get("min_shorts_avg_view_pct", 70.0)), float(rules.get("min_engagement_rate_pct", 4.0))
    pub_count = fetch_recent_public_count(data.get("channel_id", ""))
    pub_info = f" (public RSS entries: {pub_count})" if pub_count is not None else ""
    if ret >= min_ret and eng >= min_eng:
        return True, f"Boost slot 3 UNLOCKED: Shorts retention {ret:.2f}% >= {min_ret:.1f}% and engagement {eng:.2f}% >= {min_eng:.1f}%{pub_info}."
    return False, f"Adaptive hold at 2 Shorts/day: Shorts retention {ret:.2f}% vs {min_ret:.1f}% gate, engagement {eng:.2f}% vs {min_eng:.1f}%{pub_info}. Skipping slot 3."


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slot", type=int, default=None, choices=[1, 2, 3])
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    ok, reason = evaluate_slot(slot=args.slot, force=args.force)
    print(f"SHOULD_RUN={'true' if ok else 'false'}")
    print(f"REASON={reason}")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"should_run={'true' if ok else 'false'}\n")


if __name__ == "__main__":
    main()
