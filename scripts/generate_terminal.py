#!/usr/bin/env python3
"""Generate dark and light macOS terminal profile SVGs for GitHub README."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

DEFAULT_USERNAME = "alinekoeerad"
DEFAULT_LANGS = ["python", "go", "typescript", "csharp", "cpp", "sql"]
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
        "border": "#30363d",
        "bar": "#21262d",
        "muted": "#8b949e",
        "cmd": "#e6edf3",
        "name": "#ffffff",
        "text": "#c9d1d9",
        "dir": "#58a6ff",
        "accent": "#3fb950",
    },
    "light": {
        "bg": "#ffffff",
        "border": "#d0d7de",
        "bar": "#eaeef2",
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


def format_date(iso_ts: str | None) -> str | None:
    """Convert an ISO-8601 timestamp to YYYY-MM-DD (UTC)."""
    if not iso_ts:
        return None
    try:
        dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%d")
    except ValueError:
        return None


def fetch_graphql(username: str, token: str) -> dict | None:
    """Fetch user contributions, repos, stars, and language byte counts via GraphQL."""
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

    return {
        "commits": commits,
        "repos": total_repos,
        "stars": total_stars,
        "langs": top_languages(lang_bytes),
        "latest_repo": latest_repo_node.get("name") if latest_repo_node else username,
        "latest_date": format_date(latest_repo_node.get("pushedAt")) if latest_repo_node else None,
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
        "latest_date": format_date(latest_repo_node.get("pushed_at")) if latest_repo_node else None,
    }


def collect_stats(username: str, token: str | None) -> dict:
    """Collect GitHub activity stats with GraphQL -> REST -> static fallback."""
    if token:
        data = fetch_graphql(username, token)
        if data:
            return data

    rest_data = fetch_rest(username)
    if rest_data:
        return rest_data

    return {
        "commits": None,
        "repos": None,
        "stars": None,
        "langs": list(DEFAULT_LANGS),
        "latest_repo": username,
        "latest_date": None,
    }


def render_svg(theme_name: str, stats: dict) -> str:
    """Render the macOS terminal SVG for the given theme."""
    c = THEMES[theme_name]
    synced_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    langs = stats["langs"]
    lang_xs = [28, 155, 282, 409, 536, 663]
    lang_lines = "\n".join(
        f'  <text x="{x}" y="246" class="mono dir">{escape(lang)}/</text>'
        for x, lang in zip(lang_xs, langs)
    )

    if stats["commits"] is not None:
        stats_summary = f'{stats["commits"]} commits · {stats["repos"]} repos · {stats["stars"]} stars'
    elif stats["repos"] is not None:
        stats_summary = f'{stats["repos"]} public repos · {stats["stars"]} stars'
    else:
        stats_summary = "alinr2002.ir · syncing via GitHub Actions"

    latest_repo = escape(str(stats["latest_repo"]))
    latest_text = (
        f"Latest: {latest_repo} · pushed {escape(stats['latest_date'])}"
        if stats["latest_date"]
        else f"Latest: {latest_repo}"
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 820 606" width="100%" height="100%" role="img" aria-label="Ali Nekoee Rad GitHub Terminal Profile">
  <style>
    .bg {{ fill: {c["bg"]}; stroke: {c["border"]}; stroke-width: 1; }}
    .bar {{ stroke: {c["bar"]}; stroke-width: 1; }}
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
    .cursor {{ fill: {c["accent"]}; animation: blink 1s step-end infinite; }}
    @keyframes blink {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0; }}
    }}
  </style>

  <rect x="0.5" y="0.5" width="819" height="605" rx="12" class="bg" />
  <line x1="1" y1="38" x2="819" y2="38" class="bar" />

  <circle cx="22" cy="19" r="5.5" fill="#ff5f56" />
  <circle cx="42" cy="19" r="5.5" fill="#ffbd2e" />
  <circle cx="62" cy="19" r="5.5" fill="#27c93f" />
  <text x="410" y="23" text-anchor="middle" class="mono title">ali@github: ~ — zsh</text>

  <text x="28" y="72" class="mono"><tspan class="arrow">➜</tspan>  <tspan class="tilde">~</tspan>  <tspan class="cmd">whoami</tspan></text>
  <text x="28" y="98" class="mono name">Ali Nekoee Rad</text>
  <text x="28" y="118" class="mono muted">AI &amp; Full-Stack Software Engineer · M.Sc. @ Kharazmi University</text>

  <text x="28" y="150" class="mono"><tspan class="arrow">➜</tspan>  <tspan class="tilde">~</tspan>  <tspan class="cmd">cat about.txt</tspan></text>
  <text x="28" y="172" class="mono text">Building resilient backend infrastructure and agentic AI systems.</text>
  <text x="28" y="192" class="mono text">From bilingual multimodal RAG pipelines and self-hosted hubs to autonomous robots.</text>

  <text x="28" y="224" class="mono"><tspan class="arrow">➜</tspan>  <tspan class="tilde">~</tspan>  <tspan class="cmd">ls langs/</tspan></text>
{lang_lines}

  <text x="28" y="278" class="mono"><tspan class="arrow">➜</tspan>  <tspan class="tilde">~</tspan>  <tspan class="cmd">ls stack/</tspan></text>
  <text x="28" y="300" class="mono dir">fastapi/</text>
  <text x="175" y="300" class="mono dir">nextjs/</text>
  <text x="322" y="300" class="mono dir">qdrant/</text>
  <text x="469" y="300" class="mono dir">langchain/</text>
  <text x="616" y="300" class="mono dir">docker/</text>

  <text x="28" y="320" class="mono dir">postgresql/</text>
  <text x="175" y="320" class="mono dir">redis/</text>
  <text x="322" y="320" class="mono dir">traefik/</text>
  <text x="469" y="320" class="mono dir">opencv/</text>
  <text x="616" y="320" class="mono dir">prometheus/</text>

  <text x="28" y="352" class="mono"><tspan class="arrow">➜</tspan>  <tspan class="tilde">~</tspan>  <tspan class="cmd">cat .focus</tspan></text>
  <text x="28" y="374" class="mono text">llm applications · multimodal rag · agentic ai · backend &amp; infra</text>

  <text x="28" y="406" class="mono"><tspan class="arrow">➜</tspan>  <tspan class="tilde">~</tspan>  <tspan class="cmd">systemctl status github</tspan></text>
  <text x="28" y="428" class="mono"><tspan class="green">●</tspan> <tspan class="cmd" font-weight="bold">github.service</tspan> <tspan class="muted">— live coding &amp; commit activity</tspan></text>
  <text x="48" y="448" class="mono muted">Loaded: loaded (/etc/ali/github.service; enabled)</text>
  <text x="48" y="468" class="mono"><tspan class="muted">Active:</tspan> <tspan class="green">active (running)</tspan> <tspan class="muted">· {escape(stats_summary)}</tspan></text>
  <text x="48" y="488" class="mono muted">{latest_text}</text>

  <text x="28" y="520" class="mono"><tspan class="arrow">➜</tspan>  <tspan class="tilde">~</tspan>  <tspan class="cmd">uptime</tspan></text>
  <text x="28" y="542" class="mono text">Tehran, Iran · alinr2002.ir · synced {synced_date}</text>

  <text x="28" y="574" class="mono"><tspan class="arrow">➜</tspan>  <tspan class="tilde">~</tspan>  <tspan class="cmd">ssh ali@alinr2002.ir </tspan><tspan class="cursor">█</tspan></text>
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
