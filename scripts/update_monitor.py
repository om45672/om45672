#!/usr/bin/env python3
"""Refresh the profile README images from the GitHub API.

- assets/hero-room.svg: latest public commits (monitor) and languages (bookshelf)
- assets/stats-card.svg: GitHub stats card

If a request fails, the affected image keeps its previous content and the script exits 1.
"""

from __future__ import annotations

import html
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

USERNAME = os.getenv("GITHUB_USERNAME", "om45672")
TOKEN = os.getenv("GITHUB_TOKEN", "")
SVG_PATH = Path("assets/hero-room.svg")
STATS_PATH = Path("assets/stats-card.svg")
MAX_COMMITS = 4
MAX_MSG_LEN = 22

START_MARKER = "<!-- COMMITS_START -->"
END_MARKER = "<!-- COMMITS_END -->"
BOOKS_START = "<!-- BOOKS_START -->"
BOOKS_END = "<!-- BOOKS_END -->"

BOOKS_PER_SHELF = 7
SHELF_TOPS = (168, 224)


def github_get(url: str, body: dict | None = None) -> dict | list:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": f"{USERNAME}-readme-monitor",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"

    req = urllib.request.Request(
        url, headers=headers, data=json.dumps(body).encode() if body else None
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def truncate(text: str, limit: int = MAX_MSG_LEN) -> str:
    clean = " ".join(text.splitlines()[0].split())
    if len(clean) <= limit:
        return clean
    return clean[: limit - 1].rstrip() + "…"


def fetch_latest_commits() -> list[tuple[str, str]]:
    """Query GitHub Search Commits API for recent public commits by USERNAME."""
    query = urllib.parse.quote(f"author:{USERNAME} is:public")
    url = (
        f"https://api.github.com/search/commits"
        f"?q={query}&sort=committer-date&order=desc&per_page=15"
    )

    commits: list[tuple[str, str]] = []
    seen_shas: set[str] = set()

    data = github_get(url)
    items = data.get("items", []) if isinstance(data, dict) else []

    for item in items:
        sha = (item.get("sha") or "")[:7]
        raw_msg = (item.get("commit") or {}).get("message") or ""
        first_line = raw_msg.splitlines()[0].strip() if raw_msg else ""
        repo_full = (item.get("repository") or {}).get("full_name", "")

        # Skip auto-generated profile monitor / snake bot commits
        if first_line.startswith("chore(monitor):") or "[skip ci]" in first_line:
            continue
        if repo_full.lower() == f"{USERNAME}/{USERNAME}".lower() and first_line.lower().startswith("deploy"):
            continue
        if not sha or sha in seen_shas:
            continue

        seen_shas.add(sha)
        commits.append((sha, truncate(first_line or "update")))
        if len(commits) == MAX_COMMITS:
            break

    return commits


def build_log_block(commits: list[tuple[str, str]]) -> str:
    """Build two identical 6-line blocks (96px apart) for seamless CSS scrolling."""
    rows: list[tuple[str, str, str]] = []

    if not commits:
        rows = [
            ("$ git log --oneline", "#39d353", ""),
            ("no recent public commits", "#8b949e", ""),
            ("$ git log --oneline", "#39d353", ""),
            ("no recent public commits", "#8b949e", ""),
            ("$ git status -s", "#39d353", " clean"),
            ("", "#8b949e", ""),
        ]
    else:
        rows.append(("$ git log --oneline", "#39d353", ""))
        for sha, msg in commits:
            rows.append((f"{sha} ", "#79c0ff", msg))
        while len(rows) < 5:
            rows.append(("", "#8b949e", ""))
        rows.append(("$ git status -s ", "#39d353", "clean"))

    lines = ['    <g class="log-scroll">']
    for offset in (0, 96):
        y = 118 + offset
        for prefix, color, suffix in rows:
            esc_prefix = html.escape(prefix, quote=True)
            if suffix:
                esc_suffix = html.escape(suffix, quote=True)
                suffix_color = "#8b949e" if prefix.startswith("$ git status") else "#c9d1d9"
                lines.append(
                    f'      <text x="310" y="{y}" fill="{color}">'
                    f'{esc_prefix}<tspan fill="{suffix_color}">{esc_suffix}</tspan></text>'
                )
            elif esc_prefix:
                lines.append(f'      <text x="310" y="{y}" fill="{color}">{esc_prefix}</text>')
            y += 16
    lines.append("    </g>")
    return "\n".join(lines)


def search_count(kind: str, query: str) -> int:
    data = github_get(
        f"https://api.github.com/search/{kind}?q={urllib.parse.quote(query)}&per_page=1"
    )
    if data.get("incomplete_results"):
        raise ValueError(f"incomplete search results for {query!r}")
    return data["total_count"]


def fetch_profile() -> tuple[dict[str, int], list[tuple[str, str]]]:
    """Return (public stats, languages as (name, color), most-used first)."""
    query = """query($login: String!, $after: String) {
      user(login: $login) {
        followers { totalCount }
        repositories(first: 100, after: $after, ownerAffiliations: OWNER,
                     isFork: false, privacy: PUBLIC) {
          totalCount
          pageInfo { hasNextPage endCursor }
          nodes {
            stargazerCount
            languages(first: 20, orderBy: {field: SIZE, direction: DESC}) {
              edges { size node { name color } }
            }
          }
        }
      }
    }"""
    stars, after = 0, None
    sizes: dict[str, int] = {}
    colors: dict[str, str] = {}
    while True:
        data = github_get(
            "https://api.github.com/graphql",
            {"query": query, "variables": {"login": USERNAME, "after": after}},
        )
        if data.get("errors"):
            raise ValueError(f"GraphQL errors: {data['errors']}")
        user = data["data"]["user"]
        repos = user["repositories"]
        for repo in repos["nodes"]:
            stars += repo["stargazerCount"]
            for edge in repo["languages"]["edges"]:
                name = edge["node"]["name"]
                sizes[name] = sizes.get(name, 0) + edge["size"]
                colors[name] = edge["node"]["color"] or "#8b949e"
        if not repos["pageInfo"]["hasNextPage"]:
            break
        after = repos["pageInfo"]["endCursor"]

    stats = {
        "Public Commits": search_count("commits", f"author:{USERNAME} is:public"),
        "Pull Requests": search_count("issues", f"author:{USERNAME} type:pr is:public"),
        "Merged PRs": search_count("issues", f"author:{USERNAME} type:pr is:public is:merged"),
        "Public Repos": repos["totalCount"],
        "Stars Earned": stars,
        "Followers": user["followers"]["totalCount"],
    }
    ranked = sorted(sizes, key=lambda name: (-sizes[name], name))
    return stats, [(name, colors[name]) for name in ranked]


def build_books(languages: list[tuple[str, str]]) -> str:
    """Draw one book per language, filling the top shelf first."""
    lines = []
    for i, (name, color) in enumerate(languages[: BOOKS_PER_SHELF * len(SHELF_TOPS)]):
        shelf, slot = divmod(i, BOOKS_PER_SHELF)
        height = (38, 34, 36, 30, 33, 28)[(slot + shelf * 2) % 6]
        x, y = 606 + slot * 20, SHELF_TOPS[shelf] - height
        lines.append(
            f'  <g><title>{html.escape(name)}</title>'
            f'<rect x="{x}" y="{y}" width="17" height="{height}" fill="{html.escape(color)}"/>'
            f'<rect x="{x}" y="{y + 7}" width="17" height="4" fill="#ffffff" opacity="0.3"/></g>'
        )
    return "\n".join(lines)


def build_stats_card(stats: dict[str, int]) -> str:
    cells = []
    for i, (label, value) in enumerate(stats.items()):
        x, y = 28 + (i % 3) * 144, 92 + (i // 3) * 64
        cells.append(
            f'  <text class="mono" x="{x}" y="{y}" fill="#e6edf3" font-size="24" '
            f'font-weight="700">{value:,}</text>\n'
            f'  <text class="sans" x="{x}" y="{y + 20}" fill="#8b949e" font-size="13">{label}</text>'
        )
    body = "\n".join(cells)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 467 195" width="467" height="195">
  <style>
    .mono {{ font-family: 'SF Mono', 'JetBrains Mono', ui-monospace, Menlo, Consolas, monospace; }}
    .sans {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; }}
  </style>
  <rect x="1" y="1" width="465" height="193" rx="12" fill="#13171f" stroke="#262c36" stroke-width="1.5"/>
  <text class="mono" x="28" y="42" fill="#39d353" font-size="13" font-weight="700" letter-spacing="2">&gt; GITHUB STATS</text>
{body}
</svg>
"""


def replace_block(svg: str, start: str, end: str, body: str) -> str:
    if start not in svg or end not in svg:
        sys.exit(f"Error: {start} / {end} markers missing in {SVG_PATH}.")
    head, rest = svg.split(start, 1)
    _, tail = rest.split(end, 1)
    indent = head[head.rfind("\n") + 1 :]
    return f"{head}{start}\n{body}\n{indent}{end}{tail}"


def write_if_changed(path: Path, content: str) -> None:
    if path.exists() and path.read_text(encoding="utf-8") == content:
        print(f"{path} is already up to date.")
        return
    path.write_text(content, encoding="utf-8")
    print(f"Updated {path}.")


def main() -> None:
    svg = SVG_PATH.read_text(encoding="utf-8")
    failed = False
    errors = (OSError, ValueError, KeyError, TypeError)

    try:
        commits = fetch_latest_commits()
        print(f"Fetched {len(commits)} public commit(s): {commits}")
        svg = replace_block(svg, START_MARKER, END_MARKER, build_log_block(commits))
    except errors as exc:
        failed = True
        print(f"::error::Commit update failed, keeping previous: {exc!r}", file=sys.stderr)

    try:
        stats, languages = fetch_profile()
        print(f"Stats: {stats}; languages: {[name for name, _ in languages]}")
        svg = replace_block(svg, BOOKS_START, BOOKS_END, build_books(languages))
        write_if_changed(STATS_PATH, build_stats_card(stats))
    except errors as exc:
        failed = True
        print(f"::error::Stats update failed, keeping previous: {exc!r}", file=sys.stderr)

    write_if_changed(SVG_PATH, svg)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
