"""Build GitHub Dark stats and trophies using only GitHub's public profile data.

Run from the repository root with Python 3.10+ and an authenticated gh CLI.
The Actions workflow supplies its built-in token. Only aggregate counts and
trophy labels go into the public SVG.
"""
from bisect import bisect_right
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess
import sys
import time

from profile_theme import card

OUTPUT = Path("assets/github-stats-trophies.svg")
DAY = timedelta(days=1)
PROFILE = """
query Profile($login: String!, $cursor: String) {
  user(login: $login) {
    createdAt
    pullRequests(first: 1) { totalCount }
    followers(first: 1) { totalCount }
    contributionsCollection { totalCommitContributions }
    repositories(first: 50, after: $cursor, privacy: PUBLIC, ownerAffiliations: [OWNER]) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes { stargazerCount languages(first: 20) { nodes { name } } }
    }
  }
}
"""
HISTORY = """
query History($login: String!, $start: DateTime!, $end: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $start, to: $end) {
      contributionCalendar {
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""

# Rank thresholds correspond to the GitHub Profile Trophy project.
# https://github.com/ryo-ma/github-profile-trophy/blob/master/src/trophy.ts
# https://github.com/DevomB/Github-Trophies/blob/master/src/user_info.ts
GRADES = ("–", "C", "B", "A", "AA", "AAA", "S", "SS", "SSS")
THRESHOLDS = {
    "Pull requests": (1, 10, 20, 50, 100, 200, 500, 1000),
    "Experience": (2, 6, 11, 18, 28, 40, 55, 70),  # completed 100-day periods
    "Commits": (1, 10, 100, 200, 500, 1000, 2000, 4000),
    "Repositories": (1, 10, 20, 30, 35, 40, 45, 50),
    "Stars": (1, 10, 30, 50, 100, 200, 700, 2000),
    "Followers": (1, 10, 20, 50, 100, 200, 400, 1000),
}


def github(query, **variables):
    """Send only the query and variables to gh. Never log authentication data."""
    request = json.dumps({"query": query, "variables": variables})
    for attempt in range(3):
        try:
            raw = subprocess.check_output(
                ["gh", "api", "graphql", "--method", "POST", "--input", "-"],
                input=request, text=True, timeout=20,
            )
            result = json.loads(raw)
            if result.get("errors") or not result.get("data", {}).get("user"):
                raise ValueError("Incomplete GitHub API response")
            return result["data"]["user"]
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def count(value):
    if type(value) is not int or value < 0:
        raise ValueError("GitHub returned an invalid count")
    return value


def profile(login):
    user = github(PROFILE, login=login)
    joined = datetime.fromisoformat(user["createdAt"].replace("Z", "+00:00"))
    page = user["repositories"]
    total = count(page["totalCount"])
    repos = []
    while True:
        repos.extend(page["nodes"])
        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]
        if not cursor or not page["nodes"] or len(repos) >= total:
            raise ValueError("Invalid repository page")
        page = github(PROFILE, login=login, cursor=cursor)["repositories"]
    if len(repos) != total:
        raise ValueError("Incomplete repository list")
    languages = {lang["name"] for repo in repos for lang in repo["languages"]["nodes"]}
    scores = {
        "Pull requests": count(user["pullRequests"]["totalCount"]),
        "Commits": count(user["contributionsCollection"]["totalCommitContributions"]),
        "Repositories": total,
        "Stars": sum(count(repo["stargazerCount"]) for repo in repos),
        "Followers": count(user["followers"]["totalCount"]),
    }
    return joined, len(languages), scores


def history(login, first, today):
    # Use non-overlapping UTC date ranges shorter than GitHub's one-year limit.
    # Clip any extra days around a week boundary before combining the results.
    if first > today:
        raise ValueError("GitHub account date lies in the future")
    days = {}
    start = first
    while start <= today:
        end = min(today, start + 359 * DAY)
        print(f"Reading GitHub contributions for {start} through {end}", flush=True)
        data = github(HISTORY, login=login, start=f"{start}T00:00:00Z",
                      end=f"{end}T23:59:59Z")
        calendar = data["contributionsCollection"]["contributionCalendar"]
        for week in calendar["weeks"]:
            for item in week["contributionDays"]:
                day = date.fromisoformat(item["date"])
                if start <= day <= end:
                    if day in days:
                        raise ValueError(f"Duplicate contribution date {day}")
                    days[day] = count(item["contributionCount"])
        if len(days) != (end - first).days + 1:
            raise ValueError(f"Incomplete contribution calendar for {start} to {end}")
        start = end + DAY
    return days


def streaks(days):
    today = max(days)
    current = best = 0
    for day in sorted(days):
        if days[day]:
            current += 1
            best = max(current, best)
        elif day != today:
            # Today's streak can still be continued until the UTC day ends.
            current = 0
    return sum(days.values()), best, current, min(days)


def trophies(joined, language_count, scores, now):
    # Keep the two special trophies only when earned and take the highest
    # remaining grades. The API supplies full counts, not individual letters.
    awards = {}
    if language_count >= 10:
        awards["Languages"] = ("S", "prism")
    if joined.year == 2020:
        awards["Joined 2020"] = ("S", "prism")
    points = {**scores, "Experience": (now - joined).days // 100}
    levels = {k: bisect_right(v, points[k]) for k, v in THRESHOLDS.items()}
    for label in sorted(levels, key=levels.get, reverse=True):
        grade = GRADES[levels[label]]
        finish = {"B": "silver", "C": "bronze", "–": "bronze"}.get(grade, "gold")
        awards[label] = (grade, finish)
        if len(awards) == 6:
            break
    return awards


MEDALS = {
    "prism": ("#53c7fd", "#d5ddff", "#b891ff", "#ff8eab"),
    "gold": ("#e49930", "#ffe9a2", "#ffd367", "#e6a031"),
    "silver": ("#7d9ebe", "#e5f4ff", "#bad0e7", "#7494b5"),
    "bronze": ("#c47957", "#ffe1bc", "#d69069", "#b16849"),
}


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
    now = datetime.now(timezone.utc)
    print("Reading GitHub profile and repository counts", flush=True)
    joined, language_count, scores = profile(login)
    days = history(login, joined.date(), now.date())
    stats = streaks(days)
    awards = trophies(joined, language_count, scores, now)
    svg = render(stats, awards)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    if not OUTPUT.exists() or OUTPUT.read_text(encoding="utf-8") != svg:
        temp = OUTPUT.with_suffix(".svg.tmp")
        temp.write_text(svg, encoding="utf-8")
        temp.replace(OUTPUT)
    print(f"Verified {stats[0]} contributions, best streak {stats[1]}, "
          f"current streak {stats[2]}, and {len(awards)} trophies.")


if __name__ == "__main__":
    try:
        refresh(sys.argv[1])
    except Exception:
        print("::error::GitHub stats refresh failed. The previous card was preserved. "
              "See the failing request or validation message in this step.", flush=True)
        raise
