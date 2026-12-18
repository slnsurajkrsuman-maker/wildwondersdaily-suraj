"""Channel progress reporter and failure alarm monitor for @WildWondersDaily_Suraj."""
import argparse
import datetime
import json
import os
import subprocess
import urllib.request
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.abspath(__file__))
DEFAULT_REPO = os.environ.get("GITHUB_REPOSITORY", "slnsurajkrsuman-maker/wildwondersdaily-suraj")
CHANNEL_ID = "UCDjUnkht0HUXCnyEJghBgpA"
CHANNEL_HANDLE = "@WildWondersDaily_Suraj"
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))


def ist_now() -> datetime.datetime:
    return datetime.datetime.now(IST)


def _http_json(url: str, token: str | None = None, method: str = "GET", payload: dict | None = None):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "wildwonders-monitor/1.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    if data is not None:
        headers["Content-Type"] = "application/json"
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers, method=method), timeout=12) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw.strip() else {}


def fetch_github_status(repo: str, token: str | None) -> tuple[list[dict], list[dict], str | None]:
    if token:
        try:
            runs = _http_json(f"https://api.github.com/repos/{repo}/actions/runs?per_page=15", token).get("workflow_runs", [])
            issues = [i for i in _http_json(f"https://api.github.com/repos/{repo}/issues?state=open&per_page=15", token) if "pull_request" not in i]
            return runs, issues, None
        except Exception as exc:
            return [], [], f"GitHub REST API check failed: {exc}"
    try:
        runs_raw = subprocess.check_output(["gh", "run", "list", "--repo", repo, "--limit", "15", "--json", "databaseId,workflowName,status,conclusion,createdAt,url,event"], text=True, timeout=15)
        issues_raw = subprocess.check_output(["gh", "issue", "list", "--repo", repo, "--state", "open", "--limit", "15", "--json", "number,title,url,createdAt"], text=True, timeout=15)
        runs = [{"id": r.get("databaseId"), "name": r.get("workflowName"), "status": r.get("status"), "conclusion": r.get("conclusion"), "created_at": r.get("createdAt"), "html_url": r.get("url"), "event": r.get("event")} for r in json.loads(runs_raw)]
        issues = [{"number": i.get("number"), "title": i.get("title"), "html_url": i.get("url"), "created_at": i.get("createdAt")} for i in json.loads(issues_raw)]
        return runs, issues, None
    except Exception as exc:
        return [], [], f"Local gh CLI check unavailable: {exc}"


def fetch_youtube_rss(channel_id: str) -> tuple[list[dict], str | None]:
    try:
        with urllib.request.urlopen(f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}", timeout=10) as resp:
            root = ET.fromstring(resp.read())
        ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
        entries = []
        for entry in root.findall("a:entry", ns)[:8]:
            vid_el, title_el, pub_el = entry.find("yt:videoId", ns), entry.find("a:title", ns), entry.find("a:published", ns)
            entries.append({"video_id": vid_el.text if vid_el is not None else "", "title": title_el.text if title_el is not None else "", "published": pub_el.text if pub_el is not None else ""})
        return entries, None
    except Exception as exc:
        return [], f"YouTube RSS fetch error: {exc}"


def inspect_local_queues() -> dict:
    def _load(name: str, default):
        p = os.path.join(ROOT, name)
        return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else default

    cb, cs = _load("cloud_topics_bank.json", []), _load("cloud_topics_state.json", {"done_ids": []})
    lb, ls = _load("long_topics_bank.json", []), _load("long_topics_state.json", {"done_ids": []})
    metrics, registry = _load("audience_metrics.json", {}), _load("published_registry.json", {"records": []})
    done_s, done_l = set(cs.get("done_ids", [])), set(ls.get("done_ids", []))
    for rec in registry.get("records", []):
        if rec.get("topic_id"):
            (done_l if rec.get("mode") == "long" else done_s).add(rec["topic_id"])
    rem_s = [t for t in cb if t.get("id") not in done_s]
    rem_l = [t for t in lb if t.get("id") not in done_l]
    obs, rules = metrics.get("observed_metrics", {}), metrics.get("boost_rules", {})
    ret, eng = float(obs.get("shorts_feed_avg_view_pct", 0.0)), float(obs.get("engagement_rate_pct", 0.0))
    gate_ret = float(rules.get("min_shorts_avg_view_pct", 70.0))
    mode = "3/day BOOST" if (ret >= gate_ret and eng >= float(rules.get("min_engagement_rate_pct", 4.0))) else "2/day HOLD"
    return {"shorts_remaining": len(rem_s), "longs_remaining": len(rem_l), "next_short_id": rem_s[0]["id"] if rem_s else None, "next_long_id": rem_l[0]["id"] if rem_l else None, "shorts_retention_pct": ret, "gate_retention_pct": gate_ret, "engagement_rate_pct": eng, "adaptive_mode": mode, "registry_count": len(registry.get("records", []))}


def evaluate_health(runs: list[dict], issues: list[dict], queues: dict, gh_err: str | None) -> tuple[str, list[str], list[str]]:
    alarms, warnings = [], ([gh_err] if gh_err else [])
    latest_by_wf = {}
    for r in runs:
        latest_by_wf.setdefault(r.get("name", "unknown"), r)
    for wf, latest in latest_by_wf.items():
        if latest.get("status") == "completed" and latest.get("conclusion") not in ("success", "skipped", None):
            alarms.append(f"Latest workflow **{wf}** ended with `{latest.get('conclusion')}` (run {latest.get('id')}).")
    for iss in issues:
        if "FAILURE ALERT" in iss.get("title", "") or "FAILED" in iss.get("title", "").upper():
            alarms.append(f"Open GitHub failure issue #{iss.get('number')}: {iss.get('title')}")
    if queues["shorts_remaining"] <= 3:
        alarms.append(f"Shorts queue critically low: only {queues['shorts_remaining']} topics left!")
    if queues["longs_remaining"] <= 1:
        warnings.append(f"Long video queue low: only {queues['longs_remaining']} topics left.")
    return ("ALARM" if alarms else ("WARN" if warnings else "OK")), alarms, warnings


def build_report_markdown(now_ist, status, alarms, warnings, runs, rss_entries, queues) -> str:
    today_ist = now_ist.date()
    completed_today = sum(
        1 for r in runs
        if r.get("status") == "completed" and r.get("conclusion") == "success"
        and ("Shorts" in (r.get("name") or "") or "Long" in (r.get("name") or ""))
        and r.get("created_at") and datetime.datetime.fromisoformat(r["created_at"].replace("Z", "+00:00")).astimezone(IST).date() == today_ist
    )
    lines = [
        f"# `{CHANNEL_HANDLE}` Daily Progress & Alarm Report",
        f"- **Checked:** {now_ist.strftime('%Y-%m-%d %H:%M IST')}",
        f"- **Overall Status:** **{status}**",
        f"- **Adaptive Shorts Mode:** `{queues['adaptive_mode']}` (Shorts retention `{queues['shorts_retention_pct']:.2f}%` vs `{queues['gate_retention_pct']:.1f}%` gate, engagement `{queues['engagement_rate_pct']:.2f}%`)",
        f"- **Completed Today (IST):** `{completed_today}` upload workflow runs",
        f"- **Queue Depth:** `{queues['shorts_remaining']}` Shorts left (next: `{queues['next_short_id']}`) | `{queues['longs_remaining']}` Longs left (next: `{queues['next_long_id']}`) | `{queues['registry_count']}` verified uploads in `published_registry.json`",
        "", "## Alarms & Warnings",
    ]
    if not alarms and not warnings:
        lines.append("- No workflow failures or critical alarms detected.")
    lines.extend([f"- **ALARM:** {a}" for a in alarms] + [f"- **Warning:** {w}" for w in warnings] + ["", "## Recent Workflow Runs"])
    lines.extend([f"- `{r.get('name')}` — status=`{r.get('status')}`, conclusion=`{r.get('conclusion')}`, at=`{r.get('created_at')}`" for r in runs[:8]] or ["- No workflow runs available."])
    lines.extend(["", "## Latest Public YouTube Feed Entries"])
    lines.extend([f"- `{ent['video_id']}` — {ent['title']} ({ent['published']})" for ent in rss_entries[:5]] or ["- No public RSS feed entries fetched."])
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default="cloud-report", choices=["cloud-report", "local-alarm"])
    ap.add_argument("--repo", default=DEFAULT_REPO)
    args = ap.parse_args()
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    runs, issues, gh_err = fetch_github_status(args.repo, token)
    rss_entries, rss_err = fetch_youtube_rss(CHANNEL_ID)
    queues = inspect_local_queues()
    status, alarms, warnings = evaluate_health(runs, issues, queues, gh_err)
    if rss_err:
        warnings.append(rss_err)
    now = ist_now()
    report_md = build_report_markdown(now, status, alarms, warnings, runs, rss_entries, queues)
    reports_dir = os.path.join(ROOT, "progress_reports")
    os.makedirs(reports_dir, exist_ok=True)
    for fn in (f"{now.strftime('%Y-%m-%d')}.md", "latest_status.md"):
        open(os.path.join(reports_dir, fn), "w", encoding="utf-8").write(report_md)
    if args.mode == "cloud-report" and status == "ALARM" and token:
        title = f"[FAILURE ALERT] WildWondersDaily Monitor {now.strftime('%Y-%m-%d')}"
        try:
            existing = _http_json(f"https://api.github.com/repos/{args.repo}/issues?state=open&per_page=20", token)
            if not any(i.get("title") == title for i in existing):
                _http_json(f"https://api.github.com/repos/{args.repo}/issues", token, method="POST", payload={"title": title, "body": report_md})
        except Exception as exc:
            print(f"Warning: could not open GitHub alert issue: {exc}")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"alarm_status={status}\n")
    print(report_md)
    if args.mode == "local-alarm" and status == "ALARM":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
