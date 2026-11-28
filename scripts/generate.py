#!/usr/bin/env python3
"""Build the terminal-style profile cards from live GitHub data.

Standard library only, so the GitHub Action needs no installs.
    GH_TOKEN=<token> python scripts/generate.py
Writes assets/contributions.svg, neofetch.svg and stack.svg.
"""
import base64
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.request
from collections import OrderedDict
from html import escape
from pathlib import Path

USER = os.environ.get("GH_USER", "parag8487")
TOKEN = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
ASSETS = Path(__file__).resolve().parent.parent / "assets"

# ---------------------------------------------------------------- your content
STACK = [  # mirrors the Technical Skills section of the resume
    ("languages", ["Python", "TypeScript", "JavaScript", "Go", "Java", "SQL"]),
    ("frontend", ["React", "Next.js", "Vue", "Tailwind CSS"]),
    ("backend", ["Node.js", "Express", "FastAPI", "Flask", "WebSockets"]),
    ("data", ["PostgreSQL", "MySQL", "MongoDB", "Redis", "Supabase"]),
    ("devops", ["Docker", "Kubernetes", "GitHub Actions", "Jenkins", "AWS", "GCP"]),
    ("security", ["OPA / Rego", "OAuth / OIDC"]),
    ("ai", ["Claude Code", "multi-agent systems", "MCP", "Gemini", "Genkit", "Gemini Nano"]),
]

ICONS = {  # skill -> Simple Icons slug; skills not listed get a small monogram box
    "Python": "python", "TypeScript": "typescript", "JavaScript": "javascript", "Go": "go", "Java": "openjdk",
    "SQL": "postgresql", "React": "react", "Next.js": "nextdotjs", "Vue": "vuedotjs", "Tailwind CSS": "tailwindcss",
    "Node.js": "nodedotjs", "Express": "express", "FastAPI": "fastapi", "Flask": "flask", "WebSockets": "socketdotio",
    "PostgreSQL": "postgresql", "MySQL": "mysql", "MongoDB": "mongodb", "Redis": "redis", "Supabase": "supabase",
    "Docker": "docker", "Kubernetes": "kubernetes", "GitHub Actions": "githubactions", "Jenkins": "jenkins",
    "GCP": "googlecloud", "OAuth / OIDC": "openid", "Claude Code": "claude", "MCP": "modelcontextprotocol",
    "Gemini": "googlegemini", "Genkit": "firebase", "Gemini Nano": "googlegemini",
}

NEOFETCH = [  # (key, value). Live values ({uptime}, {languages}) are filled in at build time.
    ("Name", "Parag Mohare"),
    ("Role", "Software Engineer · Full Stack · DevOps"),
    ("Location", "Thane, India"),
    ("Education", "B.E. Computer Engineering, 2027"),
    ("Uptime", "{uptime} on GitHub"),
    ("Languages", "{languages}"),
    ("Interests", "cloud · automation · SRE"),
]
CONTACT = [
    ("GitHub", "github.com/parag8487"),
    ("Website", "paragmohare.pages.dev"),
    ("LinkedIn", "in/paragmohare"),
]

# ---------------------------------------------------------------- design tokens
W = 840
FONT = "JB,ui-monospace,SFMono-Regular,'SF Mono',Menlo,Consolas,monospace"
CW = 0.6  # JetBrains Mono advance width, in em
BG, BAR, BORDER, RULE = "#0d1117", "#161b22", "#30363d", "#21262d"
TEXT, SOFT, MUTED = "#e6edf3", "#c9d1d9", "#7d8590"
ARCH = "#1793d1"  # blue, the single accent
ARCH_LT = "#5cb8ea"
LEVELS = ["#161b22", "#0b3350", "#0f5583", "#1580bf", "#4fb3ea"]  # heatmap, in the accent blue
PALETTE = ["#21262d", "#f85149", "#3fb950", "#d29922", "#1793d1", "#bc8cff", "#39c5cf", "#e6edf3"]
RAMP = " .,:;-=+*cxoO#%@"  # must match scripts/make_ascii.py and fonts/glyphs.json


def _font_css() -> str:
    css = ""
    for weight in (400, 700):
        f = ASSETS / "fonts" / f"jbm-{weight}.woff2"
        if f.exists():
            b64 = base64.b64encode(f.read_bytes()).decode()
            css += (f"@font-face{{font-family:JB;font-weight:{weight};"
                    f"src:url(data:font/woff2;base64,{b64}) format('woff2')}}")
    return css


FONT_CSS = _font_css()

QUERY = """
query($login: String!) {
  user(login: $login) {
    createdAt
    contributionsCollection {
      totalCommitContributions totalPullRequestContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      nodes { languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
        edges { size node { name color } } } }
    }
  }
}"""


# ---------------------------------------------------------------- data
def api(url: str, payload: dict | None = None) -> dict:
    if not TOKEN:
        sys.exit("Set GH_TOKEN (or GITHUB_TOKEN) to call the GitHub API.")
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode() if payload else None,
        headers={"Authorization": f"bearer {TOKEN}", "User-Agent": "profile-cards",
                 "Accept": "application/vnd.github+json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def fetch() -> dict:
    body = api("https://api.github.com/graphql", {"query": QUERY, "variables": {"login": USER}})
    if "errors" in body:
        sys.exit(f"GitHub API error: {body['errors']}")
    return body["data"]["user"]


def calendar_stats(cal: dict) -> dict:
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    best = run = 0
    for d in days:
        run = run + 1 if d["contributionCount"] else 0
        best = max(best, run)
    return {"days": days, "active": sum(1 for d in days if d["contributionCount"]), "best": best}


# ---------------------------------------------------------------- primitives
def t(x, y, s, size=11, fill=TEXT, weight=400, anchor="start", extra=""):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" font-weight="{weight}" '
            f'text-anchor="{anchor}" {extra}>{escape(str(s))}</text>')


def wrap(text: str, width: int) -> list:
    lines, cur = [], ""
    for word in text.split():
        if cur and len(cur) + 1 + len(word) > width:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    return lines + [cur] if cur else lines


def window(w, h, title, body, left="", css=""):
    """A Linux terminal window: title bar with the title centred, a small prompt
    icon on the left and minimise / maximise / close controls on the right."""
    bar = 34
    user, _, path = title.partition(":")
    head = (f'<tspan fill="{SOFT}" font-weight="700">{escape(user)}</tspan><tspan fill="{MUTED}">:{escape(path)}</tspan>'
            if path else f'<tspan fill="{MUTED}">{escape(title)}</tspan>')
    cx, cy = w - 22, bar / 2
    ctl = f'stroke="{MUTED}" stroke-width="1.3" fill="none" stroke-linecap="round"'
    controls = (f'<line x1="{cx - 56}" y1="{cy + 4}" x2="{cx - 46}" y2="{cy + 4}" {ctl}/>'
                f'<rect x="{cx - 32}" y="{cy - 5}" width="10" height="10" rx="1.5" {ctl}/>'
                f'<path d="M{cx - 5} {cy - 5}l10 10M{cx + 5} {cy - 5}l-10 10" {ctl}/>')
    icon = left or (f'<rect x="14.5" y="{cy - 7.5}" width="20" height="15" rx="3" {ctl}/>'
                    f'<path d="M19 {cy - 3}l3.5 3-3.5 3M25 {cy + 3}h5" {ctl}/>')
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="{FONT}">
<style>{FONT_CSS}{css}</style>
<clipPath id="win"><rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="10"/></clipPath>
<g clip-path="url(#win)"><rect width="{w}" height="{h}" fill="{BG}"/><rect width="{w}" height="{bar}" fill="{BAR}"/></g>
<line x1="0" y1="{bar + .5}" x2="{w}" y2="{bar + .5}" stroke="{BORDER}"/>
<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="10" fill="none" stroke="{BORDER}"/>
{icon}
<text x="{w / 2:.1f}" y="{cy + 4}" font-size="11" text-anchor="middle">{head}</text>
{controls}
{body}
</svg>
"""


def tag(x, y, label, mark="", mark_color=ARCH_LT):
    """Flat, square-ish tag: no outline, subtle fill, optional coloured leading mark."""
    size = 10.5
    text_w = len(label) * size * CW + (len(mark) + 1) * size * CW * bool(mark)
    w = text_w + 16
    out = f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="22" rx="4" fill="#ffffff" fill-opacity=".06"/>'
    tx = x + 8
    if mark:
        out += t(tx, y + 15, mark, size, mark_color, 700)
        tx += (len(mark) + 1) * size * CW
    return out + t(tx, y + 15, label, size, SOFT), w


def prompt(x, y, cmd, size=12):
    return (f'<text x="{x}" y="{y}" font-size="{size}"><tspan fill="{ARCH}" font-weight="700">{USER}</tspan>'
            f'<tspan fill="{MUTED}">@</tspan><tspan fill="{ARCH}" font-weight="700">norti</tspan>'
            f'<tspan fill="{MUTED}"> ~ $ </tspan><tspan fill="{TEXT}">{escape(cmd)}</tspan></text>')


BLINK = ".cur{animation:blink 1.1s steps(1) infinite}@keyframes blink{50%{opacity:0}}"

# Page-load reveal: content settles in from the top like dust. Four drift
# directions (d0-d3) are mixed so neighbouring pieces arrive slightly apart.
# Plays once per load; visitors who ask for reduced motion see it static.
DUST = (
    ".d0,.d1,.d2,.d3{animation:.9s cubic-bezier(.16,.84,.3,1) both}"
    ".rise{animation:rise .7s cubic-bezier(.16,.84,.3,1) both}"
    ".d0{animation-name:d0}.d1{animation-name:d1}.d2{animation-name:d2}.d3{animation-name:d3}"
    "@keyframes d0{0%{opacity:0;transform:translate(-4px,-11px)}55%{opacity:.8}100%{opacity:1;transform:none}}"
    "@keyframes d1{0%{opacity:0;transform:translate(3px,-8px)}55%{opacity:.8}100%{opacity:1;transform:none}}"
    "@keyframes d2{0%{opacity:0;transform:translate(-1px,-14px)}55%{opacity:.8}100%{opacity:1;transform:none}}"
    "@keyframes d3{0%{opacity:0;transform:translate(5px,-6px)}55%{opacity:.8}100%{opacity:1;transform:none}}"
    "@keyframes rise{0%{opacity:0;transform:translateY(-6px)}100%{opacity:1;transform:none}}"
    "@media (prefers-reduced-motion:reduce){.d0,.d1,.d2,.d3,.rise{animation:none}}"
)


def reveal(el: str, ms: float, cls: str = "rise") -> str:
    return f'<g class="{cls}" style="animation-delay:{ms:.0f}ms">{el}</g>'


def drift(i: int, j: int) -> int:
    """Deterministic pseudo-random drift group (0-3), so daily rebuilds don't churn."""
    return (i * 7919 + j * 104729 + (i * j) % 13) % 4


# ---------------------------------------------------------------- contributions
def contributions_svg(cal: dict) -> str:
    weeks = cal["weeks"]
    days = [d for w in weeks for d in w["contributionDays"]]
    nonzero = sorted(d["contributionCount"] for d in days if d["contributionCount"])
    q = [nonzero[int(len(nonzero) * f)] for f in (0.25, 0.5, 0.75)] if nonzero else [1, 2, 3]
    level = lambda n: 0 if n == 0 else 1 + sum(n > v for v in q)

    step, cell = 14, 11
    grid_w = len(weeks) * step - 3
    left = (W - grid_w) // 2 + 12
    top = 76
    out, last_month, last_x = [], None, -99
    for wi, week in enumerate(weeks):
        x = left + wi * step
        first = dt.date.fromisoformat(week["contributionDays"][0]["date"])
        if first.month != last_month:
            if x - last_x >= 26:
                out.append(t(x, top - 10, first.strftime("%b"), 10, MUTED))
                last_x = x
            last_month = first.month
        for d in week["contributionDays"]:
            wd = (dt.date.fromisoformat(d["date"]).weekday() + 1) % 7  # Sunday = 0
            n = d["contributionCount"]
            delay = 150 + wd * 120 + wi * 5 + drift(wi, wd) * 45
            out.append(f'<rect class="d{drift(wi, wd)}" style="animation-delay:{delay}ms" x="{x}" y="{top + wd * step}" '
                       f'width="{cell}" height="{cell}" rx="2" fill="{LEVELS[level(n)]}"><title>{n} on {d["date"]}</title></rect>')
    for row, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        out.append(t(left - 8, top + row * step + 9, name, 10, MUTED, anchor="end"))
    foot = top + 7 * step + 24
    total = f"{cal['totalContributions']:,}"
    legend = (t(left, foot, total, 12, ARCH_LT, 700)
              + t(left + (len(total) + 1) * 12 * CW, foot, "contributions in the last year", 12, SOFT))
    lx = left + grid_w - 5 * step - 34
    legend += t(lx - 6, foot, "Less", 10, MUTED, anchor="end")
    for i, c in enumerate(LEVELS):
        legend += f'<rect x="{lx + i * step}" y="{foot - 10}" width="{cell}" height="{cell}" rx="2" fill="{c}"/>'
    legend += t(lx + 5 * step + 2, foot, "More", 10, MUTED)
    out.append(reveal(legend, 1350))
    return window(W, foot + 22, f"{USER}@norti:~/contributions", "\n".join(out), css=DUST)


# ---------------------------------------------------------------- neofetch
def portrait(x, y, w, h) -> str:
    """Character art of the profile picture: each character is a vector shape
    (outlines from fonts/glyphs.json) painted in the colour of the picture."""
    pp, gp = ASSETS / "portrait.json", ASSETS / "fonts" / "glyphs.json"
    if not (pp.exists() and gp.exists()):
        return t(x + w / 2, y + h / 2, "run scripts/make_ascii.py", 11, MUTED, anchor="middle")
    art, font = json.loads(pp.read_text(encoding="utf-8")), json.loads(gp.read_text(encoding="utf-8"))
    cols, rows = art["cols"], art["rows"]
    cw = min(w / cols, (h / rows) / 1.55)
    lh = cw * 1.55
    ox, oy = x + (w - cols * cw) / 2, y + (h - rows * lh) / 2 + lh * 0.8
    k = (cw / CW) / font["unitsPerEm"]
    step = cw / k
    ids = {ch: f"g{i}" for i, ch in enumerate(RAMP) if ch in font["glyphs"]}
    defs = "".join(f'<path id="{ids[ch]}" d="{font["glyphs"][ch]}"/>' for ch in ids)
    out = []
    for j, (line, colors) in enumerate(zip(art["chars"], art["colors"])):
        groups = {0: [], 1: [], 2: [], 3: []}
        for i, ch in enumerate(line):
            if ch in ids:
                groups[drift(i, j)].append(f'<use href="#{ids[ch]}" x="{i * step:.0f}" fill="#{colors[i * 6:i * 6 + 6]}"/>')
        for b, uses in groups.items():
            if uses:
                inner = f'<g transform="translate({ox:.1f} {oy + j * lh:.1f}) scale({k:.5f} {-k:.5f})">{"".join(uses)}</g>'
                out.append(reveal(inner, PORTRAIT_START + j * PORTRAIT_ROW_MS + b * 70, f"d{b}"))
    return f"<defs>{defs}</defs>" + "".join(out)


PORTRAIT_START, PORTRAIT_ROW_MS = 120, 26


def neofetch_svg(user: dict) -> str:
    cc = user["contributionsCollection"]
    cal = cc["contributionCalendar"]
    st = calendar_stats(cal)
    langs = {}
    for repo in user["repositories"]["nodes"]:
        for e in repo["languages"]["edges"]:
            langs[e["node"]["name"]] = langs.get(e["node"]["name"], 0) + e["size"]
    top_langs = [n for n, _ in sorted(langs.items(), key=lambda kv: -kv[1]) if n not in ("HTML", "CSS")][:4]
    created = dt.datetime.fromisoformat(user["createdAt"].replace("Z", "+00:00"))
    months = (dt.datetime.now(dt.timezone.utc) - created).days * 12 // 365
    uptime = f"{months // 12} years, {months % 12} months" if months >= 12 else f"{months} months"
    live = {"uptime": uptime, "languages": ", ".join(top_langs)}

    H = 456
    out = [portrait(22, 50, 330, H - 98)]
    x0, x1 = 382, W - 26
    size = 11.5
    width = int((x1 - x0) / (size * CW))
    y = 70

    def rowtext(key, value, n):
        value = str(value)
        dots = "." * max(2, n - len(key) - len(value) - 4)
        return (f'<tspan fill="{ARCH}">› </tspan><tspan fill="{ARCH_LT}" font-weight="700">{escape(key)}</tspan>'
                f'<tspan fill="#3b434d"> {dots} </tspan><tspan fill="{TEXT}">{escape(value)}</tspan>')

    def heading(label):
        nonlocal y
        rule = "─" * (width - len(label) - 1)
        out.append(f'<text x="{x0}" y="{y}" font-size="{size}"><tspan fill="{ARCH_LT}" font-weight="700">{escape(label)}</tspan>'
                   f'<tspan fill="{BORDER}"> {rule}</tspan></text>')
        y += 21

    def row(key, value):
        nonlocal y
        out.append(f'<text x="{x0}" y="{y}" font-size="{size}" xml:space="preserve">{rowtext(key, value, width)}</text>')
        y += 19

    def pair(k1, v1, k2, v2):
        nonlocal y
        half = (width - 3) // 2
        out.append(f'<text x="{x0}" y="{y}" font-size="{size}" xml:space="preserve">{rowtext(k1, v1, half)}'
                   f'<tspan fill="{BORDER}"> │ </tspan>{rowtext(k2, v2, half)}</text>')
        y += 19

    out.append(f'<text x="{x0}" y="{y}" font-size="13" font-weight="700"><tspan fill="{ARCH_LT}">{USER}</tspan>'
               f'<tspan fill="{MUTED}">@</tspan><tspan fill="{ARCH_LT}">norti</tspan></text>')
    y += 10
    out.append(f'<line x1="{x0}" y1="{y}" x2="{x0 + len(f"{USER}@norti") * 13 * CW:.0f}" y2="{y}" stroke="{ARCH}" stroke-width="1.5"/>')
    y += 22
    for k, v in NEOFETCH:
        row(k, v.format(**live))
    y += 10
    heading("Contact")
    for k, v in CONTACT:
        row(k, v)
    y += 10
    heading("GitHub Stats")
    pair("Repos", user["repositories"]["totalCount"], "Commits", f"{cc['totalCommitContributions']:,}")
    pair("Contribs", f"{cal['totalContributions']:,}", "Active days", st["active"])
    pair("PRs", cc["totalPullRequestContributions"], "Best streak", f"{st['best']}d")
    y += 12
    for i, c in enumerate(PALETTE):
        out.append(f'<rect x="{x0 + i * 26}" y="{y - 10}" width="22" height="12" rx="2" fill="{c}"/>')

    cmd = f"{USER}@norti ~ $ neofetch "
    out.append(prompt(22, H - 18, "neofetch", 11.5)
               + f'<rect class="cur" x="{22 + len(cmd) * 11.5 * CW:.1f}" y="{H - 28}" width="7" height="13" fill="{SOFT}"/>')
    pj = ASSETS / "portrait.json"
    art_rows = json.loads(pj.read_text(encoding="utf-8"))["rows"] if pj.exists() else 0
    done = PORTRAIT_START + art_rows * PORTRAIT_ROW_MS + 3 * 70 + 300
    out = [out[0]] + [reveal(el, 300 + i * 70) for i, el in enumerate(out[1:-1])] + [reveal(out[-1], done)]
    return window(W, H, f"{USER}@norti:~", "\n".join(out), css=BLINK + DUST)


# ---------------------------------------------------------------- stack
def _icons() -> dict:
    f = ASSETS / "icons.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def logo(name, x, y, size, icons):
    """Brand logo in its own colour (near-black brands drawn light so they show
    on the dark card); a monogram box when there is no logo."""
    slug = ICONS.get(name)
    if slug not in icons:
        letters = "".join(w[0] for w in re.split(r"[ /]+", name) if w)[:2].upper()
        return (f'<rect x="{x + .5}" y="{y + .5}" width="{size - 1}" height="{size - 1}" rx="3" fill="none" stroke="{MUTED}"/>'
                + t(x + size / 2, y + size * 0.7, letters, size * 0.46, MUTED, 700, "middle"))
    h = icons[slug]["hex"]
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    fill = SOFT if 0.299 * r + 0.587 * g + 0.114 * b < 70 else f"#{h}"
    return f'<path transform="translate({x} {y}) scale({size / 24:.4f})" d="{icons[slug]["d"]}" fill="{fill}"/>'


def stack_svg() -> str:
    icons = _icons()
    out = [reveal(prompt(24, 66, "ls ~/stack"), 100)]
    y, h = 88, 34
    for r, (key, items) in enumerate(STACK):
        row_ms = 250 + r * 150  # groups settle top to bottom
        out.append(reveal(t(28, y + 22, key, 11.5, ARCH_LT, 700), row_ms))
        x = 130
        for i, name in enumerate(items):
            w = 12 + 16 + 8 + len(name) * 11 * CW + 14
            if x + w > W - 22:  # wrap onto a second line within the same group
                x, y = 130, y + 42
            tile = (f'<rect x="{x + .5:.1f}" y="{y + .5}" width="{w:.1f}" height="{h}" rx="8" fill="{BAR}" stroke="{BORDER}"/>'
                    + logo(name, x + 12, y + (h - 16) / 2, 16, icons)
                    + t(x + 36, y + h / 2 + 4.5, name, 11, TEXT))
            out.append(reveal(tile, row_ms + 80 + i * 55, f"d{drift(i, r)}"))
            x += w + 8
        y += 44
    return window(W, y + 14, f"{USER}@norti:~/stack", "\n".join(out), css=DUST)


def main() -> None:
    user = fetch()
    files = {
        "contributions.svg": contributions_svg(user["contributionsCollection"]["contributionCalendar"]),
        "neofetch.svg": neofetch_svg(user),
        "stack.svg": stack_svg(),
    }
    for name, content in files.items():
        (ASSETS / name).write_text(content, encoding="utf-8")
    print(f"wrote {len(files)} cards to assets/")


if __name__ == "__main__":
    main()
