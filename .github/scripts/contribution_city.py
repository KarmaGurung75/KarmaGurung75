"""Generate the profile chart with Python 3.10+ and the authenticated GitHub CLI.

From the repository root, run python3 .github/scripts/contribution_city.py KarmaGurung75
"""
import json
import subprocess
import sys
from datetime import date
from html import escape
from pathlib import Path

from profile_theme import card

OUTPUT = Path("assets/contribution-city.svg")
QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def fetch_days(login):
    result = subprocess.check_output(
        ["gh", "api", "graphql", "-f", f"login={login}", "-f", f"query={QUERY}"],
        text=True,
    )
    response = json.loads(result)
    if response.get("errors") or not response["data"]["user"]:
        raise RuntimeError("GitHub could not return the contribution calendar.")
    calendar = response["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    days = {
        date.fromisoformat(day["date"]): day["contributionCount"]
        for week in calendar["weeks"] for day in week["contributionDays"]
    }
    if (not 364 <= len(days) <= 371 or (max(days) - min(days)).days + 1 != len(days)
            or any(type(n) is not int or n < 0 for n in days.values())):
        raise ValueError("Invalid calendar. Keeping the previous chart.")
    return days


DEFS = """
<linearGradient id="paving" x1="0" y1="0" x2=".35" y2="1">
  <stop stop-color="#334763"/><stop offset="1" stop-color="#253348"/>
</linearGradient>
<g id="tile">
  <path fill="#1c2839" d="M-8.7 0 0 5 8.7 0v2.8L0 7.8 -8.7 2.8Z"/>
  <path fill="#152031" d="M-8.7 0 0 5v2.8L-8.7 2.8Z"/>
  <path fill="url(#paving)" d="M0 -5 8.7 0 0 5 -8.7 0Z"/>
</g>
<clipPath id="above-ground"><path d="M-8.7 -48H8.7V0L0 5 -8.7 0Z"/></clipPath>
"""

STYLES = """
@media (prefers-reduced-motion:no-preference) {
  .rise {animation:grow .85s cubic-bezier(.18,.75,.24,1) backwards}
  @keyframes grow {from {transform:translateY(var(--lift))} to {transform:translateY(0)}}
}
@media (max-width:580px) {
  .summary {transform:translate(-18px,-28px) scale(1.35)}
  .period {transform:translate(-14px,-118px) scale(1.32)}
}
"""


def tower(count, peak, week):
    # Keep one contribution visible. Cap the tallest building inside the frame.
    height = 4 + min(2.7, 33 / max(1, peak - 1)) * (count - 1)
    ratio = count / peak
    if ratio > .65:
        left, right, roof = "#3686e0", "#205aab", "#80c3ff"
    elif ratio > .25:
        left, right, roof = "#9062dd", "#6843ab", "#c3a6ff"
    else:
        left, right, roof = "#239a46", "#196c38", "#56e470"
    return f"""<g clip-path="url(#above-ground)">
  <g class="rise" style="--lift:{height:.2f}px;animation-delay:{week * 12}ms">
    <g transform="translate(0 -{height:.2f})">
      <path fill="{left}" d="M-8.6 0 0 5V48H-8.6Z"/>
      <path fill="{right}" d="M8.6 0 0 5V48H8.6Z"/>
      <path fill="{roof}" d="M0 -5 8.6 0 0 5 -8.6 0Z"/>
    </g>
  </g>
</g>"""


def render(login, days):
    first, last = min(days), max(days)
    total, peak = sum(days.values()), max(days.values())
    active = sum(n > 0 for n in days.values())
    unit = "contribution" if total == 1 else "contributions"
    label = "Active day" if active == 1 else "Active days"
    span = f"{first.day} {first:%b %Y} – {last.day} {last:%b %Y}"

    # Rows are Sunday through Saturday. Columns run from oldest to newest.
    start = (first.weekday() + 1) % 7
    weeks = ((last - first).days + start) // 7 + 1
    dx = 553 / (weeks + 7)
    dy = dx / 3**.5
    grid = []
    for day, count in sorted(days.items()):
        week, weekday = divmod((day - first).days + start, 7)
        x = 258 + (7 + week - weekday) * dx
        y = 76 + (week + weekday) * dy
        grid.append(f'<use xlink:href="#tile" x="{x:.2f}" y="{y:.2f}"/>')
        if count:
            grid.append(f'<g transform="translate({x:.2f} {y:.2f})">')
            grid.append(f'<title>{day.isoformat()} · {count}</title>')
            grid.append(tower(count, peak, week))
            grid.append('</g>')

    description = (f"{span}. {total:,} {unit} across {active} {label.lower()}. "
                   f"Busiest day: {peak:,}. Each tile represents a day, with taller "
                   "towers indicating more contributions.")
    content = f"""<text class="sub" x="47" y="85">{span}</text>
<g aria-hidden="true">
{chr(10).join(grid)}
</g>
<g class="summary" font-size="14" font-weight="600" fill="#b8c6d6">
  <text x="46" y="151" font-size="44" font-weight="800" fill="#58a6ff">{total:,}</text>
  <text x="48" y="175">{unit} in the last year</text>
  <path d="M48 201H253" stroke="#39485d"/>
  <text x="48" y="244" font-weight="800" font-size="29" fill="#2ad5ef">{active}</text>
  <text x="48" y="267">{label}</text>
  <text x="166" y="244" font-weight="800" font-size="29" fill="#b08bfc">{peak:,}</text>
  <text x="166" y="267">Busiest day</text>
</g>
<g class="period" font-size="14" fill="#a4b3c5">
  <text x="48" y="377">@{escape(login.lower())}</text>
</g>"""
    return card("Contribution City", description, 432, content, defs=DEFS, styles=STYLES)


if __name__ == "__main__":
    username = sys.argv[1]
    svg = render(username, fetch_days(username))
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(svg, encoding="utf-8")
