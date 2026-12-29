#!/usr/bin/env python3
"""Generate a self-hosted GitHub profile language chart from public repo data."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from html import escape
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

API = "https://api.github.com"
MAX_LANGUAGES = 7
HIDDEN_LANGUAGES = {"TypeScript", "Jupyter Notebook", "Procfile"}
COLORS = {
    "Swift": "#F05138",
    "Python": "#3572A5",
    "JavaScript": "#F1E05A",
    "TypeScript": "#3178C6",
    "CSS": "#663399",
    "HTML": "#E34C26",
    "Shell": "#89E051",
    "C++": "#F34B7D",
    "C": "#555555",
    "Jupyter Notebook": "#DA5B0B",
    "Ruby": "#701516",
    "Go": "#00ADD8",
    "Rust": "#DEA584",
    "Java": "#B07219",
    "Kotlin": "#A97BFF",
    "Other": "#8B949E",
}


def api_json(url: str, token: str | None) -> tuple[object, dict[str, str]]:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "clemsims-profile-language-chart",
    }
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        with urlopen(Request(url, headers=headers), timeout=30) as response:
            return json.load(response), dict(response.headers.items())
    except (HTTPError, URLError) as exc:
        raise RuntimeError(f"GitHub API request failed for {url}: {exc}") from exc


def fetch_language_totals(owner: str, token: str | None = None) -> tuple[dict[str, int], int]:
    repos = []
    page = 1
    while True:
        query = urlencode({"type": "owner", "sort": "updated", "per_page": 100, "page": page})
        data, _ = api_json(f"{API}/users/{quote(owner)}/repos?{query}", token)
        if not isinstance(data, list):
            raise RuntimeError("GitHub API returned an unexpected repository list.")
        repos.extend(data)
        if len(data) < 100:
            break
        page += 1

    selected = [
        repo for repo in repos
        if not repo.get("fork") and repo.get("name", "").casefold() != owner.casefold()
    ]
    totals: dict[str, int] = {}
    for repo in selected:
        language_data, _ = api_json(repo["languages_url"], token)
        if not isinstance(language_data, dict):
            raise RuntimeError(f"Unexpected language data for {repo.get('full_name', repo.get('name'))}.")
        for language, byte_count in language_data.items():
            totals[language] = totals.get(language, 0) + int(byte_count)
    return totals, len(selected)


def aggregate_languages(totals: dict[str, int], limit: int = MAX_LANGUAGES) -> list[tuple[str, int]]:
    clean = [(name, int(size)) for name, size in totals.items() if int(size) > 0 and name not in HIDDEN_LANGUAGES]
    clean.sort(key=lambda pair: (-pair[1], pair[0].casefold()))
    if len(clean) > limit:
        clean = clean[:limit] + [("Other", sum(size for _, size in clean[limit:]))]
    return clean


def _color(name: str) -> str:
    if name in COLORS:
        return COLORS[name]
    # Stable fallback for languages without a curated GitHub-compatible color.
    palette = ["#A371F7", "#2DA44E", "#DB61A2", "#1F6FEB", "#BF8700", "#0A7EA4"]
    return palette[sum((index + 1) * ord(char) for index, char in enumerate(name)) % len(palette)]


def render_svg(totals: dict[str, int], repository_count: int) -> str:
    rows = aggregate_languages(totals)
    total_bytes = sum(size for _, size in rows)
    width, height = 760, max(286, 108 + 28 * max(1, len(rows)))
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
        '<title id="title">Languages across Clément Simon’s public GitHub repositories</title>',
        '<desc id="desc">A live-updated language breakdown based on GitHub Linguist byte counts across public, non-fork repositories.</desc>',
        """<style>
          .bg{fill:#fff;stroke:#d0d7de}.primary{fill:#1f2328}.muted{fill:#59636e}
          .track{stroke:#eaeef2}.bartrack{fill:#eaeef2}
          @media(prefers-color-scheme:dark){.bg{fill:#0d1117;stroke:#30363d}.primary{fill:#e6edf3}.muted{fill:#8b949e}.track{stroke:#21262d}.bartrack{fill:#21262d}}
          text{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif}
        </style>""",
        '<rect class="bg" x="1" y="1" width="758" height="' + str(height - 2) + '" rx="18"/>',
        '<text class="primary" x="30" y="39" font-size="19" font-weight="700" letter-spacing=".2">LANGUAGES ACROSS MY REPOSITORIES</text>',
    ]

    start_y = 101
    if not rows or total_bytes == 0:
        parts.append('<text class="muted" x="30" y="112" font-size="14">No language data found yet. Run the workflow again after adding source code.</text>')
    else:
        for index, (name, size) in enumerate(rows):
            y = start_y + index * 28
            pct = size * 100 / total_bytes
            pct_text = f"{pct:.1f}%"
            color = _color(name)
            label = escape(name)
            parts.extend([
                f'<circle cx="37" cy="{y - 4}" r="5" fill="{color}"/>',
                f'<text class="primary" x="51" y="{y}" font-size="13" font-weight="600">{label}</text>',
                f'<rect class="bartrack" x="176" y="{y - 13}" width="190" height="8" rx="4"/>',
                f'<rect x="176" y="{y - 13}" width="{190 * pct / 100:.2f}" height="8" rx="4" fill="{color}"/>',
                f'<text class="muted" x="380" y="{y}" font-size="12" text-anchor="end">{pct_text}</text>',
            ])

        cx, cy, radius, stroke = 580, height / 2 + 13, 77, 21
        circumference = 2 * 3.141592653589793 * radius
        parts.append(f'<circle class="track" cx="{cx}" cy="{cy:.1f}" r="{radius}" fill="none" stroke-width="{stroke}"/>')
        offset = 0.0
        for name, size in rows:
            length = circumference * size / total_bytes
            parts.append(
                f'<circle cx="{cx}" cy="{cy:.1f}" r="{radius}" fill="none" stroke="{_color(name)}" '
                f'stroke-width="{stroke}" stroke-dasharray="{length:.2f} {circumference - length:.2f}" '
                f'stroke-dashoffset="{-offset:.2f}" transform="rotate(-90 {cx} {cy:.1f})"/>'
            )
            offset += length
        dominant, dominant_size = rows[0]
        parts.extend([
            f'<text class="primary" x="{cx}" y="{cy - 2:.1f}" text-anchor="middle" font-size="15" font-weight="700">{escape(dominant)}</text>',
            f'<text class="muted" x="{cx}" y="{cy + 18:.1f}" text-anchor="middle" font-size="13">{dominant_size * 100 / total_bytes:.1f}%</text>',
        ])

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def versioned_svg_filename(svg: str) -> str:
    digest = hashlib.sha256(svg.encode("utf-8")).hexdigest()[:12]
    return f"languages-{digest}.svg"


def update_readme_reference(readme_path: Path, image_filename: str) -> bool:
    current = readme_path.read_text(encoding="utf-8")
    pattern = r'(?<=src=")\\./assets/languages(?:-[0-9a-f]{12})?\\.svg(?=")'
    updated, count = re.subn(pattern, f"./assets/{image_filename}", current)
    if count != 1:
        raise RuntimeError(f"Expected one language chart image reference in {readme_path}, found {count}.")
    if updated != current:
        readme_path.write_text(updated, encoding="utf-8")
        return True
    return False


def main() -> int:
    owner = os.environ.get("GITHUB_REPOSITORY_OWNER", "clemsims")
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    output_dir = Path(os.environ.get("LANGUAGE_CHART_DIRECTORY", "assets"))
    readme_path = Path("README.md")
    try:
        totals, repo_count = fetch_language_totals(owner, token)
        svg = render_svg(totals, repo_count)
        output_dir.mkdir(parents=True, exist_ok=True)
        output = output_dir / versioned_svg_filename(svg)
        if not output.exists() or output.read_text(encoding="utf-8") != svg:
            output.write_text(svg, encoding="utf-8")
            print(f"Published {output} from {repo_count} public non-fork repositories.")
        else:
            print(f"Language data is unchanged across {repo_count} public non-fork repositories.")
        update_readme_reference(readme_path, output.name)
        for old in output_dir.glob("languages-????????????.svg"):
            if old != output and re.fullmatch(r"languages-[0-9a-f]{12}\\.svg", old.name):
                old.unlink()
        legacy = output_dir / "languages.svg"
        if legacy.exists():
            legacy.unlink()
        return 0
    except Exception as exc:
        print(f"Language chart update failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
