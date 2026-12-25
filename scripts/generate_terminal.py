#!/usr/bin/env python3
"""Generate dark and light macOS terminal + Grafana telemetry profile SVGs."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape

DEFAULT_USERNAME = "alinekoeerad"
HUB_URL = "https://alinr2002.ir"
TYPED_COMMAND = "ssh ali@alinr2002.ir"
IRST = timezone(timedelta(hours=3, minutes=30))
DEFAULT_LANGS = ["python", "go", "typescript", "csharp", "cpp", "sql"]
DEFAULT_SERIES_30D = [
    1, 3, 2, 0, 4, 6, 3, 2, 5, 7,
    4, 1, 0, 3, 5, 8, 6, 4, 2, 5,
    7, 9, 5, 3, 2, 6, 8, 4, 5, 7,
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
        "card": "#161b22",
        "border": "#30363d",
        "bar": "#21262d",
        "grid": "#30363d",
        "muted": "#8b949e",
        "cmd": "#e6edf3",
        "name": "#ffffff",
        "text": "#c9d1d9",
        "dir": "#58a6ff",
        "accent": "#3fb950",
    },
    "light": {
        "bg": "#ffffff",
        "card": "#f6f8fa",
        "border": "#d0d7de",
        "bar": "#eaeef2",
        "grid": "#d0d7de",
        "muted": "#57606a",
        "cmd": "#1f2328",
        "name": "#1f2328",
        "text": "#24292f",
        "dir": "#0969da",
        "accent": "#1a7f37",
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
    recentRepos: repositories(
      first: 10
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
    if lowered in IGNORED_LANGS or not lowered:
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


def truncate_text(value: str, max_len: int = 18) -> str:
    """Truncate text cleanly with ellipsis if it exceeds `max_len`."""
    if len(value) <= max_len:
        return value
    return value[: max_len - 1] + "…"


def compute_streaks_and_series(days: list[dict]) -> tuple[list[int], int, int]:
    """Compute 30-day commit series, current streak, and best streak."""
    if not days:
        return list(DEFAULT_SERIES_30D), 0, 0

    ordered = sorted(days, key=lambda d: d.get("date", ""))
    counts = [int(d.get("contributionCount") or 0) for d in ordered]

    series_30d = counts[-30:]
    if len(series_30d) < 30:
        series_30d = ([0] * (30 - len(series_30d))) + series_30d

    best_streak = 0
    running = 0
    for c in counts:
        if c > 0:
            running += 1
            if running > best_streak:
                best_streak = running
        else:
            running = 0

    idx = len(counts) - 1
    if idx >= 0 and counts[idx] == 0:
        idx -= 1
    current_streak = 0
    while idx >= 0 and counts[idx] > 0:
        current_streak += 1
        idx -= 1

    return series_30d, current_streak, best_streak


def compute_peak_window(timestamps: list[str]) -> tuple[str, str]:
    """Compute the 4-hour peak coding window in IRST (UTC+03:30)."""
    if not timestamps:
        return "22:00–02:00", "Night Owl"

    hours = [0] * 24
    parsed_any = False
    for ts in timestamps:
        try:
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(IRST)
            hours[dt.hour] += 1
            parsed_any = True
        except ValueError:
            continue

    if not parsed_any:
        return "22:00–02:00", "Night Owl"

    best_start = 22
    best_sum = -1
    for start in range(24):
        window_sum = sum(hours[(start + offset) % 24] for offset in range(4))
        if window_sum > best_sum:
            best_sum = window_sum
            best_start = start

    end_hour = (best_start + 4) % 24
    midpoint = (best_start + 2) % 24
    if midpoint >= 21 or midpoint <= 3:
        label = "Night Owl"
    elif 4 <= midpoint <= 9:
        label = "Early Bird"
    elif 10 <= midpoint <= 16:
        label = "Daytime Dev"
    else:
        label = "Evening Dev"

    return f"{best_start:02d}:00–{end_hour:02d}:00", label


def check_hub_health(url: str = HUB_URL) -> dict:
    """Ping the self-hosted hub and measure HTTP status & latency."""
    headers = {"User-Agent": "alinekoeerad-readme-telemetry/1.0"}
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, headers=headers, method=method)
        start = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=6) as resp:
                elapsed_ms = int(round((time.perf_counter() - start) * 1000))
                code = int(getattr(resp, "status", 200))
                if 200 <= code < 400:
                    return {"up": True, "status": f"{code} OK", "latency_ms": elapsed_ms}
                return {"up": False, "status": "STANDBY", "latency_ms": None}
        except urllib.error.HTTPError as err:
            if method == "HEAD" and err.code == 405:
                continue
            return {"up": False, "status": "STANDBY", "latency_ms": None}
        except (urllib.error.URLError, TimeoutError):
            return {"up": False, "status": "STANDBY", "latency_ms": None}
    return {"up": False, "status": "STANDBY", "latency_ms": None}


def build_timeseries_paths(
    values: list[int],
    x0: float = 44.0,
    y0: float = 456.0,
    width: float = 380.0,
    height: float = 92.0,
) -> tuple[str, str, float, float]:
    """Build smooth SVG line and closed area paths for a 30-day series."""
    if not values:
        values = [0] * 30
    n = len(values)
    max_val = max(values)
    top_scale = max(max_val * 1.15, 1.0)
    baseline = y0 + height

    points: list[tuple[float, float]] = []
    for i, val in enumerate(values):
        x = x0 + (i / max(n - 1, 1)) * width
        y = baseline - (val / top_scale) * height
        points.append((x, y))

    if len(points) == 1:
        px, py = points[0]
        return (
            f"M {px:.1f} {py:.1f}",
            f"M {px:.1f} {baseline:.1f} L {px:.1f} {py:.1f} L {px:.1f} {baseline:.1f} Z",
            px,
            py,
        )

    line_parts = [f"M {points[0][0]:.1f} {points[0][1]:.1f}"]
    for i in range(len(points) - 1):
        x1, y1 = points[i]
        x2, y2 = points[i + 1]
        cx = (x1 + x2) / 2.0
        line_parts.append(f"C {cx:.1f} {y1:.1f}, {cx:.1f} {y2:.1f}, {x2:.1f} {y2:.1f}")

    line_d = " ".join(line_parts)
    last_x, last_y = points[-1]
    area_d = f"{line_d} L {last_x:.1f} {baseline:.1f} L {points[0][0]:.1f} {baseline:.1f} Z"
    return line_d, area_d, last_x, last_y


def build_typing_animation(
    command: str,
    start_x: float = 68.0,
    char_w: float = 8.15,
) -> dict[str, str]:
    """Build synchronized character-by-character SMIL values for clipPath & cursor."""
    n = len(command)
    total_w = round(n * char_w, 2)

    times = [0.0]
    widths = [0.0]
    cursor_xs = [round(start_x + 1.0, 2)]

    for i in range(n + 1):
        t = 0.04 + (0.40 * i / max(n, 1))
        w = round(i * char_w, 2)
        times.append(round(t, 4))
        widths.append(w)
        cursor_xs.append(round(start_x + w + 1.0, 2))

    times.extend([0.86, 0.94, 1.0])
    widths.extend([total_w, 0.0, 0.0])
    cursor_xs.extend([round(start_x + total_w + 1.0, 2), round(start_x + 1.0, 2), round(start_x + 1.0, 2)])

    return {
        "key_times": ";".join(f"{t:.4f}".rstrip("0").rstrip(".") or "0" for t in times),
        "clip_widths": ";".join(f"{w:.2f}".rstrip("0").rstrip(".") or "0" for w in widths),
        "cursor_xs": ";".join(f"{x:.2f}".rstrip("0").rstrip(".") or "0" for x in cursor_xs),
        "total_w": f"{total_w:.2f}".rstrip("0").rstrip(".") or "0",
    }


def find_resume_href(repo_root: Path) -> str:
    """Auto-detect any PDF inside `resume/` (or repo root) regardless of filename."""
    resume_dir = repo_root / "resume"
    if resume_dir.is_dir():
        pdfs = [p for p in resume_dir.iterdir() if p.is_file() and p.suffix.lower() == ".pdf"]
        if pdfs:
            latest = max(pdfs, key=lambda p: p.stat().st_mtime)
            return "./resume/" + urllib.parse.quote(latest.name)

    root_pdfs = [p for p in repo_root.iterdir() if p.is_file() and p.suffix.lower() == ".pdf"]
    if root_pdfs:
        latest = max(root_pdfs, key=lambda p: p.stat().st_mtime)
        return "./" + urllib.parse.quote(latest.name)

    return "./resume"


def fetch_graphql(username: str, token: str) -> dict | None:
    """Fetch contributions, calendar, repos, stars, languages, and commit times."""
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": username}}).encode("utf-8")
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

    user = (body.get("data") or {}).get("user")
    if not user:
        return None

    contrib = user.get("contributionsCollection") or {}
    commits = int(contrib.get("totalCommitContributions") or 0) + int(
        contrib.get("restrictedContributionsCount") or 0
    )

    weeks = ((contrib.get("contributionCalendar") or {}).get("weeks")) or []
    days: list[dict] = []
    for week in weeks:
        days.extend(week.get("contributionDays") or [])
    series_30d, current_streak, best_streak = compute_streaks_and_series(days)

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

    timestamps: list[str] = []
    recent_nodes = ((user.get("recentRepos") or {}).get("nodes")) or []
    for repo in recent_nodes:
        target = ((repo.get("defaultBranchRef") or {}).get("target")) or {}
        history_nodes = ((target.get("history") or {}).get("nodes")) or []
        for commit in history_nodes:
            author_login = (((commit.get("author") or {}).get("user")) or {}).get("login")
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
        "series_30d": series_30d,
        "current_streak": current_streak,
        "best_streak": best_streak,
        "peak_window": peak_window,
        "peak_label": peak_label,
        "is_live": True,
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
        "series_30d": list(DEFAULT_SERIES_30D),
        "current_streak": None,
        "best_streak": None,
        "peak_window": "22:00–02:00",
        "peak_label": "Night Owl",
        "is_live": False,
    }


def collect_stats(username: str, token: str | None) -> dict:
    """Collect GitHub activity + hub health with graceful offline fallback."""
    stats = fetch_graphql(username, token) if token else None
    if not stats:
        stats = fetch_rest(username)
    if not stats:
        stats = {
            "commits": None,
            "repos": None,
            "stars": None,
            "langs": list(DEFAULT_LANGS),
            "latest_repo": username,
            "series_30d": list(DEFAULT_SERIES_30D),
            "current_streak": None,
            "best_streak": None,
            "peak_window": "22:00–02:00",
            "peak_label": "Night Owl",
            "is_live": False,
        }

    stats["hub"] = check_hub_health(HUB_URL)
    return stats


def render_svg(theme_name: str, stats: dict) -> str:
    """Render the macOS terminal + Grafana telemetry SVG."""
    c = THEMES[theme_name]
    synced_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    langs = stats["langs"]
    lang_xs = [28, 155, 282, 409, 536, 663]
    lang_lines = "\n".join(
        f'  <text x="{x}" y="244" class="mono dir">{escape(lang)}/</text>'
        for x, lang in zip(lang_xs, langs)
    )

    series = stats["series_30d"]
    avg_30d = sum(series) / max(len(series), 1)
    max_30d = max(series) if series else 0
    line_d, area_d, last_x, last_y = build_timeseries_paths(series)

    latest_repo = escape(truncate_text(str(stats["latest_repo"]), 18))
    series_meta = (
        f"avg {avg_30d:.1f}/d · max {max_30d}"
        if stats["is_live"]
        else "30d preview · sync via Actions"
    )

    if stats["commits"] is not None:
        commits_val = str(stats["commits"])
        commits_sub = f'{stats["repos"]} repos · {stats["stars"]}★'
    elif stats["repos"] is not None:
        commits_val = "—"
        commits_sub = f'{stats["repos"]} public · {stats["stars"]}★'
    else:
        commits_val = "—"
        commits_sub = "syncing via Actions"

    if stats["current_streak"] is not None:
        streak_val = f'{stats["current_streak"]}d'
        streak_sub = f'best {stats["best_streak"]}d · 365d'
    else:
        streak_val = "—"
        streak_sub = "daily streak tracker"

    peak_window = escape(str(stats["peak_window"]))
    peak_sub = f'{escape(str(stats["peak_label"]))} · UTC+3:30'

    hub = stats["hub"]
    if hub["up"]:
        hub_val = escape(str(hub["status"]))
        hub_sub = f'latency {hub["latency_ms"]}ms'
        hub_color = c["accent"]
    else:
        hub_val = "STANDBY"
        hub_sub = "self-hosted hub"
        hub_color = c["muted"]

    typing = build_typing_animation(TYPED_COMMAND)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 820 660" width="100%" height="100%" role="img" aria-label="Ali Nekoee Rad Terminal Profile">
  <defs>
    <linearGradient id="areaGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{c["accent"]}" stop-opacity="0.32" />
      <stop offset="100%" stop-color="{c["accent"]}" stop-opacity="0.02" />
    </linearGradient>
    <clipPath id="typeClip">
      <rect x="68" y="606" width="0" height="26">
        <animate attributeName="width"
                 values="{typing["clip_widths"]}"
                 keyTimes="{typing["key_times"]}"
                 calcMode="discrete"
                 dur="7.5s"
                 repeatCount="indefinite" />
      </rect>
    </clipPath>
  </defs>

  <style>
    .bg {{ fill: {c["bg"]}; stroke: {c["border"]}; stroke-width: 1; }}
    .card {{ fill: {c["card"]}; stroke: {c["border"]}; stroke-width: 1; }}
    .bar {{ stroke: {c["bar"]}; stroke-width: 1; }}
    .divider {{ stroke: {c["border"]}; stroke-width: 1; }}
    .gridline {{ stroke: {c["grid"]}; stroke-width: 1; stroke-dasharray: 3 3; opacity: 0.7; }}
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace; font-size: 13.5px; }}
    .title {{ fill: {c["muted"]}; font-size: 12px; }}
    .arrow {{ fill: {c["accent"]}; font-weight: bold; }}
    .tilde {{ fill: {c["dir"]}; font-weight: bold; }}
    .cmd {{ fill: {c["cmd"]}; }}
    .name {{ fill: {c["name"]}; font-size: 16px; font-weight: bold; }}
    .muted {{ fill: {c["muted"]}; }}
    .text {{ fill: {c["text"]}; }}
    .dir {{ fill: {c["dir"]}; }}
    .green {{ fill: {c["accent"]}; font-weight: bold; }}
    .kpi-label {{ fill: {c["muted"]}; font-size: 10.5px; font-weight: 600; letter-spacing: 0.6px; }}
    .kpi-val {{ fill: {c["name"]}; font-size: 21px; font-weight: bold; }}
    .kpi-val-sm {{ fill: {c["dir"]}; font-size: 17px; font-weight: bold; }}
    .kpi-sub {{ fill: {c["muted"]}; font-size: 11px; }}
    .chart-meta {{ fill: {c["muted"]}; font-size: 11px; }}
    .series-line {{ fill: none; stroke: {c["accent"]}; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }}
    .pulse {{ fill: {c["accent"]}; animation: pulseDot 2.2s ease-in-out infinite; }}
    .cursor {{
      fill: {c["accent"]};
      animation: blink 1s step-end infinite;
    }}
    @keyframes blink {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0; }}
    }}
    @keyframes pulseDot {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0.35; }}
    }}
  </style>

  <!-- macOS Terminal Frame -->
  <rect x="0.5" y="0.5" width="819" height="659" rx="12" class="bg" />
  <line x1="1" y1="38" x2="819" y2="38" class="bar" />

  <circle cx="22" cy="19" r="5.5" fill="#ff5f56" />
  <circle cx="42" cy="19" r="5.5" fill="#ffbd2e" />
  <circle cx="62" cy="19" r="5.5" fill="#27c93f" />
  <text x="410" y="23" text-anchor="middle" class="mono title">ali@github: ~ — zsh</text>

  <!-- Top Pane: Profile -->
  <text x="28" y="70" class="mono"><tspan class="arrow">➜</tspan>  <tspan class="tilde">~</tspan>  <tspan class="cmd">whoami</tspan></text>
  <text x="28" y="96" class="mono name">Ali Nekoee Rad</text>
  <text x="28" y="116" class="mono muted">AI &amp; Full-Stack Software Engineer · M.Sc. @ Kharazmi University</text>

  <text x="28" y="148" class="mono"><tspan class="arrow">➜</tspan>  <tspan class="tilde">~</tspan>  <tspan class="cmd">cat about.txt</tspan></text>
  <text x="28" y="170" class="mono text">Building resilient backend infrastructure and agentic AI systems.</text>
  <text x="28" y="190" class="mono text">From bilingual multimodal RAG pipelines and self-hosted hubs to autonomous robots.</text>

  <text x="28" y="222" class="mono"><tspan class="arrow">➜</tspan>  <tspan class="tilde">~</tspan>  <tspan class="cmd">ls langs/</tspan></text>
{lang_lines}

  <text x="28" y="276" class="mono"><tspan class="arrow">➜</tspan>  <tspan class="tilde">~</tspan>  <tspan class="cmd">ls stack/</tspan></text>
  <text x="28" y="298" class="mono dir">fastapi/</text>
  <text x="175" y="298" class="mono dir">nextjs/</text>
  <text x="322" y="298" class="mono dir">qdrant/</text>
  <text x="469" y="298" class="mono dir">langchain/</text>
  <text x="616" y="298" class="mono dir">docker/</text>

  <text x="28" y="318" class="mono dir">postgresql/</text>
  <text x="175" y="318" class="mono dir">redis/</text>
  <text x="322" y="318" class="mono dir">traefik/</text>
  <text x="469" y="318" class="mono dir">opencv/</text>
  <text x="616" y="318" class="mono dir">prometheus/</text>

  <text x="28" y="350" class="mono"><tspan class="arrow">➜</tspan>  <tspan class="tilde">~</tspan>  <tspan class="cmd">cat .focus</tspan></text>
  <text x="28" y="372" class="mono text">llm applications · multimodal rag · agentic ai · backend &amp; infra</text>

  <!-- tmux Telemetry Divider -->
  <line x1="28" y1="398" x2="792" y2="398" class="divider" />
  <rect x="40" y="388" width="232" height="20" fill="{c["bg"]}" />
  <text x="48" y="402" class="mono title">telemetry · prometheus/github</text>
  <rect x="598" y="388" width="184" height="20" fill="{c["bg"]}" />
  <circle cx="610" cy="398" r="3.5" class="pulse" />
  <text x="620" y="402" class="mono title">LIVE · synced {synced_date}</text>

  <!-- Grafana-Inspired Telemetry Grid -->
  <!-- Left Panel: 30d Time-Series -->
  <rect x="28" y="416" width="412" height="168" rx="8" class="card" />
  <text x="44" y="438" class="mono kpi-label">COMMIT ACTIVITY (30D)</text>
  <text x="424" y="438" text-anchor="end" class="mono chart-meta">{escape(series_meta)}</text>

  <line x1="44" y1="456" x2="424" y2="456" class="gridline" />
  <line x1="44" y1="502" x2="424" y2="502" class="gridline" />
  <line x1="44" y1="548" x2="424" y2="548" class="gridline" />

  <path d="{area_d}" fill="url(#areaGrad)" />
  <path d="{line_d}" class="series-line" />
  <circle cx="{last_x:.1f}" cy="{last_y:.1f}" r="3.5" class="pulse" />

  <text x="44" y="571" class="mono chart-meta">30d ago</text>
  <text x="234" y="571" text-anchor="middle" class="mono chart-meta">latest: {latest_repo}</text>
  <text x="424" y="571" text-anchor="end" class="mono chart-meta">today</text>

  <!-- Right 2x2 Stat Panels -->
  <!-- Card 1: Commits (1Y) -->
  <rect x="454" y="416" width="163" height="78" rx="8" class="card" />
  <text x="468" y="436" class="mono kpi-label">COMMITS (1Y)</text>
  <text x="468" y="465" class="mono kpi-val">{escape(commits_val)}</text>
  <text x="468" y="483" class="mono kpi-sub">{escape(commits_sub)}</text>

  <!-- Card 2: Coding Streak -->
  <rect x="629" y="416" width="163" height="78" rx="8" class="card" />
  <text x="643" y="436" class="mono kpi-label">CODING STREAK</text>
  <text x="643" y="465" class="mono kpi-val" style="fill: {c["accent"]};">{escape(streak_val)}</text>
  <text x="643" y="483" class="mono kpi-sub">{escape(streak_sub)}</text>

  <!-- Card 3: Peak Window (IRST) -->
  <rect x="454" y="506" width="163" height="78" rx="8" class="card" />
  <text x="468" y="526" class="mono kpi-label">PEAK (IRST)</text>
  <text x="468" y="553" class="mono kpi-val-sm">{peak_window}</text>
  <text x="468" y="573" class="mono kpi-sub">{peak_sub}</text>

  <!-- Card 4: Hub Health -->
  <rect x="629" y="506" width="163" height="78" rx="8" class="card" />
  <text x="643" y="526" class="mono kpi-label">HUB · ALINR2002.IR</text>
  <circle cx="649" cy="547" r="4" fill="{hub_color}" />
  <text x="660" y="553" class="mono kpi-val-sm" style="fill: {hub_color};">{hub_val}</text>
  <text x="643" y="573" class="mono kpi-sub">{escape(hub_sub)}</text>

  <!-- Bottom Typing Prompt -->
  <text x="28" y="624" class="mono"><tspan class="arrow">➜</tspan>  <tspan class="tilde">~</tspan></text>
  <text x="68" y="624" class="mono cmd" textLength="{typing["total_w"]}" lengthAdjust="spacing" clip-path="url(#typeClip)">{escape(TYPED_COMMAND)}</text>
  <rect x="69" y="611" width="8" height="16" class="cursor">
    <animate attributeName="x"
             values="{typing["cursor_xs"]}"
             keyTimes="{typing["key_times"]}"
             calcMode="discrete"
             dur="7.5s"
             repeatCount="indefinite" />
  </rect>
</svg>
"""


def render_resume_button_svg(theme_name: str) -> str:
    """Render a compact terminal-styled PDF resume button SVG."""
    c = THEMES[theme_name]
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 230 40" width="230" height="40" role="img" aria-label="Open Resume PDF">
  <style>
    .btn-bg {{ fill: {c["card"]}; stroke: {c["border"]}; stroke-width: 1; }}
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace; font-size: 13px; }}
    .arrow {{ fill: {c["accent"]}; font-weight: bold; }}
    .label {{ fill: {c["cmd"]}; font-weight: 600; }}
    .ext {{ fill: {c["dir"]}; font-weight: bold; }}
  </style>
  <rect x="0.5" y="0.5" width="229" height="39" rx="8" class="btn-bg" />
  <text x="115" y="24.5" text-anchor="middle" class="mono"><tspan class="arrow">➜</tspan>  <tspan class="label">open resume.pdf</tspan>  <tspan class="ext">↗</tspan></text>
</svg>
"""


def render_readme(resume_href: str) -> str:
    """Render README.md with non-clickable terminal and clickable resume button."""
    return f"""<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/terminal-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="./assets/terminal-light.svg">
    <img alt="Ali Nekoee Rad Terminal Profile" src="./assets/terminal-dark.svg" width="100%">
  </picture>
  <br><br>
  <a href="{resume_href}">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="./assets/btn-resume-dark.svg">
      <source media="(prefers-color-scheme: light)" srcset="./assets/btn-resume-light.svg">
      <img alt="Open Resume (PDF)" src="./assets/btn-resume-dark.svg">
    </picture>
  </a>
</div>
"""


def main() -> None:
    username = os.environ.get("GITHUB_USERNAME", DEFAULT_USERNAME).strip() or DEFAULT_USERNAME
    token = os.environ.get("GITHUB_TOKEN", "").strip() or None

    stats = collect_stats(username, token)

    repo_root = Path(__file__).resolve().parent.parent
    out_dir = repo_root / "assets"
    out_dir.mkdir(parents=True, exist_ok=True)

    for theme_name in ("dark", "light"):
        svg_path = out_dir / f"terminal-{theme_name}.svg"
        svg_path.write_text(render_svg(theme_name, stats), encoding="utf-8")
        print(f"Generated {svg_path}")

        btn_path = out_dir / f"btn-resume-{theme_name}.svg"
        btn_path.write_text(render_resume_button_svg(theme_name), encoding="utf-8")
        print(f"Generated {btn_path}")

    resume_href = find_resume_href(repo_root)
    readme_path = repo_root / "README.md"
    readme_path.write_text(render_readme(resume_href), encoding="utf-8")
    print(f"Updated {readme_path} -> {resume_href}")


if __name__ == "__main__":
    main()
