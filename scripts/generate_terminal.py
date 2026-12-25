#!/usr/bin/env python3
"""Generate dark and light macOS tmux + Grafana-inspired terminal SVGs for GitHub README."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape

DEFAULT_USERNAME = "alinekoeerad"
HUB_URL = "https://alinr2002.ir"
IRST = timezone(timedelta(hours=3, minutes=30))

DEFAULT_LANGS = ["python", "go", "typescript", "csharp", "cpp", "sql"]
FALLBACK_30D = [
    1, 2, 1, 4, 3, 2, 5, 4, 2, 1,
    3, 6, 4, 5, 3, 2, 4, 7, 5, 3,
    2, 4, 6, 5, 3, 4, 8, 5, 4, 6,
]

IGNORED_LANGS = {
    "html",
    "css",
    "scss",
    "less",
    "dockerfile",
    "makefile",
    "shell",
    "batchfile",
    "powershell",
    "roff",
    "tex",
}
LANG_ALIASES = {
    "c#": "csharp",
    "c++": "cpp",
    "jupyter notebook": "python",
}

THEMES = {
    "dark": {
        "bg": "#0d1117",
        "card_bg": "#161b22",
        "border": "#30363d",
        "bar": "#21262d",
        "grid": "#21262d",
        "muted": "#8b949e",
        "cmd": "#e6edf3",
        "name": "#ffffff",
        "text": "#c9d1d9",
        "dir": "#58a6ff",
        "accent": "#3fb950",
        "warn": "#d29922",
    },
    "light": {
        "bg": "#ffffff",
        "card_bg": "#f6f8fa",
        "border": "#d0d7de",
        "bar": "#eaeef2",
        "grid": "#e6ebf1",
        "muted": "#57606a",
        "cmd": "#1f2328",
        "name": "#1f2328",
        "text": "#24292f",
        "dir": "#0969da",
        "accent": "#1a7f37",
        "warn": "#9a6700",
    },
}

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      contributionCalendar {
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
    repositories(
      first: 100
      ownerAffiliations: OWNER
      isFork: false
      orderBy: { field: PUSHED_AT, direction: DESC }
    ) {
      totalCount
      nodes {
        name
        isPrivate
        stargazerCount
        pushedAt
        languages(first: 10, orderBy: { field: SIZE, direction: DESC }) {
          edges {
            size
            node {
              name
            }
          }
        }
      }
    }
  }
}
"""

COMMIT_TIMES_QUERY = """
query($login: String!) {
  user(login: $login) {
    repositories(
      first: 8
      ownerAffiliations: OWNER
      isFork: false
      orderBy: { field: PUSHED_AT, direction: DESC }
    ) {
      nodes {
        defaultBranchRef {
          target {
            ... on Commit {
              history(first: 30) {
                nodes {
                  committedDate
                  author {
                    user {
                      login
                    }
                  }
                }
              }
            }
          }
        }
      }
    }
  }
}
"""


def normalize_lang(raw_name: str) -> str | None:
    """Normalize a GitHub language name and filter non-programming noise."""
    lowered = raw_name.strip().lower()
    if lowered in IGNORED_LANGS:
        return None
    return LANG_ALIASES.get(lowered, lowered)


def top_languages(lang_bytes: dict[str, int], limit: int = 6) -> list[str]:
    """Return top normalized languages padded with defaults to `limit`."""
    ranked = [
        lang
        for lang, _ in sorted(lang_bytes.items(), key=lambda item: item[1], reverse=True)
    ]
    result: list[str] = []
    for lang in ranked + DEFAULT_LANGS:
        if lang not in result:
            result.append(lang)
        if len(result) == limit:
            break
    return result


def truncate_text(text: str, max_len: int = 14) -> str:
    """Truncate text cleanly with an ellipsis so it fits inside stat cards."""
    if len(text) <= max_len:
        return text
    return text[: max_len - 1] + "…"


def compute_streaks_and_30d(days: list[dict]) -> tuple[int, int, list[int]]:
    """Compute current streak, best streak, and last 30 days of contribution counts."""
    if not days:
        return 0, 0, list(FALLBACK_30D)

    ordered = sorted(days, key=lambda d: d.get("date", ""))
    counts = [int(d.get("contributionCount") or 0) for d in ordered]

    best_streak = 0
    running = 0
    for c in counts:
        if c > 0:
            running += 1
            if running > best_streak:
                best_streak = running
        else:
            running = 0

    # Walk backwards; allow today (last entry) to be 0 without breaking yesterday's streak.
    idx = len(counts) - 1
    if idx >= 0 and counts[idx] == 0:
        idx -= 1
    current_streak = 0
    while idx >= 0 and counts[idx] > 0:
        current_streak += 1
        idx -= 1

    daily_30d = counts[-30:]
    if len(daily_30d) < 30:
        daily_30d = [0] * (30 - len(daily_30d)) + daily_30d

    return current_streak, best_streak, daily_30d


def compute_peak_window(timestamps: list[str]) -> tuple[str, str]:
    """Find the most active 4-hour coding window in IRST (UTC+03:30)."""
    if not timestamps:
        return "22:00–02:00", "Night Owl"

    buckets = [0] * 24
    for ts in timestamps:
        try:
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            hour = dt.astimezone(IRST).hour
            buckets[hour] += 1
        except ValueError:
            continue

    if sum(buckets) == 0:
        return "22:00–02:00", "Night Owl"

    best_start = 22
    best_sum = -1
    for h in range(24):
        window_sum = sum(buckets[(h + offset) % 24] for offset in range(4))
        if window_sum > best_sum:
            best_sum = window_sum
            best_start = h

    end_hour = (best_start + 4) % 24
    window_str = f"{best_start:02d}:00–{end_hour:02d}:00"

    if best_start >= 22 or best_start <= 1:
        label = "Night Owl"
    elif 2 <= best_start <= 5:
        label = "Late Night"
    elif 6 <= best_start <= 9:
        label = "Early Bird"
    elif 10 <= best_start <= 13:
        label = "Daytime Dev"
    elif 14 <= best_start <= 17:
        label = "Afternoon"
    else:
        label = "Evening Coder"

    return window_str, label


def ping_hub(url: str = HUB_URL) -> tuple[bool, str, str]:
    """Measure live HTTP status and latency of the personal tech hub."""
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "alinekoeerad-readme-telemetry"},
            method=method,
        )
        start = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=6) as resp:
                elapsed_ms = max(1, int((time.perf_counter() - start) * 1000))
                code = resp.getcode()
                if 200 <= code < 400:
                    return True, f"{code} OK", f"{elapsed_ms}ms"
                return False, f"HTTP {code}", f"{elapsed_ms}ms"
        except urllib.error.HTTPError as err:
            if err.code == 405 and method == "HEAD":
                continue
            elapsed_ms = max(1, int((time.perf_counter() - start) * 1000))
            return False, f"HTTP {err.code}", f"{elapsed_ms}ms"
        except (urllib.error.URLError, TimeoutError):
            return False, "STANDBY", "—"
    return False, "STANDBY", "—"


def build_smooth_chart_paths(
    values: list[int],
    x0: float,
    y0: float,
    w: float,
    h: float,
) -> tuple[str, str, float, float]:
    """Build smooth quadratic SVG line and closed area paths for a 30d series."""
    if not values:
        values = [0, 0]
    elif len(values) == 1:
        values = [values[0], values[0]]

    max_val = max(max(values), 1)
    n = len(values)
    pts: list[tuple[float, float]] = []
    for i, val in enumerate(values):
        x = x0 + (i / (n - 1)) * w
        y = y0 + h - (val / max_val) * h
        pts.append((round(x, 1), round(y, 1)))

    line_parts = [f"M {pts[0][0]} {pts[0][1]}"]
    for i in range(1, len(pts) - 1):
        mid_x = round((pts[i][0] + pts[i + 1][0]) / 2, 1)
        mid_y = round((pts[i][1] + pts[i + 1][1]) / 2, 1)
        line_parts.append(f"Q {pts[i][0]} {pts[i][1]} {mid_x} {mid_y}")
    line_parts.append(f"T {pts[-1][0]} {pts[-1][1]}")

    line_path = " ".join(line_parts)
    bottom_y = round(y0 + h, 1)
    area_path = f"{line_path} L {pts[-1][0]} {bottom_y} L {pts[0][0]} {bottom_y} Z"
    return line_path, area_path, pts[-1][0], pts[-1][1]


def post_graphql(query: str, username: str, token: str) -> dict | None:
    """Execute a GitHub GraphQL query and return the `data.user` dict."""
    payload = json.dumps({"query": query, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": f"{username}-readme-generator",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return None

    return (body.get("data") or {}).get("user")


def fetch_graphql(username: str, token: str) -> dict | None:
    """Fetch live GitHub contributions, calendar, repos, and commit peak hours."""
    user = post_graphql(GRAPHQL_QUERY, username, token)
    if not user:
        return None

    contrib = user.get("contributionsCollection") or {}
    commits = int(contrib.get("totalCommitContributions") or 0) + int(
        contrib.get("restrictedContributionsCount") or 0
    )

    calendar = contrib.get("contributionCalendar") or {}
    days: list[dict] = []
    for week in calendar.get("weeks") or []:
        days.extend(week.get("contributionDays") or [])
    current_streak, best_streak, daily_30d = compute_streaks_and_30d(days)

    repos_data = user.get("repositories") or {}
    nodes = repos_data.get("nodes") or []
    total_repos = int(repos_data.get("totalCount") or len(nodes))
    total_stars = sum(int(repo.get("stargazerCount") or 0) for repo in nodes)

    lang_bytes: dict[str, int] = {}
    for repo in nodes:
        edges = (repo.get("languages") or {}).get("edges") or []
        for edge in edges:
            raw_lang = ((edge.get("node") or {}).get("name")) or ""
            norm = normalize_lang(raw_lang)
            if norm:
                lang_bytes[norm] = lang_bytes.get(norm, 0) + int(edge.get("size") or 0)

    public_repos = [repo for repo in nodes if not repo.get("isPrivate")]
    latest_repo_node = next(
        (repo for repo in public_repos if repo.get("name") != username),
        public_repos[0] if public_repos else None,
    )

    # Fetch recent commit timestamps for peak coding window in IRST.
    timestamps: list[str] = []
    times_user = post_graphql(COMMIT_TIMES_QUERY, username, token)
    if times_user:
        for repo in (times_user.get("repositories") or {}).get("nodes") or []:
            branch = repo.get("defaultBranchRef") or {}
            target = branch.get("target") or {}
            history = (target.get("history") or {}).get("nodes") or []
            for commit in history:
                author_login = (
                    ((commit.get("author") or {}).get("user") or {}).get("login") or ""
                )
                if not author_login or author_login.lower() == username.lower():
                    ts = commit.get("committedDate")
                    if ts:
                        timestamps.append(ts)

    peak_window, peak_label = compute_peak_window(timestamps)

    return {
        "commits": commits,
        "repos": total_repos,
        "stars": total_stars,
        "langs": top_languages(lang_bytes),
        "latest_repo": latest_repo_node.get("name") if latest_repo_node else username,
        "current_streak": current_streak,
        "best_streak": best_streak,
        "daily_30d": daily_30d,
        "peak_window": peak_window,
        "peak_label": peak_label,
    }


def fetch_rest(username: str) -> dict | None:
    """Fallback to unauthenticated public REST API when no token is provided."""
    url = f"https://api.github.com/users/{username}/repos?per_page=100&sort=pushed"
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"{username}-readme-generator",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            repos = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return None

    if not isinstance(repos, list):
        return None

    non_fork = [repo for repo in repos if not repo.get("fork")]
    stars = sum(int(repo.get("stargazers_count") or 0) for repo in non_fork)

    lang_counts: dict[str, int] = {}
    for repo in non_fork:
        raw_lang = repo.get("language") or ""
        norm = normalize_lang(raw_lang)
        if norm:
            lang_counts[norm] = lang_counts.get(norm, 0) + 1

    latest_repo_node = next(
        (repo for repo in non_fork if repo.get("name") != username),
        non_fork[0] if non_fork else None,
    )

    return {
        "commits": None,
        "repos": len(non_fork),
        "stars": stars,
        "langs": top_languages(lang_counts),
        "latest_repo": latest_repo_node.get("name") if latest_repo_node else username,
        "current_streak": None,
        "best_streak": None,
        "daily_30d": list(FALLBACK_30D),
        "peak_window": "22:00–02:00",
        "peak_label": "Night Owl",
    }


def collect_stats(username: str, token: str | None) -> dict:
    """Collect GitHub activity stats and live hub status with graceful fallbacks."""
    data = fetch_graphql(username, token) if token else None
    if not data:
        data = fetch_rest(username)

    if not data:
        data = {
            "commits": None,
            "repos": None,
            "stars": None,
            "langs": list(DEFAULT_LANGS),
            "latest_repo": username,
            "current_streak": None,
            "best_streak": None,
            "daily_30d": list(FALLBACK_30D),
            "peak_window": "22:00–02:00",
            "peak_label": "Night Owl",
        }

    hub_ok, hub_status, hub_latency = ping_hub()
    data["hub_ok"] = hub_ok
    data["hub_status"] = hub_status
    data["hub_latency"] = hub_latency
    return data


def render_svg(theme_name: str, stats: dict) -> str:
    """Render the macOS tmux + Grafana-inspired terminal SVG."""
    c = THEMES[theme_name]
    synced_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    langs = stats["langs"]
    lang_xs = [28, 155, 282, 409, 536, 663]
    lang_lines = "\n".join(
        f'  <text x="{x}" y="232" class="mono dir">{escape(lang)}/</text>'
        for x, lang in zip(lang_xs, langs)
    )

    daily_30d = stats["daily_30d"]
    max_30d = max(daily_30d) if daily_30d else 0
    avg_30d = (sum(daily_30d) / len(daily_30d)) if daily_30d else 0.0
    mid_30d = round(max_30d / 2) if max_30d > 1 else 0
    line_path, area_path, last_x, last_y = build_smooth_chart_paths(
        daily_30d, x0=54, y0=448, w=368, h=106
    )

    commits_val = str(stats["commits"]) if stats["commits"] is not None else "syncing"
    if stats["repos"] is not None:
        commits_sub = f'{stats["repos"]} repos · {stats["stars"]}★'
    else:
        commits_sub = "via GitHub Actions"

    if stats["current_streak"] is not None:
        streak_val = f'{stats["current_streak"]}d'
        streak_sub = f'best: {stats["best_streak"]}d'
    else:
        streak_val = "—"
        streak_sub = "awaiting sync"

    peak_window = escape(str(stats["peak_window"]))
    peak_label = escape(str(stats["peak_label"]))

    hub_color_class = "green" if stats["hub_ok"] else "warn"
    hub_status = escape(str(stats["hub_status"]))
    latest_short = escape(truncate_text(str(stats["latest_repo"]), 14))
    hub_sub = f'{escape(str(stats["hub_latency"]))} · {latest_short}'

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 820 652" width="100%" height="100%" role="img" aria-label="Ali Nekoee Rad Terminal &amp; Telemetry Profile">
  <defs>
    <linearGradient id="areaGrad-{theme_name}" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{c["accent"]}" stop-opacity="0.32" />
      <stop offset="100%" stop-color="{c["accent"]}" stop-opacity="0.02" />
    </linearGradient>
    <clipPath id="typeClip-{theme_name}">
      <rect x="76" y="606" width="0" height="24" class="type-mask" />
    </clipPath>
  </defs>

  <style>
    .bg {{ fill: {c["bg"]}; stroke: {c["border"]}; stroke-width: 1; }}
    .card {{ fill: {c["card_bg"]}; stroke: {c["border"]}; stroke-width: 1; }}
    .bar {{ stroke: {c["bar"]}; stroke-width: 1; }}
    .grid-line {{ stroke: {c["grid"]}; stroke-width: 1; stroke-dasharray: 3 3; }}
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace; font-size: 13px; }}
    .title {{ fill: {c["muted"]}; font-size: 12px; }}
    .arrow {{ fill: {c["accent"]}; font-weight: bold; }}
    .tilde {{ fill: {c["dir"]}; font-weight: bold; }}
    .cmd {{ fill: {c["cmd"]}; }}
    .name {{ fill: {c["name"]}; font-size: 15.5px; font-weight: bold; }}
    .muted {{ fill: {c["muted"]}; }}
    .text {{ fill: {c["text"]}; }}
    .dir {{ fill: {c["dir"]}; }}
    .green {{ fill: {c["accent"]}; font-weight: bold; }}
    .warn {{ fill: {c["warn"]}; font-weight: bold; }}
    .badge {{ font-size: 11.5px; }}
    .panel-title {{ fill: {c["cmd"]}; font-size: 12px; font-weight: bold; }}
    .axis {{ fill: {c["muted"]}; font-size: 10.5px; }}
    .kpi-label {{ fill: {c["muted"]}; font-size: 10.5px; font-weight: bold; letter-spacing: 0.4px; }}
    .kpi-val {{ font-size: 19px; font-weight: bold; }}
    .kpi-val-sm {{ font-size: 15.5px; font-weight: bold; }}
    .kpi-sub {{ fill: {c["muted"]}; font-size: 11px; }}
    .chart-line {{ fill: none; stroke: {c["accent"]}; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }}
    .live-dot {{ fill: {c["accent"]}; animation: pulse 2s ease-in-out infinite; }}
    .type-mask {{ animation: typing 7s steps(20, end) infinite; }}
    .type-cursor {{ fill: {c["accent"]}; animation: cursorMove 7s steps(20, end) infinite, blink 0.9s step-end infinite; }}
    @keyframes pulse {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0.35; }}
    }}
    @keyframes typing {{
      0%, 8% {{ width: 0px; }}
      38%, 82% {{ width: 162px; }}
      94%, 100% {{ width: 0px; }}
    }}
    @keyframes cursorMove {{
      0%, 8% {{ transform: translateX(0px); }}
      38%, 82% {{ transform: translateX(162px); }}
      94%, 100% {{ transform: translateX(0px); }}
    }}
    @keyframes blink {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0; }}
    }}
  </style>

  <!-- Window Frame -->
  <rect x="0.5" y="0.5" width="819" height="651" rx="12" class="bg" />
  <line x1="1" y1="36" x2="819" y2="36" class="bar" />

  <circle cx="22" cy="18" r="5.5" fill="#ff5f56" />
  <circle cx="42" cy="18" r="5.5" fill="#ffbd2e" />
  <circle cx="62" cy="18" r="5.5" fill="#27c93f" />
  <text x="410" y="22" text-anchor="middle" class="mono title">ali@github: ~ — tmux (zsh · grafana-tui)</text>

  <!-- Top ZSH Pane -->
  <text x="28" y="66" class="mono"><tspan class="arrow">➜</tspan>  <tspan class="tilde">~</tspan>  <tspan class="cmd">whoami</tspan></text>
  <text x="28" y="90" class="mono name">Ali Nekoee Rad</text>
  <text x="28" y="109" class="mono muted">AI &amp; Full-Stack Software Engineer · M.Sc. @ Kharazmi University</text>

  <text x="28" y="139" class="mono"><tspan class="arrow">➜</tspan>  <tspan class="tilde">~</tspan>  <tspan class="cmd">cat about.txt</tspan></text>
  <text x="28" y="160" class="mono text">Building resilient backend infrastructure and agentic AI systems.</text>
  <text x="28" y="179" class="mono text">From bilingual multimodal RAG pipelines and self-hosted hubs to autonomous robots.</text>

  <text x="28" y="210" class="mono"><tspan class="arrow">➜</tspan>  <tspan class="tilde">~</tspan>  <tspan class="cmd">ls langs/</tspan></text>
{lang_lines}

  <text x="28" y="263" class="mono"><tspan class="arrow">➜</tspan>  <tspan class="tilde">~</tspan>  <tspan class="cmd">ls stack/</tspan></text>
  <text x="28" y="284" class="mono dir">fastapi/</text>
  <text x="175" y="284" class="mono dir">nextjs/</text>
  <text x="322" y="284" class="mono dir">qdrant/</text>
  <text x="469" y="284" class="mono dir">langchain/</text>
  <text x="616" y="284" class="mono dir">docker/</text>

  <text x="28" y="303" class="mono dir">postgresql/</text>
  <text x="175" y="303" class="mono dir">redis/</text>
  <text x="322" y="303" class="mono dir">traefik/</text>
  <text x="469" y="303" class="mono dir">opencv/</text>
  <text x="616" y="303" class="mono dir">prometheus/</text>

  <text x="28" y="334" class="mono"><tspan class="arrow">➜</tspan>  <tspan class="tilde">~</tspan>  <tspan class="cmd">cat .focus</tspan></text>
  <text x="28" y="355" class="mono text">llm applications · multimodal rag · agentic ai · backend &amp; infra</text>

  <!-- tmux Telemetry Divider -->
  <line x1="24" y1="386" x2="796" y2="386" class="bar" />
  <rect x="24" y="376" width="236" height="20" class="bg" />
  <text x="28" y="390" class="mono badge muted">telemetry · prometheus/github</text>
  <rect x="598" y="376" width="198" height="20" class="bg" />
  <circle cx="608" cy="386" r="3.5" class="live-dot" />
  <text x="618" y="390" class="mono badge"><tspan class="green">LIVE</tspan> <tspan class="muted">· synced {synced_date}</tspan></text>

  <!-- Grafana-inspired Time-Series Panel (Left) -->
  <rect x="24" y="406" width="418" height="184" rx="8" class="card" />
  <text x="40" y="428" class="mono panel-title">Commit Activity (30d)</text>
  <text x="426" y="428" text-anchor="end" class="mono axis">max {max_30d}/d · avg {avg_30d:.1f}/d</text>

  <line x1="54" y1="448" x2="422" y2="448" class="grid-line" />
  <line x1="54" y1="501" x2="422" y2="501" class="grid-line" />
  <line x1="54" y1="554" x2="422" y2="554" class="grid-line" />

  <text x="48" y="452" text-anchor="end" class="mono axis">{max_30d}</text>
  <text x="48" y="505" text-anchor="end" class="mono axis">{mid_30d}</text>
  <text x="48" y="558" text-anchor="end" class="mono axis">0</text>

  <path d="{area_path}" fill="url(#areaGrad-{theme_name})" />
  <path d="{line_path}" class="chart-line" />
  <circle cx="{last_x}" cy="{last_y}" r="3.5" fill="{c["accent"]}" />

  <text x="54" y="576" class="mono axis">30d ago</text>
  <text x="238" y="576" text-anchor="middle" class="mono axis">15d ago</text>
  <text x="422" y="576" text-anchor="end" class="mono axis">today</text>

  <!-- Grafana-inspired 2x2 Stat Panels (Right) -->
  <!-- Card 1: Commits -->
  <rect x="454" y="406" width="165" height="86" rx="8" class="card" />
  <text x="468" y="426" class="mono kpi-label">COMMITS (1Y)</text>
  <text x="468" y="456" class="mono cmd kpi-val">{escape(commits_val)}</text>
  <text x="468" y="478" class="mono kpi-sub">{escape(commits_sub)}</text>

  <!-- Card 2: Streak -->
  <rect x="631" y="406" width="165" height="86" rx="8" class="card" />
  <text x="645" y="426" class="mono kpi-label">CODING STREAK</text>
  <text x="645" y="456" class="mono green kpi-val">{escape(streak_val)}</text>
  <text x="645" y="478" class="mono kpi-sub">{escape(streak_sub)}</text>

  <!-- Card 3: Peak Coding Window -->
  <rect x="454" y="504" width="165" height="86" rx="8" class="card" />
  <text x="468" y="524" class="mono kpi-label">PEAK (IRST)</text>
  <text x="468" y="553" class="mono dir kpi-val-sm">{peak_window}</text>
  <text x="468" y="576" class="mono kpi-sub">{peak_label}</text>

  <!-- Card 4: Live Hub Status -->
  <rect x="631" y="504" width="165" height="86" rx="8" class="card" />
  <text x="645" y="524" class="mono kpi-label">HUB · ALINR2002.IR</text>
  <text x="645" y="553" class="mono {hub_color_class} kpi-val-sm">● {hub_status}</text>
  <text x="645" y="576" class="mono kpi-sub">{hub_sub}</text>

  <!-- Bottom Typing Prompt -->
  <text x="28" y="624" class="mono"><tspan class="arrow">➜</tspan>  <tspan class="tilde">~</tspan></text>
  <g clip-path="url(#typeClip-{theme_name})">
    <text x="76" y="624" class="mono cmd">ssh ali@alinr2002.ir</text>
  </g>
  <rect x="76" y="611" width="8" height="16" class="type-cursor" />
</svg>
"""


def main() -> None:
    username = os.environ.get("GITHUB_USERNAME", DEFAULT_USERNAME).strip() or DEFAULT_USERNAME
    token = os.environ.get("GITHUB_TOKEN", "").strip() or None

    stats = collect_stats(username, token)

    out_dir = Path(__file__).resolve().parent.parent / "assets"
    out_dir.mkdir(parents=True, exist_ok=True)

    for theme_name in ("dark", "light"):
        svg_path = out_dir / f"terminal-{theme_name}.svg"
        svg_path.write_text(render_svg(theme_name, stats), encoding="utf-8")
        print(f"Generated {svg_path}")


if __name__ == "__main__":
    main()
