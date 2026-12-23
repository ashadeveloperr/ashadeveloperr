"""Create two responsive profile card arrangements from public streak stats."""
from datetime import date
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import json
import xml.etree.ElementTree as ET

BASE = "https://streak-stats.demolab.com/"
USER = "ashadeveloperr"
OUT = Path("images")
SVG = "http://www.w3.org/2000/svg"
XLINK = "http://www.w3.org/1999/xlink"
ET.register_namespace("", SVG)
ET.register_namespace("xlink", XLINK)

def get_stats():
    # This step has no private-repository token and sends no credentials.
    url = BASE + "?" + urlencode({"user": USER, "type": "json"})
    with urlopen(Request(url, headers={"Accept": "application/json", "User-Agent": "profile-activity-card"}), timeout=30) as response:
        payload = response.read(128 * 1024 + 1)
    if len(payload) > 128 * 1024:
        raise ValueError("Response too large")
    raw = json.loads(payload)
    def integer(value):
        if type(value) is not int or not 0 <= value <= 100000000:
            raise ValueError("Invalid contribution count")
        return value
    def day(value):
        return date.fromisoformat(value)
    def streak(data):
        return integer(data["length"]), day(data["start"]), day(data["end"])
    return integer(raw["totalContributions"]), day(raw["firstContribution"]), streak(raw["currentStreak"]), streak(raw["longestStreak"])

def short(d):
    return f"{d:%b} {d.day}"

def period(a,b):
    return short(a) if a == b else f"{short(a)} – {short(b)}"

def streak_card(stats, x, y, w, h):
    total, first, current, longest = stats
    num, a, b = current
    record, c, d = longest
    return f'''<svg x="{x}" y="{y}" width="{w}" height="{h}" viewBox="0 0 500 198" preserveAspectRatio="none">
<rect x=".8" y=".8" width="498.4" height="196.4" rx="10" fill="#101722" stroke="#455567" stroke-width="1.5"/>
<g font-family="Segoe UI, Arial, Helvetica, sans-serif" text-anchor="middle">
<path d="M166 29V169 M334 29V169" stroke="#758390" stroke-opacity=".65"/>
<g font-size="30" font-weight="700" fill="#f3f6fa">
<text x="83" y="88">{total:,}</text>
<text x="417" y="88">{record:,}</text>
<text x="250" y="87">{num:,}</text>
</g>
<circle cx="250" cy="76" r="43" fill="none" stroke="#96bad7" stroke-width="5"/>
<circle cx="250" cy="33" r="10" fill="#101722"/>
<path d="M250 20c-1 6-8 9-8 15a8 8 0 0 0 16 0c0-4-2-7-5-10 1 4-1 6-3 6 1-5 0-8 0-11z" fill="#96bad7"/>
<g fill="#e4ebf2" font-size="15.5">
<text x="83" y="123">Total Contributions</text>
<text x="417" y="123">Longest Streak</text>
<text x="250" y="136" font-weight="600" fill="#96bad7">Current Streak</text>
</g>
<g font-size="12.5" fill="#9eabb9">
<text x="83" y="151">{short(first)} – Present</text>
<text x="417" y="151">{period(c,d)}</text>
<text x="250" y="163">{period(a,b)}</text>
</g>
</g></svg>'''

def project_card(x, y, w, h):
    root = ET.fromstring((OUT / "project-whiteout-card.svg").read_bytes())
    if root.tag != f"{{{SVG}}}svg":
        raise ValueError("Expected project SVG")
    root.attrib.update(x=str(x), y=str(y), width=str(w), height=str(h),
                       preserveAspectRatio="none")
    return ET.tostring(root, encoding="unicode")

def render(stats, mobile):
    if mobile:
        height = 814
        cells = streak_card(stats,0,0,900,356.4) + project_card(0,368.4,900,445.6)
    else:
        height = 196.4
        cells = streak_card(stats,0,0,496,height) + project_card(504,0,396,height)
    return f'<svg xmlns="{SVG}" xmlns:xlink="{XLINK}" width="900" height="{height}" viewBox="0 0 900 {height}" role="img" aria-label="GitHub contribution streak and Project Whiteout">{cells}</svg>\n'

if __name__ == "__main__":
    try:
        stats = get_stats()
        desktop = render(stats, False)
        mobile = render(stats, True)
        (OUT / "activity-desktop.svg").write_text(desktop, encoding="utf-8")
        (OUT / "activity-mobile.svg").write_text(mobile, encoding="utf-8")
    except Exception:
        raise SystemExit("Public contribution card refresh failed.") from None
