"""Render the README stat boards from the GitHub API.

  assets/stats-impact.svg    contributions, PRs merged and reviewed, open-source impact
  assets/stats-timeline.svg  career timeline (roles below; "present" tracks today)

Needs a token that can see your private work (a classic PAT with `repo`, or
your `gh auth token` locally). The contribution total includes private work
when "Include private contributions on my profile" is on.

Usage: GH_TOKEN=... python scripts/stats_card.py [login]
"""

import json
import os
import statistics
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

LOGIN = sys.argv[1] if len(sys.argv) > 1 else "stevenjknaack"
TOKEN = os.environ["GH_TOKEN"]
OSS_OWNER = "veganhacktivists"

# (label, org, [(start YYYY-MM, end YYYY-MM or None for present), ...], lane)
ROLES = [
    ("Technician → Lead Technician", "UW–Madison End User Computing", [("2022-08", "2023-05"), ("2023-05", "2024-05")], 0),
    ("Software Engineer → Delivery Lead", "Tanduo Technical Partners", [("2024-12", "2026-07"), ("2026-07", None)], 0),
    ("Software Engineer (volunteer)", "Vegan Hacktivists", [("2026-01", None)], 1),
]
EDUCATION = ("B.S. CS + Math, UW–Madison", "2024-05")

BG, BORDER, ACCENT, TEXT, MUTED, TRACK = "#000", "#b71c1c", "#e53935", "#e0e0e0", "#9e9e9e", "#1f1f1f"
FONT = '"Fira Code", ui-monospace, SFMono-Regular, Menlo, monospace'


def api(url, payload=None):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode() if payload else None,
        headers={"Authorization": f"bearer {TOKEN}", "User-Agent": "profile-stats"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = json.load(resp)
    if isinstance(body, dict) and body.get("errors"):
        raise SystemExit(body["errors"])
    return body


def gql(query, **variables):
    return api("https://api.github.com/graphql", {"query": query, "variables": variables})["data"]


def contributions_last_year():
    now = datetime.now(timezone.utc)
    q = """query($l:String!,$f:DateTime!,$t:DateTime!){user(login:$l){
      contributionsCollection(from:$f,to:$t){contributionCalendar{totalContributions}}}}"""
    data = gql(q, l=LOGIN, f=(now - timedelta(days=365)).isoformat(), t=now.isoformat())
    return data["user"]["contributionsCollection"]["contributionCalendar"]["totalContributions"]


def authored_prs():
    q = """query($l:String!,$c:String){user(login:$l){pullRequests(first:100,after:$c){
      pageInfo{hasNextPage endCursor}
      nodes{createdAt mergedAt additions deletions repository{owner{login}}}}}}"""
    prs, cursor = [], None
    while True:
        page = gql(q, l=LOGIN, c=cursor)["user"]["pullRequests"]
        prs += page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            return prs
        cursor = page["pageInfo"]["endCursor"]


def reviewed_count():
    q = urllib.parse.quote(f"reviewed-by:{LOGIN} -author:{LOGIN} type:pr")
    return api(f"https://api.github.com/search/issues?q={q}&per_page=1")["total_count"]


def hours(pr):
    a = datetime.fromisoformat(pr["createdAt"].replace("Z", "+00:00"))
    b = datetime.fromisoformat(pr["mergedAt"].replace("Z", "+00:00"))
    return (b - a).total_seconds() / 3600


def fmt_duration(h):
    return f"{h * 60:.0f}m" if h < 1 else f"{h:.1f}h" if h < 48 else f"{h / 24:.1f}d"


def compact(n):
    return f"{n / 1000:.0f}k" if n >= 10_000 else f"{n / 1000:.1f}k" if n >= 1000 else str(n)


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def stat_row(y, items, width=800):
    step = width / len(items)
    out = []
    for i, (num, label) in enumerate(items):
        cx = step * i + step / 2
        out.append(
            f'<text x="{cx:.0f}" y="{y}" class="num">{esc(num)}</text>'
            f'<text x="{cx:.0f}" y="{y + 24}" class="label">{esc(label)}</text>'
        )
    return "".join(out)


def svg_frame(height, body, aria):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="800" height="{height}" viewBox="0 0 800 {height}" role="img" aria-label="{esc(aria)}">
  <style>
    .num {{ font: 700 30px {FONT}; fill: {ACCENT}; text-anchor: middle; }}
    .label {{ font: 11px {FONT}; fill: {TEXT}; text-anchor: middle; }}
    .head {{ font: 700 13px {FONT}; fill: {TEXT}; letter-spacing: 1px; }}
    .note {{ font: 11px {FONT}; fill: {MUTED}; }}
    .role {{ font: 700 11px {FONT}; fill: {TEXT}; }}
    .org {{ font: 10px {FONT}; fill: {MUTED}; }}
  </style>
  <rect x="1" y="1" width="798" height="{height - 2}" rx="12" fill="{BG}" stroke="{BORDER}" stroke-width="2"/>
  {body}
</svg>
"""


def render_impact(contribs, prs, reviews):
    merged = [p for p in prs if p["mergedAt"]]
    oss = [p for p in merged if p["repository"]["owner"]["login"] == OSS_OWNER]
    rate = round(100 * len(merged) / len(prs)) if prs else 0
    median_merge = statistics.median(hours(p) for p in merged) if merged else 0
    added = sum(p["additions"] for p in oss)
    removed = sum(p["deletions"] for p in oss)
    since = min((p["createdAt"] for p in oss), default=None)
    since_txt = datetime.fromisoformat(since[:10]).strftime("%b %Y") if since else ""

    body = (
        '<text x="28" y="34" class="head">SHIPPING</text>'
        + stat_row(78, [
            (f"{contribs:,}", "contributions · 12 mo"),
            (f"{len(merged):,}", "PRs merged"),
            (f"{reviews:,}", "PRs reviewed"),
            (fmt_duration(median_merge), "median time to merge"),
        ])
        + f'<line x1="28" y1="128" x2="772" y2="128" stroke="{TRACK}" stroke-width="1"/>'
        + '<text x="28" y="158" class="head">OPEN SOURCE · SANCTUARY SOFTWARE</text>'
        + f'<text x="772" y="158" class="note" text-anchor="end">Vegan Hacktivists · since {since_txt}</text>'
        + stat_row(202, [
            (f"{len(oss):,}", "PRs merged"),
            (f"+{compact(added)}", "lines added"),
            (f"−{compact(removed)}", "lines removed"),
            (f"{rate}%", "merge rate, all PRs"),
        ])
        + f'<text x="400" y="262" class="note" text-anchor="middle">contributions include private work · updated {date.today().isoformat()}</text>'
    )
    return svg_frame(280, body, f"{contribs:,} contributions in the last 12 months, {len(merged)} PRs merged, {reviews} PRs reviewed")


def render_timeline():
    today = date.today()

    def parse(ym):
        y, m = map(int, ym.split("-"))
        return date(y, m, 1)

    start = date(parse(ROLES[0][2][0][0]).year, 1, 1)
    end = date(today.year + 1, 1, 1)
    x0, x1 = 28, 772

    def x(d):
        return x0 + (x1 - x0) * (d - start).days / (end - start).days

    lane_y = {0: 76, 1: 146}
    axis_y = 196
    parts = ['<text x="28" y="34" class="head">EXPERIENCE</text>']
    for yr in range(start.year, end.year + 1):
        gx = x(date(yr, 1, 1))
        parts.append(f'<line x1="{gx:.1f}" y1="44" x2="{gx:.1f}" y2="{axis_y - 14}" stroke="{TRACK}" stroke-width="1"/>')
        if yr < end.year:
            parts.append(f'<text x="{x(date(yr, 7, 1)):.1f}" y="{axis_y}" class="org" text-anchor="middle">{yr}</text>')
    for label, org, spans, lane in ROLES:
        y = lane_y[lane]
        current = spans[-1][1] is None
        for i, (s, e) in enumerate(spans):
            a, b = x(parse(s)), x(parse(e) if e else today)
            latest = i == len(spans) - 1
            fill = ACCENT if latest and current else "#7f0000" if latest else "#4a0d0d"
            parts.append(
                f'<rect x="{a + 1:.1f}" y="{y}" width="{max(b - a - 2, 4):.1f}" height="10" rx="4" fill="{fill}">'
                f"<title>{esc(label)} · {esc(org)} · {s} – {e or 'present'}</title></rect>"
            )
        first = x(parse(spans[0][0])) + 1
        last = x(parse(spans[-1][1]) if spans[-1][1] else today) - 1
        # Current roles hug the right edge; past roles start at the bar's left edge.
        tx, anchor = (last, "end") if current else (first, "start")
        parts.append(f'<text x="{tx:.1f}" y="{y - 20}" class="role" text-anchor="{anchor}">{esc(label)}{" · now" if current else ""}</text>')
        parts.append(f'<text x="{tx:.1f}" y="{y - 7}" class="org" text-anchor="{anchor}">{esc(org)}</text>')
    gx, gy = x(parse(EDUCATION[1])), lane_y[1] + 5
    parts.append(f'<circle cx="{gx:.1f}" cy="{gy}" r="5" fill="{BG}" stroke="{TEXT}" stroke-width="2"/>')
    parts.append(f'<text x="{gx - 10:.1f}" y="{gy - 15}" class="role" text-anchor="end">{esc(EDUCATION[0])}</text>')
    parts.append(f'<text x="{gx - 10:.1f}" y="{gy - 2}" class="org" text-anchor="end">graduated {parse(EDUCATION[1]).strftime("%b %Y")}</text>')
    return svg_frame(216, "".join(parts), "Career timeline")


if __name__ == "__main__":
    os.makedirs("assets", exist_ok=True)
    prs = authored_prs()
    with open("assets/stats-impact.svg", "w") as f:
        f.write(render_impact(contributions_last_year(), prs, reviewed_count()))
    with open("assets/stats-timeline.svg", "w") as f:
        f.write(render_timeline())
    print("wrote assets/stats-impact.svg, assets/stats-timeline.svg")
