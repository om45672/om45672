#!/usr/bin/env python3
"""Fetch latest public commits for om45672 and inject them into assets/hero-room.svg."""

from __future__ import annotations

import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

USERNAME = os.getenv("GITHUB_USERNAME", "om45672")
TOKEN = os.getenv("GITHUB_TOKEN", "")
SVG_PATH = Path("assets/hero-room.svg")
MAX_COMMITS = 4
MAX_MSG_LEN = 22

START_MARKER = "<!-- COMMITS_START -->"
END_MARKER = "<!-- COMMITS_END -->"


def github_get(url: str) -> dict | list:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": f"{USERNAME}-readme-monitor",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"

    req = urllib.request.Request(url, headers=headers)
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

    try:
        data = github_get(url)
        items = data.get("items", []) if isinstance(data, dict) else []
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        print(f"Warning: commit search failed ({exc}); keeping fallback.", file=sys.stderr)
        items = []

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


def main() -> None:
    if not SVG_PATH.exists():
        print(f"Error: {SVG_PATH} not found.", file=sys.stderr)
        sys.exit(1)

    svg_content = SVG_PATH.read_text(encoding="utf-8")
    if START_MARKER not in svg_content or END_MARKER not in svg_content:
        print("Error: COMMITS_START / COMMITS_END markers missing in SVG.", file=sys.stderr)
        sys.exit(1)

    commits = fetch_latest_commits()
    print(f"Fetched {len(commits)} public commit(s): {commits}")

    new_block = f"{START_MARKER}\n{build_log_block(commits)}\n    {END_MARKER}"
    pattern = re.compile(
        rf"{re.escape(START_MARKER)}.*?{re.escape(END_MARKER)}",
        re.DOTALL,
    )
    updated_svg = pattern.sub(new_block, svg_content, count=1)

    if updated_svg != svg_content:
        SVG_PATH.write_text(updated_svg, encoding="utf-8")
        print("Updated assets/hero-room.svg.")
    else:
        print("assets/hero-room.svg is already up to date.")


if __name__ == "__main__":
    main()
