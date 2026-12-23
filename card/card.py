#!/usr/bin/env python3
"""Live flight-log card for github.com/raihankhan-rk.

Reads the public contribution calendar, then draws card-light.svg and
card-dark.svg — a CSS-animated departure-board / terminal scene plus live
telemetry. No third-party packages. GitHub strips <script> from SVGs, so
every motion is a CSS keyframe. Reduced-motion viewers get a still frame.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import sys
import urllib.error
import urllib.request

USER = "raihankhan-rk"
HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 830, 300
CYCLE = 11.0  # seconds — one full cruise + flap loop

# Warm paper / slate for GitHub light; GitHub-dark for the night board.
# Maroon is the raihankhan.dev mark; amber is the split-flap night accent.
THEMES = {
    "light": {
        "card": "#F6F1E8",
        "edge": "#DDD4C6",
        "shadow": "#C4B49A",
        "panel": "#FFFBF4",
        "panelEdge": "#E6DCCE",
        "scene": "#E7EEF2",
        "grid": "#C9D5DD",
        "skyline": "#B7C4CE",
        "skyline2": "#9AADB8",
        "ink": "#1C1915",
        "soft": "#6A645C",
        "muted": "#9A9286",
        "accent": "#8B1E1E",
        "live": "#2C9A5A",
        "liveSoft": "#D8F0E2",
        "amber": "#C4841A",
        "route": "#8B1E1E",
        "plane": "#1C1915",
        "termBg": "#1C1915",
        "termFg": "#D7E7C6",
        "termDim": "#7F9A6A",
        "termAccent": "#E6C36A",
        "rowLine": "#E8DFD2",
        "barEmpty": "#E1D7C8",
        "barFill": "#8B1E1E",
        "chrome": "#F3EBDF",
        "beacon": "#C4841A",
        "pin": "#8B1E1E",
    },
    "dark": {
        "card": "#0D1117",
        "edge": "#30363D",
        "shadow": "#010409",
        "panel": "#161B22",
        "panelEdge": "#30363D",
        "scene": "#0D1117",
        "grid": "#21262D",
        "skyline": "#21262D",
        "skyline2": "#30363D",
        "ink": "#E6EDF3",
        "soft": "#8B949E",
        "muted": "#6E7681",
        "accent": "#E3B341",
        "live": "#3FB950",
        "liveSoft": "#12261A",
        "amber": "#E3B341",
        "route": "#E3B341",
        "plane": "#E6EDF3",
        "termBg": "#010409",
        "termFg": "#7EE787",
        "termDim": "#3FB950",
        "termAccent": "#E3B341",
        "rowLine": "#21262D",
        "barEmpty": "#21262D",
        "barFill": "#E3B341",
        "chrome": "#161B22",
        "beacon": "#E3B341",
        "pin": "#E3B341",
    },
}

LINES = (
    "hi, i'm raihan",
    "shipping ai agents & tools",
    "building the shared internet",
)


# ------------------------------------------------------------------ data
def from_api(token: str) -> dict[str, int]:
    """GitHub Actions path: GraphQL contribution calendar (stable shape)."""
    query = (
        "query($login:String!){user(login:$login){contributionsCollection{"
        "contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}"
    )
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": {"login": USER}}).encode(),
        headers={
            "Authorization": f"bearer {token}",
            "User-Agent": "rk-flight-log/1.0",
            "Content-Type": "application/json",
        },
    )
    payload = json.load(urllib.request.urlopen(req, timeout=30))
    if payload.get("errors"):
        raise RuntimeError(payload["errors"])
    weeks = payload["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    return {d["date"]: d["contributionCount"] for w in weeks for d in w["contributionDays"]}


def from_page() -> dict[str, int]:
    """Local / no-token path: scrape the public contributions calendar."""
    req = urllib.request.Request(
        f"https://github.com/users/{USER}/contributions",
        headers={"User-Agent": "rk-flight-log/1.0"},
    )
    html_doc = urllib.request.urlopen(req, timeout=30).read().decode()
    ids = {
        i: d
        for d, i in re.findall(
            r'data-date="(\d{4}-\d\d-\d\d)" id="(contribution-day-component-[\d-]+)"',
            html_doc,
        )
    }
    if len(ids) < 300:
        ids = {
            i: d
            for i, d in re.findall(
                r'id="(contribution-day-component-[\d-]+)"[^>]*data-date="(\d{4}-\d\d-\d\d)"',
                html_doc,
            )
        }
    days: dict[str, int] = {}
    for i, text in re.findall(
        r'<tool-tip[^>]*for="(contribution-day-component-[\d-]+)"[^>]*>([^<]*)</tool-tip>',
        html_doc,
    ):
        if i in ids:
            m = re.match(r"\s*(\d[\d,]*)", text)
            days[ids[i]] = int(m.group(1).replace(",", "")) if m else 0
    return days


def calendar() -> list[tuple[str, int]]:
    token = os.environ.get("GITHUB_TOKEN")
    days: dict[str, int] | None = None
    if token:
        try:
            days = from_api(token)
        except (urllib.error.URLError, TimeoutError, RuntimeError, KeyError, json.JSONDecodeError) as exc:
            print(f"graphql failed ({exc}); falling back to scraper", file=sys.stderr)
    if not days:
        days = from_page()
    if len(days) < 300:
        raise SystemExit(f"read only {len(days)} days from the contribution graph; refusing to draw")
    return sorted(days.items())


def flight_status(week: int) -> str:
    if week >= 25:
        return "SHIPPING"
    if week >= 13:
        return "IN FLIGHT"
    if week >= 5:
        return "CRUISING"
    if week >= 1:
        return "BOARDING"
    return "REFUELING"


def stats(cal: list[tuple[str, int]]) -> dict:
    today = dt.date.fromisoformat(cal[-1][0])
    cutoff = today - dt.timedelta(days=364)
    year = [(d, c) for d, c in cal if dt.date.fromisoformat(d) >= cutoff]
    streak = 0
    for k, (_, c) in enumerate(reversed(cal)):
        if c:
            streak += 1
        elif k:
            break
    week = sum(c for _, c in cal[-7:])
    recent = [c for _, c in cal[-14:]]
    return {
        "this_week": week,
        "streak": streak,
        "active_days": sum(1 for _, c in year if c > 0),
        "total_year": sum(c for _, c in year),
        "status": flight_status(week),
        "recent": recent,
        "today": today.isoformat(),
    }


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def comma(n: int) -> str:
    return f"{n:,}"


# ------------------------------------------------------------------ draw
CSS = """
.mono{font-family:ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,"Liberation Mono",monospace}
.sans{font-family:ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
.hdr{font:600 11px ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,monospace;letter-spacing:.16em;fill:@SOFT}
.flt{font:600 12px ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,monospace;letter-spacing:.04em;fill:@INK}
.live{font:600 10px ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,monospace;letter-spacing:.18em;fill:@LIVE}
.k{font:600 10px ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,monospace;letter-spacing:.14em;fill:@MUTED}
.v{font:500 16px ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,monospace;fill:@INK}
.pill{font:700 10px ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,monospace;letter-spacing:.14em;fill:@PILLFG}
.term{font:500 13px ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,monospace;fill:@TERMFG}
.prompt{font:500 13px ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,monospace;fill:@TERMACENT}
.pin{font:600 8px ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,monospace;letter-spacing:.12em;fill:@SOFT}
.cap{font:600 8px ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,monospace;letter-spacing:.16em;fill:@MUTED}
.dot{animation:pulse 1.8s ease-in-out infinite}
.ring{transform-origin:490px 31px;animation:ping 1.8s ease-out infinite}
.beacon{animation:pulse 1.6s ease-in-out infinite}
.cursor{animation:blink 1.05s steps(1,end) infinite}
.route{stroke-dasharray:5 8;animation:dash @CYCLEs linear infinite}
.plane{
  offset-path:path('M 86 160 C 175 70, 315 62, 448 150 C 330 168, 190 172, 86 160');
  offset-rotate:auto;
  offset-distance:32%;
  animation:cruise @CYCLEs linear infinite;
  animation-delay:-3.5s;
}
.trail{offset-path:path('M 86 160 C 175 70, 315 62, 448 150 C 330 168, 190 172, 86 160');offset-rotate:0deg;animation:cruise @CYCLEs linear infinite;animation-delay:-3.5s;opacity:.28}
.trail2{animation-delay:-3.72s;opacity:.16}
.trail3{animation-delay:-3.94s;opacity:.08}
.line0,.line1,.line2{opacity:0}
.line0{opacity:1;animation:flap0 @CYCLEs ease-in-out infinite}
.line1{animation:flap1 @CYCLEs ease-in-out infinite}
.line2{animation:flap2 @CYCLEs ease-in-out infinite}
.bar{transform-box:fill-box;transform-origin:center bottom;animation:rise .9s cubic-bezier(.2,.8,.2,1) both}
.bar-now{animation:rise .9s cubic-bezier(.2,.8,.2,1) both, glow 2.4s ease-in-out infinite}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.35}}
@keyframes ping{0%{transform:scale(.4);opacity:.55}100%{transform:scale(2.4);opacity:0}}
@keyframes blink{0%,49%{opacity:1}50%,100%{opacity:0}}
@keyframes dash{to{stroke-dashoffset:-130}}
@keyframes cruise{0%{offset-distance:0%}100%{offset-distance:100%}}
@keyframes flap0{
  0%,28%{opacity:1;transform:translateY(0)}
  33%,96%{opacity:0;transform:translateY(-7px)}
  100%{opacity:1;transform:translateY(0)}
}
@keyframes flap1{
  0%,33%{opacity:0;transform:translateY(7px)}
  38%,61%{opacity:1;transform:translateY(0)}
  66%,100%{opacity:0;transform:translateY(-7px)}
}
@keyframes flap2{
  0%,66%{opacity:0;transform:translateY(7px)}
  71%,94%{opacity:1;transform:translateY(0)}
  98%,100%{opacity:0;transform:translateY(7px)}
}
@keyframes rise{from{transform:scaleY(0);opacity:.2}to{transform:scaleY(1);opacity:1}}
@keyframes glow{0%,100%{opacity:1}50%{opacity:.45}}
@media (prefers-reduced-motion:reduce){
  *{animation:none!important}
  .plane{offset-distance:32%;offset-rotate:8deg}
  .trail,.trail2,.trail3{opacity:0}
  .line0{opacity:1;transform:none}
  .line1,.line2{opacity:0}
  .bar,.bar-now{opacity:1;transform:none}
  .dot,.beacon,.cursor{opacity:1}
}
"""


def pill_theme(theme: dict, status: str) -> tuple[str, str]:
    """Foreground, background for the status chip."""
    if status in ("SHIPPING", "IN FLIGHT"):
        return theme["live"], theme["liveSoft"]
    if status == "CRUISING":
        return theme["amber"], theme["liveSoft"]
    if status == "BOARDING":
        return theme["soft"], theme["chrome"]
    return theme["muted"], theme["chrome"]


def skyline(theme: dict) -> str:
    """Geometric city silhouette along the bottom of the scene."""
    # (x, y, w, h) — y is top of building; ground is y=216 inside the clip.
    blocks = [
        (28, 188, 18, 28),
        (48, 176, 22, 40),
        (72, 164, 16, 52),
        (90, 180, 28, 36),
        (120, 170, 14, 46),
        (136, 190, 20, 26),
        (158, 158, 18, 58),  # tower
        (178, 184, 24, 32),
        (204, 172, 16, 44),
        (222, 194, 22, 22),
        (246, 168, 20, 48),
        (268, 186, 14, 30),
        (284, 160, 18, 56),
        (304, 178, 26, 38),
        (332, 190, 16, 26),
        (350, 166, 20, 50),
        (372, 182, 22, 34),
        (396, 174, 14, 42),
        (412, 192, 24, 24),
        (438, 180, 18, 36),
        (458, 196, 20, 20),
    ]
    parts = []
    ground_y = 216
    for i, (x, y, w, h) in enumerate(blocks):
        fill = theme["skyline2"] if i % 3 == 2 else theme["skyline"]
        parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}"/>')
        if w >= 16 and h >= 36:
            # a couple of window slits
            wx, ww, wh = x + 4, 3, 3
            for row in range(2, h - 8, 7):
                for col in range(0, w - 8, 6):
                    parts.append(
                        f'<rect x="{wx + col}" y="{y + row}" width="{ww}" height="{wh}" '
                        f'fill="{theme["scene"]}" opacity=".55"/>'
                    )
    # control-tower beacon on the tall one
    parts.append(
        f'<circle class="beacon" cx="167" cy="154" r="2.4" fill="{theme["beacon"]}"/>'
    )
    parts.append(
        f'<rect x="26" y="{ground_y}" width="466" height="2" fill="{theme["skyline2"]}"/>'
    )
    return "".join(parts)


def sparkline(theme: dict, recent: list[int]) -> str:
    """14-day activity strip along the bottom of the flight log."""
    n = len(recent)
    if n == 0:
        recent = [0] * 14
        n = 14
    max_c = max(recent) or 1
    x0, y_base, max_h, bw, gap = 538, 268, 28, 12, 6
    total_w = n * bw + (n - 1) * gap
    # right-align inside the panel
    x0 = 800 - total_w
    parts = [f'<text class="cap" x="538" y="232">LAST {n} DAYS</text>']
    for i, c in enumerate(recent):
        h = 4 if c == 0 else 6 + round((c / max_c) * (max_h - 6))
        x = x0 + i * (bw + gap)
        y = y_base - h
        fill = theme["barEmpty"] if c == 0 else theme["barFill"]
        opacity = "1" if c == 0 else f"{0.45 + 0.55 * (c / max_c):.2f}"
        cls = "bar-now" if i == n - 1 and c else "bar"
        delay = f"{i * 0.06:.2f}"
        parts.append(
            f'<rect class="{cls}" x="{x}" y="{y}" width="{bw}" height="{h}" rx="2" '
            f'fill="{fill}" opacity="{opacity}" style="animation-delay:{delay}s"/>'
        )
    return "".join(parts)


def draw(theme: dict, st: dict) -> str:
    pill_fg, pill_bg = pill_theme(theme, st["status"])
    css = (
        CSS.replace("@CYCLEs", f"{CYCLE:g}")
        .replace("@SOFT", theme["soft"])
        .replace("@INK", theme["ink"])
        .replace("@LIVE", theme["live"])
        .replace("@MUTED", theme["muted"])
        .replace("@PILLFG", pill_fg)
        .replace("@TERMFG", theme["termFg"])
        .replace("@TERMACENT", theme["termAccent"])
        .replace("\n", "")
    )
    status = st["status"]
    pill_w = max(86, 18 + len(status) * 8)
    pill_x = 534
    title = (
        f"Raihan Khan — product and AI engineer. Live flight-log card: "
        f"{comma(st['this_week'])} contributions this week, {st['streak']} day streak, "
        f"{comma(st['active_days'])} active days, {comma(st['total_year'])} in the past year. "
        f"Status {status}."
    )

    rows = [
        ("THIS WEEK", comma(st["this_week"])),
        ("STREAK", f"{st['streak']}d"),
        ("ACTIVE DAYS", comma(st["active_days"])),
        ("PAST YEAR", comma(st["total_year"])),
    ]

    b: list[str] = []
    # card chrome
    b.append(
        f'<rect x="3.5" y="5.5" width="823" height="291" rx="16" fill="{theme["shadow"]}" opacity=".18"/>'
        f'<rect x=".5" y=".5" width="829" height="299" rx="16" fill="{theme["card"]}" '
        f'stroke="{theme["edge"]}" stroke-width="1"/>'
    )

    # left window
    b.append(
        f'<rect x="14" y="14" width="492" height="272" rx="12" fill="{theme["panel"]}" '
        f'stroke="{theme["panelEdge"]}"/>'
        f'<rect x="14" y="14" width="492" height="34" rx="12" fill="{theme["chrome"]}"/>'
        f'<rect x="14" y="36" width="492" height="12" fill="{theme["chrome"]}"/>'
        f'<line x1="14" y1="48" x2="506" y2="48" stroke="{theme["panelEdge"]}"/>'
    )
    # macOS dots
    for cx, col in ((32, "#FF5F57"), (46, "#FEBC2E"), (60, "#28C840")):
        b.append(f'<circle cx="{cx}" cy="31" r="4.2" fill="{col}"/>')
    b.append('<text class="flt" x="78" y="35">RK-26 · CCU → INTERNET</text>')
    # live indicator
    b.append(
        f'<circle class="ring" cx="490" cy="31" r="7" fill="{theme["live"]}" opacity=".35"/>'
        f'<circle class="dot" cx="490" cy="31" r="3.4" fill="{theme["live"]}"/>'
        f'<text class="live" x="402" y="35">LIVE</text>'
    )

    # scene
    b.append(
        f'<defs>'
        f'<clipPath id="scene"><rect x="15" y="49" width="490" height="167" rx="0"/></clipPath>'
        f'<pattern id="grid" width="18" height="18" patternUnits="userSpaceOnUse">'
        f'<path d="M 18 0 L 0 0 0 18" fill="none" stroke="{theme["grid"]}" stroke-width=".6"/>'
        f'</pattern>'
        f'</defs>'
        f'<g clip-path="url(#scene)">'
        f'<rect x="15" y="49" width="490" height="167" fill="{theme["scene"]}"/>'
        f'<rect x="15" y="49" width="490" height="167" fill="url(#grid)" opacity=".7"/>'
        # faint radar rings from CCU
        f'<circle cx="86" cy="198" r="36" fill="none" stroke="{theme["grid"]}" stroke-width="1" opacity=".9"/>'
        f'<circle cx="86" cy="198" r="72" fill="none" stroke="{theme["grid"]}" stroke-width="1" opacity=".55"/>'
        f'<circle cx="86" cy="198" r="108" fill="none" stroke="{theme["grid"]}" stroke-width="1" opacity=".3"/>'
        + skyline(theme)
        + f'<path class="route" d="M 86 160 C 175 70, 315 62, 448 150" fill="none" '
        f'stroke="{theme["route"]}" stroke-width="1.4" opacity=".75"/>'
        # origin / dest pins
        f'<circle cx="86" cy="160" r="3.2" fill="{theme["pin"]}"/>'
        f'<circle cx="86" cy="160" r="6" fill="none" stroke="{theme["pin"]}" stroke-width="1"/>'
        f'<text class="pin" x="58" y="144">CCU</text>'
        f'<circle cx="448" cy="150" r="3.2" fill="{theme["pin"]}"/>'
        f'<circle cx="448" cy="150" r="6" fill="none" stroke="{theme["pin"]}" stroke-width="1"/>'
        f'<text class="pin" x="436" y="138">NET</text>'
        # contrail, then a geometric paper plane riding the holding pattern
        f'<circle class="trail" cx="0" cy="0" r="2.4" fill="{theme["route"]}"/>'
        f'<circle class="trail trail2" cx="0" cy="0" r="2.1" fill="{theme["route"]}"/>'
        f'<circle class="trail trail3" cx="0" cy="0" r="1.8" fill="{theme["route"]}"/>'
        f'<g class="plane">'
        f'<path d="M-22 1 L30 0 L-14 13 L-4 1 Z" fill="{theme["plane"]}"/>'
        f'<path d="M-4 1 L30 0 L-14 13 Z" fill="{theme["accent"]}" opacity=".35"/>'
        f'<path d="M-22 1 L-4 1 L-14 13" fill="{theme["plane"]}" opacity=".55"/>'
        f'</g>'
        f'</g>'
    )

    # terminal / flap readout
    b.append(
        f'<rect x="26" y="224" width="468" height="50" rx="8" fill="{theme["termBg"]}"/>'
        f'<text class="prompt" x="42" y="254">&gt;</text>'
    )
    for i, line in enumerate(LINES):
        b.append(
            f'<text class="term line{i}" x="64" y="254">{esc(line)}</text>'
        )
    b.append(
        f'<rect class="cursor" x="51" y="244" width="1.6" height="13" rx=".6" fill="{theme["termAccent"]}"/>'
    )

    # divider
    b.append(f'<line x1="514" y1="28" x2="514" y2="272" stroke="{theme["edge"]}"/>')

    # right flight log
    b.append('<text class="hdr" x="534" y="36">FLIGHT LOG // LIVE</text>')
    b.append(
        f'<rect x="{pill_x}" y="46" width="{pill_w}" height="20" rx="10" fill="{pill_bg}" '
        f'stroke="{pill_fg}" stroke-width=".8"/>'
        f'<text class="pill" x="{pill_x + pill_w / 2}" y="60" text-anchor="middle">{esc(status)}</text>'
    )

    for i, (label, value) in enumerate(rows):
        y = 92 + i * 34
        b.append(f'<text class="k" x="534" y="{y}">{label}</text>')
        b.append(f'<text class="v" x="800" y="{y}" text-anchor="end">{esc(value)}</text>')
        if i < len(rows) - 1:
            b.append(
                f'<line x1="534" y1="{y + 12}" x2="800" y2="{y + 12}" stroke="{theme["rowLine"]}"/>'
            )

    b.append(sparkline(theme, st["recent"]))

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
        f'viewBox="0 0 {W} {H}" role="img" aria-label="{esc(title)}">'
        f'<title>{esc(title)}</title>'
        f'<style>{css}</style>'
        f'{"".join(b)}'
        f"</svg>\n"
    )


if __name__ == "__main__":
    st = stats(calendar())
    for name, theme in THEMES.items():
        path = os.path.join(HERE, f"card-{name}.svg")
        with open(path, "w", encoding="utf-8") as f:
            f.write(draw(theme, st))
    print(
        f"this_week {st['this_week']}, streak {st['streak']}, "
        f"active_days {st['active_days']}, total_year {st['total_year']}, "
        f"status {st['status']}"
    )
