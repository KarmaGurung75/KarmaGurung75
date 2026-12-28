"""Render a dark stats and trophy card from public profile data, without a token."""
from datetime import date
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlencode
from xml.etree import ElementTree

from profile_theme import card

OUTPUT = Path("assets/github-stats-trophies.svg")
STREAK = "https://streak-stats.demolab.com/"
TROPHY = "https://github-trophies.devomb.com/"
LABELS = {
    "MultiLanguage": "Languages", "PullRequest": "Pull requests",
    "Experience": "Experience", "Commits": "Commits", "Repositories": "Repositories",
    "Stars": "Stars", "Followers": "Followers", "Reviews": "Reviews", "Issues": "Issues",
}
MEDALS = {
    "prism": ("#53c7fd", "#d5ddff", "#b891ff", "#ff8eab"),
    "gold": ("#e49930", "#ffe9a2", "#ffd367", "#e6a031"),
    "silver": ("#7d9ebe", "#e5f4ff", "#bad0e7", "#7494b5"),
    "bronze": ("#c47957", "#ffe1bc", "#d69069", "#b16849"),
}


def get(url, **params):
    data = subprocess.check_output([
        "curl", "-q", "--fail", "--silent", "--show-error", "--location",
        "--proto", "=https", "--max-time", "20", "--max-filesize", "512000",
        url + "?" + urlencode(params),
    ])
    if len(data) > 512000:
        raise ValueError("Oversized response")
    return data


def read_stats(data):
    result = json.loads(data)
    total = result["totalContributions"]
    best = result["longestStreak"]["length"]
    current = result["currentStreak"]["length"]
    if (result["mode"] != "daily" or any(type(x) is not int for x in (total, best, current))
            or not 0 <= current <= best <= total):
        raise ValueError("Incomplete streak counts")
    since = date.fromisoformat(result["firstContribution"])
    return total, best, current, since


def read_trophies(data):
    # Extract only known titles and grades. Never embed third-party SVG markup.
    if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise ValueError("Unexpected XML declaration")
    awards = {}
    for award in ElementTree.fromstring(data).findall("./{*}svg"):
        title = award.findtext("./{*}text", default="").strip()
        grade = award.findtext("./{*}svg//{*}text", default="").strip()
        label = LABELS.get(title)
        if re.fullmatch(r"Joined[12][0-9]{3}", title):
            label = "Joined " + title[6:]
        if not label or grade not in {"SSS", "SS", "S", "AAA", "AA", "A", "B", "C"}:
            continue
        # The trophy service uses an S on the two special account trophies.
        special = title.startswith("Joined") or title == "MultiLanguage"
        finish = "prism" if special else {"B": "silver", "C": "bronze"}.get(grade, "gold")
        awards[label] = (grade, finish)
        if len(awards) == 6:
            break
    if len(awards) != 6:
        raise ValueError("Trophy service returned an incomplete row")
    return awards


def gradients():
    defs = []
    for name, palette in MEDALS.items():
        stops = "".join(f'<stop offset="{p}%" stop-color="{c}"/>'
                        for p, c in zip((0, 30, 65, 100), palette))
        defs.append(f'<linearGradient id="{name}" x2=".86" y2=".65">{stops}</linearGradient>')
    return "\n".join(defs)


def trophy(index, label, grade, finish):
    size = {1: 16, 2: 12, 3: 9}[len(grade)]
    metal = f"url(#{finish})"
    return f"""<g transform="translate({110 + 128 * index} 176)">
  <g class="cup" style="animation-delay:{index * 70}ms">
    <path d="M-17 8H-30Q-29 27 -12 27M17 8H30Q29 27 12 27" stroke="{metal}" stroke-width="4" fill="none" stroke-linejoin="round"/>
    <path fill="{metal}" d="M-20 3H20Q19 33 4 37V43Q4 48 13 48V52H-13V48Q-4 48 -4 43V37Q-19 33 -20 3Z"/>
    <path d="M-15 7Q-15 22 -10 26L-8 28Q-12 20 -11 7Z" fill="#fff" opacity=".35"/>
    <rect x="-22" width="44" height="5" rx="2.5" fill="{metal}"/>
    <rect x="-17" y="51" width="34" height="5" rx="2" fill="{metal}"/>
    <circle cy="18" r="11.5" fill="#101925" stroke="#f0f6fc" stroke-opacity=".44"/>
    <text y="18.5" dominant-baseline="central" font-size="{size}" fill="#f0f6fc" font-weight="850">{grade}</text>
  </g>
  <text y="80" fill="#e6edf3" font-size="14" font-weight="650">{label}</text>
</g>"""


def day_label(count):
    return f"{count:,} day" + ("" if count == 1 else "s")


def render(streaks, awards):
    total, longest, current, since = streaks
    summary = (f"{total:,} contributions since {since:%B %Y}. Longest streak {day_label(longest)}. "
               f"Current streak {day_label(current)}. Trophy ranks include " +
               ", ".join(f"{name} {grade}" for name, (grade, _) in awards.items()) + ".")
    metrics = [
        (173, "#58a6ff", f"{total:,}", "All-time contributions"),
        (430, "#2ad5ef", day_label(longest), "Longest streak"),
        (687, "#b08bfc", day_label(current), "Current streak"),
    ]
    numbers = [f"""<g transform="translate({x} 0)">
  <text y="111" font-weight="850" font-size="32" fill="{colour}">{value}</text>
  <text y="136" font-weight="600" font-size="14" fill="#b7c4d3">{label}</text>
</g>""" for x, colour, value, label in metrics]
    cups = [trophy(i, label, grade, finish)
            for i, (label, (grade, finish)) in enumerate(awards.items())]
    content = f"""<text class="sub" x="806" y="60" text-anchor="end">Since {since:%b %Y}</text>
<path fill="none" stroke="#39485d" d="M48 156H812M302 87V135M558 87V135"/>
<g text-anchor="middle">
{chr(10).join(numbers)}
{chr(10).join(cups)}
</g>"""
    styles = """
@media (prefers-reduced-motion:no-preference) {
  .cup {animation:arrive .6s ease-out backwards}
  @keyframes arrive {from {transform:translateY(5px);opacity:.3} to {transform:translateY(0);opacity:1}}
}
"""
    return card("GitHub Stats & Trophies", summary, 310, content,
                defs=gradients(), styles=styles)


def refresh(login):
    stats = read_stats(get(STREAK, user=login, type="json", cache_seconds=86400))
    awards = read_trophies(get(TROPHY, username=login, theme="darkhub", row=1,
                               column=6, **{"margin-w": 8, "no-frame": "true", "no-bg": "true"}))
    svg = render(stats, awards)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    try:
        refresh(sys.argv[1])
    except (OSError, ValueError, ElementTree.ParseError, KeyError, TypeError,
            AttributeError, subprocess.CalledProcessError):
        if not OUTPUT.exists():
            raise
        print("::warning::Stats or trophies unavailable. Keeping the last verified card.")
