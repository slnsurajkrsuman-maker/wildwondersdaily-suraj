"""Analyzes @WildWondersDaily_Suraj live video performance by publish hour & updates timings."""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import subprocess

ROOT = os.path.dirname(os.path.abspath(__file__))
CHANNEL_ID = "UCDjUnkht0HUXCnyEJghBgpA"
CHANNEL_HANDLE = "@WildWondersDaily_Suraj"
METRICS_PATH = os.path.join(ROOT, "audience_metrics.json")
REPORT_PATH = os.path.join(ROOT, "progress_reports", "audience_timing_latest.md")
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))

TIMING_PROFILES: dict[str, dict] = {
    "global_wildlife": {
        "label": "Global Wildlife Prime (India Night + Europe Evening + US Morning/Midday)",
        "shorts_crons": ("30 14 * * *", "30 18 * * *", "0 1 * * *"),
        "shorts_desc": ("14:30 UTC (8:00 PM IST / 9:30 AM EST)", "18:30 UTC (12:00 AM IST / 1:30 PM EST)", "01:00 UTC (6:30 AM IST / 8:00 PM EST)"),
        "long_cron": "0 17 * * 2,4,6",
        "long_desc": "17:00 UTC (10:30 PM IST / 12:00 PM EST) Tue, Thu, Sat",
        "cleanup_crons": ("45 21 * * *", "15 4 * * *"),
    },
    "india_asia_peak": {
        "label": "India & South Asia Peak (Evening & Night IST)",
        "shorts_crons": ("15 12 * * *", "15 15 * * *", "15 17 * * *"),
        "shorts_desc": ("12:15 UTC (5:45 PM IST)", "15:15 UTC (8:45 PM IST)", "17:15 UTC (10:45 PM IST)"),
        "long_cron": "45 14 * * 2,4,6",
        "long_desc": "14:45 UTC (8:15 PM IST) Tue, Thu, Sat",
        "cleanup_crons": ("30 18 * * *", "45 20 * * *"),
    },
    "us_americas_peak": {
        "label": "US & Americas Prime (EST/PST)",
        "shorts_crons": ("0 16 * * *", "0 1 * * *", "30 4 * * *"),
        "shorts_desc": ("16:00 UTC (11:00 AM EST)", "01:00 UTC (8:00 PM EST)", "04:30 UTC (11:30 PM EST)"),
        "long_cron": "15 23 * * 2,4,6",
        "long_desc": "23:15 UTC (6:15 PM EST) Tue, Thu, Sat",
        "cleanup_crons": ("35 19 * * *", "40 7 * * *"),
    },
}


def classify_hour_bucket(utc_hour: int) -> str:
    if 8 <= utc_hour <= 12:
        return "india_asia_peak"
    if 13 <= utc_hour <= 19:
        return "global_wildlife"
    return "us_americas_peak"


def choose_best_profile(video_rows: list[dict], current_profile: str = "global_wildlife") -> tuple[str, str]:
    total_views = sum(v["views"] for v in video_rows)
    if len(video_rows) < 5 or total_views < 25:
        return (current_profile if current_profile in TIMING_PROFILES else "global_wildlife"), f"Keeping '{current_profile}' until >=5 videos and >=25 combined views are observed (have {len(video_rows)} videos, {total_views} views)."
    bucket_scores: dict[str, list[float]] = {k: [] for k in TIMING_PROFILES}
    for v in video_rows:
        bucket_scores[classify_hour_bucket(v["utc_hour"])].append(float(v["views"]) * (1.0 + v["engagement_pct"] / 100.0))
    best_bucket, best_avg = current_profile, -1.0
    for bucket, scores in bucket_scores.items():
        if scores and (sum(scores) / len(scores)) > best_avg:
            best_avg, best_bucket = sum(scores) / len(scores), bucket
    return best_bucket, f"Selected '{best_bucket}' based on highest average weighted performance score ({best_avg:.2f})."


def fetch_youtube_performance(token_file: str = "yt_token.json") -> tuple[dict, list[dict], str | None]:
    try:
        from googleapiclient.discovery import build
        import upload_youtube as uy
        yt = build("youtube", "v3", credentials=uy.get_credentials(token_file=os.path.join(ROOT, token_file)), cache_discovery=False)
        items = yt.channels().list(part="statistics,contentDetails", id=CHANNEL_ID).execute().get("items", [])
        if not items:
            return {}, [], f"Channel {CHANNEL_ID} not returned."
        ch = items[0]
        st = ch.get("statistics", {})
        summary = {"subscribers": int(st.get("subscriberCount", 0)), "lifetime_views": int(st.get("viewCount", 0)), "video_count": int(st.get("videoCount", 0))}
        uploads_pl = ch.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
        if not uploads_pl:
            return summary, [], None
        vid_ids = [it["contentDetails"]["videoId"] for it in yt.playlistItems().list(part="contentDetails", playlistId=uploads_pl, maxResults=25).execute().get("items", []) if "contentDetails" in it]
        if not vid_ids:
            return summary, [], None
        rows = []
        for v in yt.videos().list(part="snippet,statistics,contentDetails", id=",".join(vid_ids)).execute().get("items", []):
            snip, vst = v.get("snippet", {}), v.get("statistics", {})
            pub_dt = datetime.datetime.fromisoformat((snip.get("publishedAt") or "").replace("Z", "+00:00"))
            views, likes, comments = int(vst.get("viewCount", 0)), int(vst.get("likeCount", 0)), int(vst.get("commentCount", 0))
            rows.append({"video_id": v["id"], "title": snip.get("title", ""), "utc_hour": pub_dt.hour, "ist_time": pub_dt.astimezone(IST).strftime("%Y-%m-%d %H:%M IST"), "views": views, "likes": likes, "engagement_pct": round(((likes + comments) / views * 100.0) if views > 0 else 0.0, 2)})
        return summary, rows, None
    except Exception as exc:
        return {}, [], f"YouTube performance fetch skipped/unavailable: {type(exc).__name__}: {exc}"


def update_workflow_crons(profile_name: str) -> list[str]:
    profile = TIMING_PROFILES[profile_name]
    changed = []
    for rel, new_block in [
        (".github/workflows/daily_shorts.yml", f"  schedule:\n    # Profile: {profile['label']}\n    # Slot 1: {profile['shorts_desc'][0]}\n    - cron: '{profile['shorts_crons'][0]}'\n    # Slot 2: {profile['shorts_desc'][1]}\n    - cron: '{profile['shorts_crons'][1]}'\n    # Slot 3: {profile['shorts_desc'][2]}\n    - cron: '{profile['shorts_crons'][2]}'\n"),
        (".github/workflows/alternate_long.yml", f"  schedule:\n    # {profile['long_desc']}\n    - cron: '{profile['long_cron']}'\n"),
        (".github/workflows/cleanup_published_storage.yml", f"  schedule:\n    - cron: '{profile['cleanup_crons'][0]}'\n    - cron: '{profile['cleanup_crons'][1]}'\n"),
    ]:
        p = os.path.join(ROOT, rel)
        if os.path.exists(p):
            txt = open(p, encoding="utf-8").read()
            updated = re.sub(r"  schedule:\n(?:    #.*\n|    - cron: .*\n)+", new_block, txt, count=1)
            if updated != txt:
                open(p, "w", encoding="utf-8", newline="\n").write(updated)
                changed.append(rel)
    return changed


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply-workflows", action="store_true")
    ap.add_argument("--force-profile", choices=tuple(TIMING_PROFILES.keys()), default=None)
    ap.add_argument("--push", action="store_true")
    args = ap.parse_args()
    metrics = json.load(open(METRICS_PATH, encoding="utf-8"))
    summary, rows, api_note = fetch_youtube_performance()
    chosen_profile, reason = (args.force_profile, f"Forced '{args.force_profile}'.") if args.force_profile else choose_best_profile(rows, current_profile=metrics.get("timing_profile", "global_wildlife"))
    now_ist = datetime.datetime.now(IST)
    metrics["last_checked"] = now_ist.strftime("%Y-%m-%d")
    metrics["timing_profile"] = chosen_profile
    metrics["decision_note"] = f"{TIMING_PROFILES[chosen_profile]['label']} — {reason}"
    if summary:
        metrics.setdefault("observed_metrics", {}).update({"subscribers": summary["subscribers"], "lifetime_views": summary["lifetime_views"]})
    json.dump(metrics, open(METRICS_PATH, "w", encoding="utf-8", newline="\n"), indent=2)
    changed_files = update_workflow_crons(chosen_profile) if (args.apply_workflows or args.force_profile) else []
    os.makedirs(os.path.dirname(REPORT_PATH), exist_ok=True)
    md = f"# `{CHANNEL_HANDLE}` Audience Timing Report\n- **Checked:** {now_ist.strftime('%Y-%m-%d %H:%M IST')}\n- **Profile:** `{chosen_profile}`\n- **Decision:** {reason}\n- **Updated:** `{', '.join(changed_files) or 'none'}`\n"
    if api_note:
        md += f"- **API Note:** {api_note}\n"
    open(REPORT_PATH, "w", encoding="utf-8", newline="\n").write(md)
    print(md)
    if args.push and changed_files:
        subprocess.run(["git", "add", "audience_metrics.json", *changed_files], cwd=ROOT, check=True)
        if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode != 0:
            subprocess.run(["git", "commit", "-m", f"chore: optimize @WildWondersDaily_Suraj schedule ({chosen_profile})"], cwd=ROOT, check=True)
            subprocess.run(["git", "push", "origin", "main"], cwd=ROOT, check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
