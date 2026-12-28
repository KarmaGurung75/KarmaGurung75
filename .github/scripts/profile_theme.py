"""Common GitHub Dark frame and type for the locally generated profile graphics."""
from html import escape


def card(title, description, height, content, *, defs="", styles=""):
    lights = [
        ("blue", "#58a6ff", 138, 48, 206, 125, .40),
        ("green", "#39d353", 654, 55, 241, 112, .22),
        ("purple", "#a371f7", 500, height - 34, 310, 100, .40),
        ("cyan", "#22d3ee", 830, height - 56, 170, 108, .22),
    ]
    glows = []
    stops = []
    for name, colour, x, y, rx, ry, a in lights:
        stops.append(f"""<radialGradient id="{name}">
  <stop stop-color="{colour}" stop-opacity="{a}"/>
  <stop offset=".58" stop-color="{colour}" stop-opacity=".09"/>
  <stop offset="1" stop-color="{colour}" stop-opacity="0"/>
</radialGradient>""")
        glows.append(
            f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="url(#{name})"/>'
        )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"
  width="860" height="{height}" viewBox="0 0 860 {height}" role="img" aria-labelledby="title desc">
<title id="title">{escape(title)}</title>
<desc id="desc">{escape(description)}</desc>
<defs>
<linearGradient id="base" x2="1" y2="1">
  <stop stop-color="#0d1117"/>
  <stop offset=".54" stop-color="#161b22"/>
  <stop offset="1" stop-color="#0d1117"/>
</linearGradient>
<clipPath id="frame"><rect width="860" height="{height}" rx="20"/></clipPath>
{chr(10).join(stops)}
{defs}
</defs>
<style>
  text {{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Arial,sans-serif}}
  .heading {{font-size:28px;font-weight:850;letter-spacing:-.5px;fill:#e6edf3}}
  .sub {{font-size:13px;font-weight:600;letter-spacing:1px;fill:#a3afbc}}
  {styles}
</style>
<g clip-path="url(#frame)">
  <rect width="860" height="{height}" fill="url(#base)"/>
  {chr(10).join(glows)}
  <rect x="28" y="26" width="804" height="{height - 54}" rx="20"
        fill="#08080c" fill-opacity=".5" stroke="#58a6ff" stroke-opacity=".5"/>
  <text class="heading" x="46" y="62">{escape(title)}</text>
  {content}
  <rect x=".5" y=".5" width="859" height="{height - 1}" rx="19.5" fill="none" stroke="#58a6ff" stroke-opacity=".62"/>
</g>
</svg>
"""
