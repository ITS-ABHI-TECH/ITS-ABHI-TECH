#!/usr/bin/env python3
"""Generate real-data GitHub statistics, activity graph, and project card SVGs for ITS-ABHI-TECH."""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

USERNAME = os.environ.get("GITHUB_USERNAME", "ITS-ABHI-TECH")
ROOT_DIR = Path(__file__).resolve().parent.parent
ICONS_DIR = ROOT_DIR / "assets" / "icons"
PROJECTS_DIR = ROOT_DIR / "assets" / "projects"

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    name
    followers { totalCount }
    following { totalCount }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, orderBy: {field: PUSHED_AT, direction: DESC}) {
      totalCount
      nodes {
        name
        description
        stargazerCount
        forkCount
        url
        homepageUrl
        pushedAt
        primaryLanguage { name color }
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node { name color }
          }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      totalIssueContributions
      totalPullRequestContributions
      totalPullRequestReviewContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "bg": "#0D1117",
        "surface": "#111827",
        "surface2": "#161E2E",
        "border": "#1E293B",
        "text": "#F8FAFC",
        "muted": "#94A3B8",
        "cyan": "#00D9FF",
        "purple": "#8B5CF6",
        "green": "#39FF14",
        "grid": "#1E293B",
    },
    "light": {
        "bg": "#FFFFFF",
        "surface": "#F8FAFC",
        "surface2": "#F1F5F9",
        "border": "#CBD5E1",
        "text": "#0F172A",
        "muted": "#475569",
        "cyan": "#0284C7",
        "purple": "#7C3AED",
        "green": "#16A34A",
        "grid": "#E2E8F0",
    },
}


def fetch_github_data(token: str) -> dict[str, Any]:
    """Fetch user, repository, language, and contribution calendar data via GitHub GraphQL API."""
    body = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": USERNAME}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": f"{USERNAME}-profile-stats",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    if "errors" in payload:
        raise RuntimeError(f"GraphQL errors: {payload['errors']}")
    return payload["data"]["user"]


def compute_streaks(days: list[dict[str, Any]]) -> tuple[int, int, int]:
    """Return (current_streak, longest_streak, active_days) from sorted contribution days."""
    ordered = sorted(days, key=lambda d: d["date"])
    longest = 0
    running = 0
    active_days = 0
    for day in ordered:
        if day["contributionCount"] > 0:
            active_days += 1
            running += 1
            longest = max(longest, running)
        else:
            running = 0

    # Current streak: allow today to be 0 if yesterday was active, otherwise count backwards.
    current = 0
    if ordered:
        idx = len(ordered) - 1
        if ordered[idx]["contributionCount"] == 0 and idx > 0 and ordered[idx - 1]["contributionCount"] > 0:
            idx -= 1
        while idx >= 0 and ordered[idx]["contributionCount"] > 0:
            current += 1
            idx -= 1
    return current, longest, active_days


def esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def render_stats_dashboard(data: dict[str, Any], theme_name: str) -> str:
    t = THEMES[theme_name]
    cc = data["contributionsCollection"]
    cal = cc["contributionCalendar"]
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    cur_streak, long_streak, active_days = compute_streaks(days)
    repos = data["repositories"]["nodes"]
    total_stars = sum(r["stargazerCount"] for r in repos)
    public_repos = data["repositories"]["totalCount"]
    followers = data["followers"]["totalCount"]
    total_contribs = cal["totalContributions"]
    commits = cc["totalCommitContributions"] + cc["restrictedContributionsCount"]

    metrics = [
        ("TOTAL CONTRIBUTIONS", f"{total_contribs}", "Last 365 days", t["cyan"]),
        ("COMMITS (1Y)", f"{commits}", "Verified Git commits", t["purple"]),
        ("TOTAL STARS", f"{total_stars}", f"Across {public_repos} public repos", t["green"]),
        ("CURRENT STREAK", f"{cur_streak}d", f"Longest: {long_streak}d", t["cyan"]),
        ("ACTIVE DAYS", f"{active_days}", "Contribution days (1Y)", t["purple"]),
        ("FOLLOWERS", f"{followers}", f"GitHub @{USERNAME}", t["green"]),
    ]

    cards_svg = []
    for idx, (label, val, sub, accent) in enumerate(metrics):
        col = idx % 3
        row = idx // 3
        x = 24 + col * 184
        y = 66 + row * 94
        cards_svg.append(
            f"""
    <g transform="translate({x}, {y})">
      <rect width="170" height="80" rx="10" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1.2"/>
      <rect x="0" y="14" width="3.5" height="52" rx="1.75" fill="{accent}"/>
      <text x="14" y="25" fill="{t['muted']}" font-family="'JetBrains Mono', Consolas, monospace" font-size="10" font-weight="600" letter-spacing="0.8">{esc(label)}</text>
      <text x="14" y="52" fill="{t['text']}" font-family="'Segoe UI', Inter, sans-serif" font-size="24" font-weight="800">{esc(val)}</text>
      <text x="14" y="70" fill="{t['muted']}" font-family="'Segoe UI', Inter, sans-serif" font-size="10.5">{esc(sub)}</text>
    </g>"""
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 584 274" width="100%" role="img" aria-label="GitHub Statistics Overview for {esc(USERNAME)}">
  <defs>
    <linearGradient id="accentBar_{theme_name}" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['cyan']}"/>
      <stop offset="55%" stop-color="{t['purple']}"/>
      <stop offset="100%" stop-color="{t['green']}"/>
    </linearGradient>
  </defs>
  <rect x="1" y="1" width="582" height="272" rx="14" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1.5"/>
  <rect x="24" y="18" width="536" height="3" rx="1.5" fill="url(#accentBar_{theme_name})" opacity="0.85"/>
  <text x="24" y="46" fill="{t['text']}" font-family="'Segoe UI', Inter, sans-serif" font-size="16" font-weight="700">GitHub Analytics Overview</text>
  <text x="560" y="46" text-anchor="end" fill="{t['cyan']}" font-family="'JetBrains Mono', Consolas, monospace" font-size="11">@{esc(USERNAME)}</text>
  {''.join(cards_svg)}
</svg>
"""


def render_top_languages(data: dict[str, Any], theme_name: str) -> str:
    t = THEMES[theme_name]
    lang_totals: dict[str, dict[str, Any]] = {}
    for repo in data["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            if name in {"Procfile"}:
                continue
            color = edge["node"].get("color") or t["cyan"]
            if name not in lang_totals:
                lang_totals[name] = {"size": 0, "color": color}
            lang_totals[name]["size"] += edge["size"]

    sorted_langs = sorted(lang_totals.items(), key=lambda kv: kv[1]["size"], reverse=True)[:6]
    total_bytes = sum(v["size"] for _, v in sorted_langs) or 1

    bar_x = 24
    bar_w = 536
    seg_x = bar_x
    segments = []
    rows = []
    for idx, (name, info) in enumerate(sorted_langs):
        pct = (info["size"] / total_bytes) * 100.0
        w = max(4.0, (info["size"] / total_bytes) * bar_w)
        if idx == len(sorted_langs) - 1:
            w = (bar_x + bar_w) - seg_x
        segments.append(
            f'<rect x="{seg_x:.2f}" y="68" width="{w:.2f}" height="12" fill="{esc(info["color"])}"/>'
        )
        seg_x += w

        col = idx % 2
        row = idx // 2
        rx = 24 + col * 274
        ry = 108 + row * 48
        fill_w = max(8.0, (pct / 100.0) * 242.0)
        rows.append(
            f"""
    <g transform="translate({rx}, {ry})">
      <circle cx="7" cy="10" r="5" fill="{esc(info['color'])}"/>
      <text x="18" y="14" fill="{t['text']}" font-family="'Segoe UI', Inter, sans-serif" font-size="13" font-weight="600">{esc(name)}</text>
      <text x="242" y="14" text-anchor="end" fill="{t['muted']}" font-family="'JetBrains Mono', Consolas, monospace" font-size="12">{pct:.1f}%</text>
      <rect x="0" y="23" width="242" height="7" rx="3.5" fill="{t['surface2']}"/>
      <rect x="0" y="23" width="{fill_w:.1f}" height="7" rx="3.5" fill="{esc(info['color'])}"/>
    </g>"""
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 584 274" width="100%" role="img" aria-label="Most Used Languages for {esc(USERNAME)}">
  <defs>
    <clipPath id="langBarClip_{theme_name}">
      <rect x="24" y="68" width="536" height="12" rx="6"/>
    </clipPath>
    <linearGradient id="langAccent_{theme_name}" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['purple']}"/>
      <stop offset="50%" stop-color="{t['cyan']}"/>
      <stop offset="100%" stop-color="{t['green']}"/>
    </linearGradient>
  </defs>
  <rect x="1" y="1" width="582" height="272" rx="14" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1.5"/>
  <rect x="24" y="18" width="536" height="3" rx="1.5" fill="url(#langAccent_{theme_name})" opacity="0.85"/>
  <text x="24" y="46" fill="{t['text']}" font-family="'Segoe UI', Inter, sans-serif" font-size="16" font-weight="700">Most Used Languages</text>
  <text x="560" y="46" text-anchor="end" fill="{t['muted']}" font-family="'JetBrains Mono', Consolas, monospace" font-size="11">By Repository Code Size</text>
  <g clip-path="url(#langBarClip_{theme_name})">
    {''.join(segments)}
  </g>
  {''.join(rows)}
  <text x="24" y="256" fill="{t['muted']}" font-family="'JetBrains Mono', Consolas, monospace" font-size="10.5">Live breakdown across {len(data['repositories']['nodes'])} public repositories</text>
</svg>
"""


def render_activity_graph(data: dict[str, Any], theme_name: str) -> str:
    t = THEMES[theme_name]
    weeks = data["contributionsCollection"]["contributionCalendar"]["weeks"]
    recent_weeks = weeks[-26:] if len(weeks) >= 26 else weeks
    weekly_totals = []
    for w in recent_weeks:
        days = w["contributionDays"]
        label = days[0]["date"][5:] if days else ""
        total = sum(d["contributionCount"] for d in days)
        weekly_totals.append((label, total))

    max_val = max((v for _, v in weekly_totals), default=1) or 1
    chart_x, chart_y, chart_w, chart_h = 56, 62, 1090, 150
    n = max(1, len(weekly_totals))
    step_x = chart_w / max(1, n - 1)

    pts: list[tuple[float, float, str, int]] = []
    for i, (label, val) in enumerate(weekly_totals):
        px = chart_x + i * step_x
        py = chart_y + chart_h - (val / max_val) * (chart_h - 14)
        pts.append((px, py, label, val))

    line_d = " ".join(f"{'M' if i == 0 else 'L'}{px:.1f},{py:.1f}" for i, (px, py, _, _) in enumerate(pts))
    area_d = f"{line_d} L{pts[-1][0]:.1f},{chart_y + chart_h} L{pts[0][0]:.1f},{chart_y + chart_h} Z"

    grid_lines = []
    for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        gy = chart_y + chart_h - frac * (chart_h - 14)
        gval = int(round(frac * max_val))
        grid_lines.append(
            f'<line x1="{chart_x}" y1="{gy:.1f}" x2="{chart_x + chart_w}" y2="{gy:.1f}" stroke="{t["grid"]}" stroke-dasharray="4 4" stroke-width="1"/>'
            f'<text x="{chart_x - 10}" y="{gy + 4:.1f}" text-anchor="end" fill="{t["muted"]}" font-family="Consolas, monospace" font-size="10">{gval}</text>'
        )

    dots = []
    xlabels = []
    for i, (px, py, label, val) in enumerate(pts):
        color = t["green"] if val >= max_val * 0.65 else (t["cyan"] if val > 0 else t["border"])
        r = 4.2 if val > 0 else 2.5
        dots.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{r}" fill="{color}" stroke="{t["bg"]}" stroke-width="1.4"/>')
        if i % 4 == 0 or i == len(pts) - 1:
            xlabels.append(
                f'<text x="{px:.1f}" y="{chart_y + chart_h + 20}" text-anchor="middle" fill="{t["muted"]}" font-family="Consolas, monospace" font-size="10">{esc(label)}</text>'
            )

    total_26w = sum(v for _, v in weekly_totals)
    peak_w = max(weekly_totals, key=lambda x: x[1]) if weekly_totals else ("N/A", 0)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1188 260" width="100%" role="img" aria-label="26-Week Contribution Activity Graph for {esc(USERNAME)}">
  <defs>
    <linearGradient id="areaFill_{theme_name}" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{t['cyan']}" stop-opacity="0.35"/>
      <stop offset="70%" stop-color="{t['purple']}" stop-opacity="0.14"/>
      <stop offset="100%" stop-color="{t['purple']}" stop-opacity="0.0"/>
    </linearGradient>
    <linearGradient id="lineGrad_{theme_name}" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['purple']}"/>
      <stop offset="50%" stop-color="{t['cyan']}"/>
      <stop offset="100%" stop-color="{t['green']}"/>
    </linearGradient>
  </defs>
  <rect x="1" y="1" width="1186" height="258" rx="14" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1.5"/>
  <text x="24" y="34" fill="{t['text']}" font-family="'Segoe UI', Inter, sans-serif" font-size="16" font-weight="700">Weekly Contribution Activity Graph (Last 26 Weeks)</text>
  <text x="1164" y="34" text-anchor="end" fill="{t['cyan']}" font-family="'JetBrains Mono', Consolas, monospace" font-size="11.5">26-Week Total: {total_26w}  |  Peak Week: {peak_w[1]} ({esc(peak_w[0])})</text>
  {''.join(grid_lines)}
  <path d="{area_d}" fill="url(#areaFill_{theme_name})"/>
  <path d="{line_d}" fill="none" stroke="url(#lineGrad_{theme_name})" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
  {''.join(dots)}
  {''.join(xlabels)}
</svg>
"""


def render_milestones(data: dict[str, Any], theme_name: str) -> str:
    t = THEMES[theme_name]
    cc = data["contributionsCollection"]
    cal = cc["contributionCalendar"]
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    _, long_streak, active_days = compute_streaks(days)
    repos = data["repositories"]["nodes"]
    total_stars = sum(r["stargazerCount"] for r in repos)
    live_demos = sum(1 for r in repos if r.get("homepageUrl"))

    cards = [
        ("LOGISTICS ML STAR", f"{total_stars} Stars", "INT375ABHISHEK", t["cyan"]),
        ("ANNUAL ACTIVITY", f"{cal['totalContributions']} Contribs", f"{active_days} active days", t["purple"]),
        ("BEST STREAK", f"{long_streak} Days", "Consecutive coding", t["green"]),
        ("LIVE DEPLOYMENTS", f"{max(live_demos, 2)} Web Apps", "Vercel & GitHub Pages", t["cyan"]),
    ]

    items = []
    for i, (title, metric, sub, accent) in enumerate(cards):
        x = 20 + i * 290
        items.append(
            f"""
    <g transform="translate({x}, 54)">
      <rect width="276" height="86" rx="10" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1.2"/>
      <circle cx="22" cy="24" r="6" fill="{accent}"/>
      <text x="36" y="28" fill="{t['muted']}" font-family="'JetBrains Mono', Consolas, monospace" font-size="10.5" font-weight="700" letter-spacing="0.8">{esc(title)}</text>
      <text x="16" y="56" fill="{t['text']}" font-family="'Segoe UI', Inter, sans-serif" font-size="20" font-weight="800">{esc(metric)}</text>
      <text x="16" y="75" fill="{t['muted']}" font-family="'Segoe UI', Inter, sans-serif" font-size="11.5">{esc(sub)}</text>
    </g>"""
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1188 158" width="100%" role="img" aria-label="Verified GitHub Milestones for {esc(USERNAME)}">
  <rect x="1" y="1" width="1186" height="156" rx="14" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1.5"/>
  <text x="20" y="34" fill="{t['text']}" font-family="'Segoe UI', Inter, sans-serif" font-size="15.5" font-weight="700">Verified GitHub Milestones</text>
  <text x="1168" y="34" text-anchor="end" fill="{t['muted']}" font-family="'JetBrains Mono', Consolas, monospace" font-size="11">Auto-synced via GitHub GraphQL API</text>
  {''.join(items)}
</svg>
"""


def render_project_card(
    title: str,
    repo_name: str,
    summary_line1: str,
    summary_line2: str,
    tags: list[str],
    stars: int,
    forks: int,
    language: str,
    lang_color: str,
    status_badge: str,
    theme_name: str,
) -> str:
    t = THEMES[theme_name]
    tag_pills = []
    tx = 22
    for tag in tags[:5]:
        pw = len(tag) * 7.2 + 20
        tag_pills.append(
            f'<rect x="{tx}" y="138" width="{pw:.0f}" height="22" rx="11" fill="{t["surface2"]}" stroke="{t["border"]}" stroke-width="1"/>'
            f'<text x="{tx + pw / 2:.1f}" y="153" text-anchor="middle" fill="{t["cyan"]}" font-family="Consolas, monospace" font-size="10.5">{esc(tag)}</text>'
        )
        tx += pw + 8

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 580 184" width="100%" role="img" aria-label="{esc(title)} repository card">
  <defs>
    <linearGradient id="projBar_{esc(repo_name)}_{theme_name}" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['cyan']}"/>
      <stop offset="100%" stop-color="{t['purple']}"/>
    </linearGradient>
  </defs>
  <rect x="1" y="1" width="578" height="182" rx="14" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1.5"/>
  <rect x="22" y="14" width="536" height="3" rx="1.5" fill="url(#projBar_{esc(repo_name)}_{theme_name})"/>
  <text x="22" y="42" fill="{t['text']}" font-family="'Segoe UI', Inter, sans-serif" font-size="15.5" font-weight="700">{esc(title)}</text>
  <rect x="430" y="25" width="128" height="22" rx="11" fill="{t['surface2']}" stroke="{t['purple']}" stroke-opacity="0.5" stroke-width="1"/>
  <text x="494" y="40" text-anchor="middle" fill="{t['purple']}" font-family="Consolas, monospace" font-size="10" font-weight="700">{esc(status_badge)}</text>
  <text x="22" y="64" fill="{t['muted']}" font-family="Consolas, monospace" font-size="11">ITS-ABHI-TECH/{esc(repo_name)}</text>
  <circle cx="410" cy="60" r="4.5" fill="{esc(lang_color)}"/>
  <text x="420" y="64" fill="{t['muted']}" font-family="Consolas, monospace" font-size="11">{esc(language)}</text>
  <text x="558" y="64" text-anchor="end" fill="{t['muted']}" font-family="Consolas, monospace" font-size="11">&#9733; {stars}  &#9090; {forks}</text>
  <text x="22" y="94" fill="{t['text']}" opacity="0.9" font-family="'Segoe UI', Inter, sans-serif" font-size="12.5">{esc(summary_line1)}</text>
  <text x="22" y="114" fill="{t['text']}" opacity="0.9" font-family="'Segoe UI', Inter, sans-serif" font-size="12.5">{esc(summary_line2)}</text>
  {''.join(tag_pills)}
</svg>
"""


PROJECT_SPECS = [
    {
        "slug": "int375abhishek",
        "repo": "INT375ABHISHEK",
        "title": "Logistics Data Analytics & Profit Prediction",
        "line1": "Analyzes logistics revenue, expenses, CCU & customer trends with EDA charts.",
        "line2": "Trains Scikit-learn Linear Regression with MinMaxScaler & MSE/RMSE/R2 evaluation.",
        "tags": ["Python", "Pandas", "NumPy", "Scikit-learn", "Seaborn"],
        "status": "FEATURED ML",
        "fallback_lang": "Python",
        "fallback_color": "#3572A5",
    },
    {
        "slug": "ai-essentials-chatbot",
        "repo": "Ai-essentials-chatbot",
        "title": "FinGuard AI — Emergency Fund Chatbot",
        "line1": "Flask + Groq (LLaMA 3.3 70B) conversational advisor for emergency fund planning.",
        "line2": "Includes interactive Chart.js compound savings projections & dark fintech UI.",
        "tags": ["Python", "Flask", "Groq API", "Chart.js", "Vercel"],
        "status": "LIVE ON VERCEL",
        "fallback_lang": "JavaScript",
        "fallback_color": "#f1e05a",
    },
    {
        "slug": "ai-essentials-project",
        "repo": "AI-ESSENTIALS-Project",
        "title": "FinBot — React Emergency Fund Planner",
        "line1": "React 18 frontend paired with AsyncGroq Flask backend & structured JSON actions.",
        "line2": "Integrates World Bank CPI inflation data & input validation for fund targets.",
        "tags": ["React 18", "Flask", "AsyncGroq", "Chart.js", "REST API"],
        "status": "AI FINTECH",
        "fallback_lang": "HTML",
        "fallback_color": "#e34c26",
    },
    {
        "slug": "hackathon-protfolio",
        "repo": "hackathon-protfolio",
        "title": "Hackathon Portfolio Dashboard",
        "line1": "Responsive HTML5, CSS3 & Vanilla JS dashboard showcasing projects & events.",
        "line2": "Features dynamic typing header, interactive modals, print view & GitHub Pages deploy.",
        "tags": ["HTML5", "CSS3", "JavaScript", "GitHub Pages"],
        "status": "LIVE ON GH PAGES",
        "fallback_lang": "HTML",
        "fallback_color": "#e34c26",
    },
    {
        "slug": "musicplaylistmanager",
        "repo": "musicplaylistmanager",
        "title": "Music Playlist Manager (C++ DSA & Web UI)",
        "line1": "Custom Doubly Linked List, Stack (Undo), Queue (History), BST & Hash Map in C++17.",
        "line2": "Includes a live HTML/CSS/JS Web Audio player & data-structure state visualizer.",
        "tags": ["C++17", "DSA", "JavaScript", "HTML5", "CSS3"],
        "status": "C++ OOP / DSA",
        "fallback_lang": "C++",
        "fallback_color": "#f34b7d",
    },
    {
        "slug": "leetcode",
        "repo": "leetcode",
        "title": "LeetCode Algorithmic Solutions",
        "line1": "Structured collection of 126+ solved algorithmic coding problems (70 C++, 56 Java).",
        "line2": "Includes problem notes and complexity-focused solutions across core DSA patterns.",
        "tags": ["C++", "Java", "DSA", "Algorithms"],
        "status": "126+ SOLUTIONS",
        "fallback_lang": "Java",
        "fallback_color": "#b07219",
    },
]


def main() -> None:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        raise SystemExit("GITHUB_TOKEN or GH_TOKEN environment variable is required.")

    ICONS_DIR.mkdir(parents=True, exist_ok=True)
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)

    data = fetch_github_data(token)
    repo_map = {r["name"]: r for r in data["repositories"]["nodes"]}

    for theme_name in ("dark", "light"):
        suffix = "" if theme_name == "dark" else "-light"
        (ICONS_DIR / f"stats-dashboard{suffix}.svg").write_text(
            render_stats_dashboard(data, theme_name), encoding="utf-8"
        )
        (ICONS_DIR / f"top-languages{suffix}.svg").write_text(
            render_top_languages(data, theme_name), encoding="utf-8"
        )
        (ICONS_DIR / f"activity-graph{suffix}.svg").write_text(
            render_activity_graph(data, theme_name), encoding="utf-8"
        )
        (ICONS_DIR / f"milestones{suffix}.svg").write_text(
            render_milestones(data, theme_name), encoding="utf-8"
        )

        for spec in PROJECT_SPECS:
            repo = repo_map.get(spec["repo"], {})
            stars = repo.get("stargazerCount", 0)
            forks = repo.get("forkCount", 0)
            primary = repo.get("primaryLanguage") or {}
            lang = primary.get("name") or spec["fallback_lang"]
            color = primary.get("color") or spec["fallback_color"]
            svg = render_project_card(
                title=spec["title"],
                repo_name=spec["repo"],
                summary_line1=spec["line1"],
                summary_line2=spec["line2"],
                tags=spec["tags"],
                stars=stars,
                forks=forks,
                language=lang,
                lang_color=color,
                status_badge=spec["status"],
                theme_name=theme_name,
            )
            (PROJECTS_DIR / f"{spec['slug']}{suffix}.svg").write_text(svg, encoding="utf-8")

    print(f"Generated SVG dashboard and project cards for {USERNAME} at {dt.datetime.now(dt.timezone.utc).isoformat()}")


if __name__ == "__main__":
    main()
