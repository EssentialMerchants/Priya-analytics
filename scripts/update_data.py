#!/usr/bin/env python3
"""Fetch Priya's channel figures from Naive and update data.json.

Runs from GitHub Actions (see .github/workflows/update-data.yml).
Needs the secret NAIVE_API_KEY. Uses only the Python standard library.

What it writes for the current week (Monday start, UK time) and, on Mondays,
also finalises the previous week:
  week_start, videos, spend_usd, tt_views, yt_views, tt_followers, yt_subs,
  hold_3s_pct, avg_watch_pct
Revenue is never touched: Theo keeps that in his browser.
A field is only written when Naive actually returned it (never guessed).
"""
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from zoneinfo import ZoneInfo

API = os.environ.get("NAIVE_API_BASE", "https://api.vetta.sh/v1").rstrip("/")
KEY = os.environ.get("NAIVE_API_KEY", "")
WORKSPACE = "org_n9ssw34s6w84j4zp8de2bg1611"   # Essential Creations Media
IDENTITY = "idn_jvywp3pj8q9hz2tx3x0brf4mjk"    # Priya's channel identity
UK = ZoneInfo("Europe/London")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data.json")
DEBUG = os.path.join(ROOT, "_debug", "last_run.json")

log = {"started_at": dt.datetime.now(dt.timezone.utc).isoformat(), "calls": [], "notes": []}


def call(method, path, params=None, body=None):
    """One API call. Returns parsed JSON or None. Never logs the key."""
    params = dict(params or {})
    params.setdefault("workspace", WORKSPACE)
    url = f"{API}{path}?{urllib.parse.urlencode(params)}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {KEY}")
    req.add_header("Accept", "application/json")
    req.add_header("Naive-Workspace", WORKSPACE)
    if data is not None:
        req.add_header("Content-Type", "application/json")
        req.add_header("Idempotency-Key", str(uuid.uuid4()))
    entry = {"method": method, "path": path, "params": {k: v for k, v in params.items()}}
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            out = json.loads(r.read().decode() or "null")
            entry["status"] = r.status
            log["calls"].append(entry)
            return out
    except urllib.error.HTTPError as e:
        entry["status"] = e.code
        entry["error"] = e.read().decode(errors="replace")[:300]
    except Exception as e:  # network etc.
        entry["status"] = None
        entry["error"] = str(e)[:300]
    log["calls"].append(entry)
    return None


def first(*attempts):
    """Try (method, path, params) attempts in order; return the first JSON that came back."""
    for method, path, params in attempts:
        out = call(method, path, params)
        if out is not None:
            return out
    return None


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def find(obj, *names):
    """Find the first numeric value for any of the given keys, searching nested dicts."""
    if isinstance(obj, dict):
        for n in names:
            if n in obj and num(obj[n]) is not None:
                return num(obj[n])
        for v in obj.values():
            r = find(v, *names)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = find(v, *names)
            if r is not None:
                return r
    return None


def spend_between(start_utc, end_utc):
    """Spend in USD for this workspace between two UTC datetimes."""
    q = {"from": start_utc.isoformat().replace("+00:00", "Z"), "to": end_utc.isoformat().replace("+00:00", "Z")}
    out = first(("GET", "/credits/spend/workspaces", q), ("GET", "/credits/spend_by_workspace", q),
                ("GET", "/credits/spend", q))
    if out is None:
        return None
    rows = out.get("data") if isinstance(out, dict) else None
    if isinstance(rows, list):
        for row in rows:
            if row.get("id") == WORKSPACE or row.get("org_id") == WORKSPACE:
                v = num(row.get("spent_micro_usd"))
                return None if v is None else round(v / 1e6, 2)
    v = find(out, "spent_micro_usd", "spend_micro_usd", "total_micro_usd")
    return None if v is None else round(v / 1e6, 2)


def social():
    """Followers and views per platform, plus retention if offered."""
    res = {}
    accounts = first(("GET", f"/identities/{IDENTITY}/social/accounts", {}),
                     ("GET", f"/identities/{IDENTITY}/social", {}))
    acc_list = []
    if isinstance(accounts, dict):
        acc_list = accounts.get("data") or accounts.get("accounts") or []
    for acc in acc_list:
        plat = (acc.get("platform") or "").lower()
        aid = acc.get("id")
        if not aid or plat not in ("tiktok", "youtube"):
            continue
        a = first(("GET", f"/identities/{IDENTITY}/social/accounts/{aid}/analytics", {"days": 7}))
        if a is None:
            log["notes"].append(f"No analytics returned for {plat}")
            continue
        followers = find(a, "followers", "followers_count", "subscribers", "subscriber_count")
        views = find(a, "views_7d", "views", "video_views", "view_count")
        hold = find(a, "hold_3s_pct", "three_second_hold_pct", "retention_3s")
        watch = find(a, "avg_watch_pct", "average_percentage_viewed", "avg_view_percentage")
        pre = "tt" if plat == "tiktok" else "yt"
        if followers is not None:
            res[f"{pre}_followers" if pre == "tt" else "yt_subs"] = int(followers)
        if views is not None:
            res[f"{pre}_views"] = int(views)
        if hold is not None:
            res.setdefault("_hold", []).append(hold)
        if watch is not None:
            res.setdefault("_watch", []).append(watch)
    if res.get("_hold"):
        res["hold_3s_pct"] = round(sum(res["_hold"]) / len(res["_hold"]), 1)
    if res.get("_watch"):
        res["avg_watch_pct"] = round(sum(res["_watch"]) / len(res["_watch"]), 1)
    res.pop("_hold", None)
    res.pop("_watch", None)
    return res


def videos_posted(start_utc, end_utc):
    """Count posts that actually went out in the window (both platforms count once per video title)."""
    out = first(("GET", f"/identities/{IDENTITY}/social/posts", {"limit": 100}))
    rows = []
    if isinstance(out, dict):
        rows = out.get("data") or out.get("posts") or []
    if not rows:
        return None
    titles = set()
    for p in rows:
        when = p.get("posted_at")
        if not when or p.get("status") not in ("posted", "published"):
            continue
        t = dt.datetime.fromisoformat(when.replace("Z", "+00:00"))
        if start_utc <= t < end_utc:
            titles.add(p.get("title") or p.get("id"))
    return len(titles)


def week_bounds(day_uk):
    monday = (day_uk - dt.timedelta(days=day_uk.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    return monday, monday + dt.timedelta(days=7)


def build_row(monday_uk, end_uk, include_social):
    start_utc = monday_uk.astimezone(dt.timezone.utc)
    end_utc = end_uk.astimezone(dt.timezone.utc)
    row = {"week_start": monday_uk.date().isoformat()}
    s = spend_between(start_utc, end_utc)
    if s is not None:
        row["spend_usd"] = s
    v = videos_posted(start_utc, end_utc)
    if v is not None:
        row["videos"] = v
    if include_social:
        row.update(social())
    return row


def main():
    if not KEY:
        print("NAIVE_API_KEY is not set. Add it under Settings > Secrets and variables > Actions.")
        sys.exit(1)
    now_uk = dt.datetime.now(UK)
    with open(DATA) as f:
        data = json.load(f)
    weeks = {w["week_start"]: w for w in data.get("weeks", [])}

    rows = []
    this_mon, this_end = week_bounds(now_uk)
    rows.append(build_row(this_mon, min(now_uk, this_end), include_social=True))
    if now_uk.weekday() == 0:  # Monday: finalise last week too (social totals are "as of now", so skip them)
        last_mon = this_mon - dt.timedelta(days=7)
        rows.append(build_row(last_mon, this_mon, include_social=False))

    changed = False
    for r in rows:
        got = {k: v for k, v in r.items() if k != "week_start"}
        if not got:
            log["notes"].append(f"Nothing returned for week {r['week_start']}; left unchanged")
            continue
        old = weeks.get(r["week_start"], {"week_start": r["week_start"]})
        new = {**old, **r}
        if new != old:
            weeks[r["week_start"]] = new
            changed = True

    log["rows"] = rows
    os.makedirs(os.path.dirname(DEBUG), exist_ok=True)
    with open(DEBUG, "w") as f:
        json.dump(log, f, indent=2)

    if not any(c.get("status") and 200 <= c["status"] < 300 for c in log["calls"]):
        print("Every Naive API call failed. See _debug/last_run.json.")
        sys.exit(1)

    if changed:
        data["weeks"] = sorted(weeks.values(), key=lambda w: w["week_start"])
        data["updated_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        with open(DATA, "w") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
        print("data.json updated:", json.dumps(rows))
    else:
        print("No change to data.json.")


if __name__ == "__main__":
    main()
