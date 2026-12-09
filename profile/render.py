#!/usr/bin/env python3
"""
profile/render.py  -  generates every animated SVG card for the profile README.

    GITHUB_TOKEN=...  python profile/render.py        # live data (GraphQL)
    STATIC=1          python profile/render.py        # final frame, no animation

Everything is sandbox-safe for GitHub's <img> renderer: no JavaScript, one inline
<style> block (CSS keyframes) + SMIL, fonts subset to the exact glyphs of each card and
embedded as base64 WOFF, text widths measured from the font's hmtx table.
"""
import base64, datetime as dt, html, io, json, math, os, random, re, sys
import urllib.request
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
OUT = HERE / "cards"
STATIC = os.environ.get("STATIC") == "1"
TOKEN = os.environ.get("GITHUB_TOKEN", "")

# --------------------------------------------------------------------------- config
CFG = {
    "name": "Ritik Rai",
    "user": "ritikrai-dev",
    "roles": ["Full Stack MERN Developer", "React.js Enthusiast", "Open Source Contributor", "Software Developer"],
    "location": "Maharashtra, India",                      # TODO: confirm
    "college": "B.Sc. Computer Science · Mumbai University",  # TODO: add years e.g. "2023 – 2026"
    "learning": "System Design · Backend · Cloud Deployment",
    "status": "open to work",
    "orbit": ["javascript", "react", "nodedotjs", "mongodb", "express", "tailwindcss", "git", "python"],
    "chat": [
        ("who are you?", "Ritik Rai. A Full Stack MERN developer and B.Sc. Computer Science student at Mumbai University."),
        ("what do you build?", "Production-ready apps with auth, REST APIs and dashboards. ExpenseX is my favourite so far."),
        ("what's your stack?", "MongoDB, Express, React and Node. Tailwind for the UI, Git and Postman every single day."),
        ("learning right now?", "System design, advanced backend, cloud deployment and a steady stream of DSA problems."),
    ],
    "rings": [
        ("LANGUAGES + FRONTEND", "tan", ["javascript", "typescript", "python", "html5", "css3", "react", "tailwindcss", "bootstrap", "vite",]),
        ("BACKEND + DATA", "sage", ["nodedotjs", "express", "mongodb", "mysql", "postgresql", "jsonwebtokens", "socketdotio", "redis", "firebase", "mongoose", "postman", "axios"]),
        ("TOOLS + CLOUD", "butter", ["git", "github", "visualstudiocode", "figma", "vercel", "netlify", "npm", "jest", "cloudinary",]),
    ],
    # TODO: replace the counts with your real numbers
    # "platforms": [
    #     dict(name="LeetCode", slug="leetcode", color="tan", value="150+", unit="problems solved", prog=0.30, handle="ritikrai-dev", url="https://leetcode.com/u/ritikrai-dev/"),
    #     dict(name="CodeChef", slug="codechef", color="blush", value="100+", unit="problems solved", prog=0.20, handle="ritikrai-dev", url="https://www.codechef.com/users/ritikrai-dev"),
    #     dict(name="GeeksforGeeks", slug="geeksforgeeks", color="sage", value="150+", unit="problems solved", prog=0.30, handle="ritikrai-dev", url="https://www.geeksforgeeks.org/user/ritikrai-dev/"),
    #     dict(name="HackerRank", slug="hackerrank", color="butter", value="5", unit="badges earned", prog=0.50, handle="ritikrai-dev", url="https://www.hackerrank.com/profile/ritikrai-dev"),
    # ],
    # TODO: confirm repo names
    "projects": [
        dict(repo="ExpenseX", color="tan", url="https://github.com/ritikrai-dev/ExpenseX",
             desc="Production-ready MERN finance manager with JWT auth, an analytics dashboard, AI insights and PDF, Excel and JSON exports.",
             tech=["react", "nodedotjs", "express", "mongodb", "jsonwebtokens", "tailwindcss"]),
        dict(repo="Recipe-Master", color="blush", url="https://github.com/ritikrai-dev/Recipe-Master",
             desc="AI-powered recipe discovery application built with React, with a clean and responsive interface.",
             tech=["react", "javascript", "css3"]),
        dict(repo="Notes-App", color="sage", url="https://github.com/ritikrai-dev/notes-app",
             desc="Responsive React notes application with instant search and full CRUD functionality.",
             tech=["react", "javascript", "html5"]),
        dict(repo="Hangman-Game", color="butter", url="https://github.com/ritikrai-dev/Hangman-game",
             desc="Interactive React-based word guessing game with a playful, responsive interface.",
             tech=["react", "javascript", "css3"]),
    ],
    "links": [
        ("Email", "gmail", "mailto:cs.ritikrai@gmail.com"),
        ("LinkedIn", "linkedin", "https://linkedin.com/in/ritikrai-dev"),
        # ("LeetCode", "leetcode", "https://leetcode.com/u/ritikrai-dev/"),
        # ("CodeChef", "codechef", "https://www.codechef.com/users/ritikrai-dev"),
        # ("GeeksforGeeks", "geeksforgeeks", "https://www.geeksforgeeks.org/user/ritikrai-dev/"),
        # ("HackerRank", "hackerrank", "https://www.hackerrank.com/profile/ritikrai-dev"),
        ("Portfolio", "globe", "https://ritikrai-dev.github.io/portfolio/"),
    ],
    "footer": "Thanks for stopping by — let's build something that scales.",
}

C = dict(bg="#0F1012", line="#26292E", text="#F3EEE6", mute="#A29C94", tan="#FF8A3D", butter="#FFD45C",
         sage="#8FD694", blush="#FF9EB1", ink="#14110D", panel="#17191C")
HEAT = ["#1C1E22", "#2E4429", "#4C7A38", "#8FD694", "#FFD45C", "#FF8A3D"]

# --------------------------------------------------------------------------- small utils
def r(v, n=2):
    s = f"{v:.{n}f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s

def esc(s):
    return html.escape(str(s), quote=True)

def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))

def rgb_hex(t):
    return "#%02X%02X%02X" % tuple(max(0, min(255, int(round(v)))) for v in t)

def mix(a, b, t):
    A, B = hex_rgb(a), hex_rgb(b)
    return rgb_hex([A[i] + (B[i] - A[i]) * t for i in range(3)])

def lum(h):
    R, G, B = [v / 255 for v in hex_rgb(h)]
    return 0.2126 * R + 0.7152 * G + 0.0722 * B

def on_cream(h):          # logos on cream balls: darken very light brand colours
    return mix(h, "#000000", 0.5) if lum(h) > 0.62 else h

def on_dark(h):           # logos on charcoal: lift very dark brand colours
    return mix(h, "#F3EEE6", 0.55) if lum(h) < 0.33 else h

def S(x):                 # SMIL only when animating
    return "" if STATIC else x

def fnum(n):
    return f"{int(n):,}"

def short(n):
    n = int(n)
    return f"{n/1000:.1f}k".replace(".0k", "k") if n >= 10000 else f"{n:,}"

# --------------------------------------------------------------------------- fonts
FONT_FILES = {
    "f5": ("B5", 500, "bricolage-grotesque-latin-500-normal.woff"),
    "f7": ("B7", 700, "bricolage-grotesque-latin-700-normal.woff"),
    "f8": ("B8", 800, "bricolage-grotesque-latin-800-normal.woff"),
    "fm": ("FM", 400, "fragment-mono-latin-400-normal.woff"),
}

class Font:
    def __init__(self, path):
        self.path = path
        tt = TTFont(path)
        self.upm = tt["head"].unitsPerEm
        self.cmap = tt.getBestCmap()
        self.hmtx = tt["hmtx"]

    def width(self, text, size):
        total = 0
        for ch in text:
            g = self.cmap.get(ord(ch), ".notdef")
            total += self.hmtx[g][0]
        return total / self.upm * size

    def subset_b64(self, chars):
        font = TTFont(self.path)
        opt = subset.Options()
        opt.layout_features = []          # no kerning/ligatures -> measured widths are exact
        opt.hinting = False
        opt.notdef_outline = False
        sub = subset.Subsetter(opt)
        sub.populate(unicodes=sorted({ord(c) for c in chars} | {32}))
        sub.subset(font)
        font.flavor = "woff"
        buf = io.BytesIO()
        font.save(buf)
        return base64.b64encode(buf.getvalue()).decode()

FONTS = {k: Font(HERE / "fonts" / v[2]) for k, v in FONT_FILES.items()}

def tw(text, f, size):
    return FONTS[f].width(text, size)

def wrap(text, f, size, maxw):
    lines, cur = [], ""
    for word in text.split():
        t = (cur + " " + word).strip()
        if tw(t, f, size) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines

# --------------------------------------------------------------------------- icons
ICONS = json.loads((HERE / "icons.json").read_text())
ICONS["globe"] = dict(title="Globe", hex="FFD45C", path="M12 1.5A10.5 10.5 0 1 0 12 22.5 10.5 10.5 0 0 0 12 1.5zm0 1.6c.9 0 2.6 2.4 3.2 6.3H8.8C9.4 5.5 11.1 3.1 12 3.1zM8.5 3.7C7.3 5 6.5 7 6.2 9.4H3.4a8.9 8.9 0 0 1 5.1-5.7zm7 0a8.9 8.9 0 0 1 5.1 5.7h-2.8c-.3-2.4-1.1-4.4-2.3-5.7zM3.1 11h3c-.1.6-.1 1.3-.1 2s0 1.4.1 2h-3a8.9 8.9 0 0 1 0-4zm4.6 0h8.6c.1.6.1 1.3.1 2s0 1.4-.1 2H7.7c-.1-.6-.1-1.3-.1-2s0-1.4.1-2zm10.2 0h3a8.9 8.9 0 0 1 0 4h-3c.1-.6.1-1.3.1-2s0-1.4-.1-2zM3.4 16.6h2.8c.3 2.4 1.1 4.4 2.3 5.7a8.9 8.9 0 0 1-5.1-5.7zm5.4 0h6.4c-.6 3.9-2.3 6.3-3.2 6.3s-2.6-2.4-3.2-6.3zm9 0h2.8a8.9 8.9 0 0 1-5.1 5.7c1.2-1.3 2-3.3 2.3-5.7z")

def icon(slug, x, y, size, fill):
    """simple-icons glyph (24x24 box) placed with its top-left at x,y."""
    p = ICONS[slug]["path"]
    return f'<path transform="translate({r(x)} {r(y)}) scale({r(size/24, 4)})" d="{p}" fill="{fill}"/>'

def brand(slug):
    return "#" + ICONS[slug]["hex"]

# --------------------------------------------------------------------------- Card
BASE_CSS = """
text{text-rendering:geometricPrecision;font-kerning:none;font-variant-ligatures:none}
.f5{font-weight:500}.f7{font-weight:700}.f8{font-weight:800}.fm{font-weight:400}
.tb{transform-box:fill-box;transform-origin:center}
"""

class Card:
    def __init__(self, name, w, h, frame=True, sample=False):
        self.name, self.w, self.h, self.frame, self.sample = name, w, h, frame, sample
        self.parts, self.defs, self.css, self.used = [], [], [], {}
        self._n = 0

    def uid(self, p="i"):
        self._n += 1
        return f"{p}{self._n}"

    def add(self, *x):
        self.parts.extend(x)

    def tx(self, x, y, text, f="f7", size=16, fill=C["text"], anchor="start", extra=""):
        self.used.setdefault(f, set()).update(text)
        return (f'<text x="{r(x)}" y="{r(y)}" class="{f}" font-size="{size}" fill="{fill}" '
                f'text-anchor="{anchor}" {extra}>{esc(text)}</text>')

    def t(self, *a, **k):
        self.parts.append(self.tx(*a, **k))

    def svg(self):
        sample_tag = ""
        if self.sample:
            sample_tag = self.tx(self.w - 26, 28, "SAMPLE DATA", "fm", 11, C["butter"], "end", 'opacity=".8"')
        body = "".join(self.parts)
        fonts_css = ""
        for f in sorted(self.used):
            fam, wt, _ = FONT_FILES[f]
            b64 = FONTS[f].subset_b64(self.used[f])
            fonts_css += (f"@font-face{{font-family:'{fam}';font-weight:{wt};"
                          f"src:url(data:font/woff;base64,{b64}) format('woff')}}")
            fb = "ui-monospace,Menlo,monospace" if f == "fm" else "system-ui,Segoe UI,sans-serif"
            fonts_css += f".{f}{{font-family:'{fam}',{fb}}}"
        motion = "*{animation:none!important}" if STATIC else "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
        frame = ""
        if self.frame:
            frame = (f'<rect x=".5" y=".5" width="{self.w-1}" height="{self.h-1}" rx="18" fill="{C["bg"]}" stroke="{C["line"]}"/>')
        return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
                f'width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}" role="img" aria-label="{esc(self.name)}">'
                f'<style>{fonts_css}{BASE_CSS}{"".join(self.css)}{motion}</style>'
                f'<defs>{"".join(self.defs)}</defs>{frame}{body}{sample_tag}</svg>')

def pct(t, total):
    return r(100 * t / total, 3)

def kf(name, stops, extra=""):
    """stops: list of (percent, css-declarations)."""
    s = "".join(f"{r(p, 3)}%{{{d}}}" for p, d in stops)
    return f"@keyframes {name}{{{s}}}"

# --------------------------------------------------------------------------- data
GQL = """
query($login:String!){ user(login:$login){
  name createdAt avatarUrl
  followers{totalCount}
  repositories(ownerAffiliations:OWNER,isFork:false,first:100,orderBy:{field:STARGAZERS,direction:DESC}){
    totalCount nodes{ stargazerCount languages(first:10,orderBy:{field:SIZE,direction:DESC}){ edges{size node{name color}} } } }
  repositoriesContributedTo(first:1,contributionTypes:[COMMIT,ISSUE,PULL_REQUEST,REPOSITORY]){totalCount}
  pullRequests{totalCount}
  issues{totalCount}
  contributionsCollection{ totalCommitContributions restrictedContributionsCount
    contributionCalendar{ totalContributions weeks{ contributionDays{ date contributionCount weekday } } } }
} }"""

LANG_COLORS = {"JavaScript": "#FFD45C", "TypeScript": "#8FD694", "Python": "#FF9EB1", "HTML": "#FF8A3D",
               "CSS": "#C9B8A6", "C++": "#E8A56E", "Java": "#9AD0C2", "Shell": "#7A756D"}
PALETTE = ["#FF8A3D", "#FFD45C", "#8FD694", "#FF9EB1", "#E8A56E", "#C9B8A6"]

def http(url, data=None, headers=None, timeout=25):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "profile-cards/1.0", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()

def sample_calendar(seed=7):
    rnd = random.Random(seed)
    end = dt.date.today()
    start = end - dt.timedelta(days=364)
    start -= dt.timedelta(days=(start.weekday() + 1) % 7)     # back to Sunday
    days, d = [], start
    while d <= end:
        wave = 0.5 + 0.5 * math.sin(d.toordinal() / 9.0)
        c = 0 if rnd.random() > 0.2 + 0.55 * wave else int(rnd.random() ** 2.2 * 14 * (0.4 + wave)) + 1
        days.append((d, c))
        d += dt.timedelta(days=1)
    return days

def weeks_from_days(days):
    weeks, cur = [], []
    for d, c in days:
        if (d.weekday() + 1) % 7 == 0 and cur:
            weeks.append(cur)
            cur = []
        cur.append((d, c))
    if cur:
        weeks.append(cur)
    return weeks

def scrape_calendar(user):
    page = http(f"https://github.com/users/{user}/contributions").decode("utf8", "ignore")
    cells = re.findall(r'data-date="(\d{4}-\d\d-\d\d)"[^>]*?id="(contribution-day-component-\d+-\d+)"', page)
    if not cells:
        cells = [(d, i) for i, d in re.findall(r'id="(contribution-day-component-\d+-\d+)"[^>]*?data-date="(\d{4}-\d\d-\d\d)"', page)]
    tips = dict(re.findall(r'for="(contribution-day-component-\d+-\d+)"[^>]*>\s*(No|\d+) contributions?', page))
    if len(cells) < 300:
        raise RuntimeError("calendar scrape failed")
    out = {}
    for date, cid in cells:
        v = tips.get(cid, "No")
        out[dt.date.fromisoformat(date)] = 0 if v == "No" else int(v)
    return sorted(out.items())

ACH_ALL = [
    ("pull-shark", "Pull Shark"), ("quickdraw", "Quickdraw"), ("yolo", "YOLO"), ("starstruck", "Starstruck"),
    ("galaxy-brain", "Galaxy Brain"), ("pair-extraordinaire", "Pair Extraordinaire"),
    ("arctic-code-vault-contributor", "Arctic Code Vault"), ("mars-2020-contributor", "Mars 2020"),
    ("public-sponsor", "Public Sponsor"), ("heart-on-your-sleeve", "Heart On Your Sleeve"),
    ("open-sourcerer", "Open Sourcerer"), ("highlight", "Highlight"),
]

def scrape_achievements(user):
    page = http(f"https://github.com/{user}?tab=achievements").decode("utf8", "ignore")
    found = {}
    pieces = re.split(r"achievement=", page)[1:]
    for p in pieces:
        slug = re.match(r"([a-z0-9-]+)", p).group(1)
        m = re.search(r"achievement-tier-label[^>]*>\s*x(\d+)", p[:2500])
        tier = int(m.group(1)) if m else 1
        found[slug] = max(tier, found.get(slug, 0))
    return found

def make_avatar(user, name):
    """real avatar if reachable, otherwise a clearly generic placeholder."""
    try:
        raw = http(f"https://avatars.githubusercontent.com/{user}?s=240")
        return Image.open(io.BytesIO(raw)).convert("RGB").resize((240, 240), Image.LANCZOS), True
    except Exception:
        pass
    im = Image.new("RGB", (240, 240))
    px = im.load()
    for y in range(240):
        for x in range(240):
            t = (x * 0.55 + y * 0.45) / 240
            col = hex_rgb(mix("#FF8A3D", "#FFD45C", min(1, t * 1.4))) if t < 0.5 else hex_rgb(mix("#FFD45C", "#8FD694", (t - 0.5) * 2))
            px[x, y] = col
    d = ImageDraw.Draw(im)
    try:
        fnt = ImageFont.load_default(size=104)
    except TypeError:
        fnt = ImageFont.load_default()
    ini = "".join(w[0] for w in name.split()[:2]).upper()
    d.text((120, 124), ini, font=fnt, fill=(20, 17, 13), anchor="mm")
    return im, False

def jpeg_b64(im, size):
    buf = io.BytesIO()
    im.resize((size, size), Image.LANCZOS).save(buf, "JPEG", quality=82)
    return base64.b64encode(buf.getvalue()).decode()

def gh_graphql(user):
    body = json.dumps({"query": GQL, "variables": {"login": user}}).encode()
    res = json.loads(http("https://api.github.com/graphql", body,
                          {"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"}))
    if "errors" in res or not res.get("data", {}).get("user"):
        raise RuntimeError(str(res.get("errors")))
    u = res["data"]["user"]
    cc = u["contributionsCollection"]
    days = [(dt.date.fromisoformat(d["date"]), d["contributionCount"])
            for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    langs = {}
    for repo in u["repositories"]["nodes"]:
        for e in repo["languages"]["edges"]:
            n = e["node"]["name"]
            langs.setdefault(n, [0, e["node"]["color"]])[0] += e["size"]
    created = dt.date.fromisoformat(u["createdAt"][:10])
    return dict(
        name=u["name"] or user, followers=u["followers"]["totalCount"],
        stars=sum(n["stargazerCount"] for n in u["repositories"]["nodes"]),
        repos=u["repositories"]["totalCount"], contributed=u["repositoriesContributedTo"]["totalCount"],
        prs=u["pullRequests"]["totalCount"], issues=u["issues"]["totalCount"],
        commits=cc["totalCommitContributions"] + cc["restrictedContributionsCount"],
        contribs=cc["contributionCalendar"]["totalContributions"], created=created, days=days,
        langs=sorted(((k, v[0]) for k, v in langs.items()), key=lambda x: -x[1]))

def load_data():
    user = CFG["user"]
    D = dict(name=CFG["name"], followers=2, stars=12, repos=14, contributed=5, prs=18, issues=4, commits=146,
             contribs=0, created=dt.date.today() - dt.timedelta(days=500), days=None,
             langs=[("JavaScript", 540), ("CSS", 180), ("HTML", 140), ("Python", 80), ("C++", 60)],
             s_stats=True, s_cal=True, s_ach=True, ach={}, avatar_real=False)
    try:
        if not TOKEN:
            raise RuntimeError("no GITHUB_TOKEN")
        D.update(gh_graphql(user))
        D["s_stats"] = D["s_cal"] = False
        print("data: GitHub GraphQL")
    except Exception as e:
        print(f"data: GraphQL unavailable ({e}); trying the public pages")
        try:
            D["days"] = scrape_calendar(user)
            D["s_cal"] = False
            D["contribs"] = sum(c for _, c in D["days"])
            print("data: public contribution calendar")
        except Exception as e2:
            print(f"data: calendar scrape failed ({e2}); using sample calendar")
    if D["days"] is None:
        D["days"] = sample_calendar()
    if not D["contribs"]:
        D["contribs"] = sum(c for _, c in D["days"][-365:])
    try:
        D["ach"] = scrape_achievements(user)
        D["s_ach"] = False
        print("data: achievements", D["ach"])
    except Exception as e:
        print(f"data: achievements unavailable ({e}); sample")
        D["ach"] = {"pull-shark": 2, "quickdraw": 1, "yolo": 1, "starstruck": 1}
    D["avatar"], D["avatar_real"] = make_avatar(user, D["name"])
    D["weeks"] = weeks_from_days(D["days"])
    D["maxc"] = max([c for _, c in D["days"]] + [1])
    D["years"] = max(0, (dt.date.today() - D["created"]).days / 365.25)
    return D

def level(c, mx):
    if c <= 0:
        return 0
    q = c / mx
    return 1 if q < 0.15 else 2 if q < 0.35 else 3 if q < 0.6 else 4 if q < 0.85 else 5

def streaks(days):
    days = sorted(days)
    longest, run, start, best = 0, 0, None, (None, None)
    for d, c in days:
        if c > 0:
            if run == 0:
                start = d
            run += 1
            if run > longest:
                longest, best = run, (start, d)
        else:
            run = 0
    i = len(days) - 1
    if i >= 0 and days[i][1] == 0:
        i -= 1                                  # today may still be empty
    cur, cend = 0, None
    while i >= 0 and days[i][1] > 0:
        cend = cend or days[i][0]
        cur += 1
        i -= 1
    cstart = days[i + 1][0] if cur else None
    return dict(cur=cur, cur_range=(cstart, cend), longest=longest, long_range=best)

def fdate(d, year=False):
    if d is None:
        return "-"
    s = f"{d.strftime('%b')} {d.day}"
    return s + (f", {d.year}" if year else "")

def rank_of(D):
    raw = D["commits"] + D["prs"] * 3 + D["issues"] * 2 + D["stars"] * 4 + D["followers"] * 3 + D["repos"] + D["contributed"] * 2
    for lab, th in (("S", 3000), ("A+", 1500), ("A", 700), ("A-", 350), ("B+", 150)):
        if raw >= th:
            return lab, raw
    return "B", raw

# =========================================================================== shared widgets
def typewriter(c, key, x, y, texts, size, fill, cur_fill, cycle, hold_frac=0.4):
    """CSS typewriter: a clip rect per text scales in steps(), one block cursor follows."""
    n = len(texts)
    slot = 100 / n
    cur_stops = [(0, "transform:translateX(0)")]
    for k, t in enumerate(texts):
        w, chars = tw(t, "fm", size), max(1, len(t))
        s = k * slot
        a, b, d, e = s + slot * 0.05, s + slot * (0.05 + hold_frac * 0.5), s + slot * 0.82, s + slot * 0.95
        step = f"animation-timing-function:steps({chars},end)"
        clean = [(0, "transform:scaleX(0)"), (a, f"transform:scaleX(0);{step}"), (b, "transform:scaleX(1)"),
                 (d, f"transform:scaleX(1);{step}"), (e, "transform:scaleX(0)"), (100, "transform:scaleX(0)")]
        c.css.append(kf(f"{key}s{k}", clean))
        c.css.append(f".{key}r{k}{{transform-box:fill-box;transform-origin:0 50%;transform:scaleX({1 if k == 0 else 0});"
                     f"animation:{key}s{k} {cycle}s linear infinite}}")
        cid = f"{key}c{k}"
        c.defs.append(f'<clipPath id="{cid}"><rect class="{key}r{k}" x="{r(x)}" y="{r(y - size)}" width="{r(w + 2)}" height="{r(size * 1.5)}"/></clipPath>')
        c.add(f'<g clip-path="url(#{cid})">{c.tx(x, y, t, "fm", size, fill)}</g>')
        cur_stops += [(a, f"transform:translateX(0);{step}"), (b, f"transform:translateX({r(w)}px)"),
                      (d, f"transform:translateX({r(w)}px);{step}"), (e, "transform:translateX(0)")]
    seen, clean = set(), []
    for p, dcl in cur_stops:
        if p not in seen:
            seen.add(p)
            clean.append((p, dcl))
    clean.append((100, "transform:translateX(0)"))
    c.css.append(kf(f"{key}cur", clean))
    w0 = tw(texts[0], "fm", size)
    c.css.append(f".{key}cur{{transform:translateX({r(w0)}px);animation:{key}cur {cycle}s linear infinite}}"
                 f".{key}blink{{animation:blink 1.1s steps(1) infinite}}@keyframes blink{{50%{{opacity:0}}}}")
    cw = size * 0.55
    c.add(f'<g class="{key}cur"><rect class="{key}blink" x="{r(x + 2)}" y="{r(y - size * 0.92)}" width="{r(cw)}" height="{r(size * 1.12)}" rx="2" fill="{cur_fill}"/></g>')

STROKE_ICONS = {
    "pin": '<path d="M12 21s-7-5.6-7-11a7 7 0 0 1 14 0c0 5.4-7 11-7 11z"/><circle cx="12" cy="10" r="2.6"/>',
    "cap": '<path d="M2 9l10-5 10 5-10 5z"/><path d="M6 11.5V16c0 1.5 2.7 3 6 3s6-1.5 6-3v-4.5M22 9v6"/>',
    "book": '<path d="M4 5a2 2 0 0 1 2-2h13v15H6a2 2 0 0 0-2 2z"/><path d="M4 20a2 2 0 0 1 2-2h13"/>',
}

def stroke_icon(name, x, y, size, color, delay=0):
    inner = STROKE_ICONS[name].replace("<path ", '<path pathLength="1" class="draw" ').replace("<circle ", '<circle pathLength="1" class="draw" ')
    return (f'<g transform="translate({r(x)} {r(y)}) scale({r(size / 24, 3)})" fill="none" stroke="{color}" stroke-width="1.9" '
            f'stroke-linecap="round" stroke-linejoin="round" style="--d:{delay}s">{inner}</g>')

DRAW_CSS = (".draw{stroke-dasharray:1;stroke-dashoffset:0;animation:draw 1.4s ease-out both;animation-delay:var(--d,0s)}"
            "@keyframes draw{from{stroke-dashoffset:1}}"
            ".up{animation:up .8s cubic-bezier(.2,.8,.2,1) both;animation-delay:var(--d,0s)}"
            "@keyframes up{from{opacity:0;transform:translateY(14px)}}"
            "@keyframes spin{to{transform:rotate(360deg)}}")

# =========================================================================== 1. header
def card_header(D):
    c = Card("header", 1280, 440, sample=D["s_stats"])
    cx, cy, RA = 235, 222, 88
    c.css.append(DRAW_CSS)
    c.defs.append(f'<clipPath id="avc"><circle cx="{cx}" cy="{cy}" r="{RA}"/></clipPath>')
    c.defs.append('<linearGradient id="rg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#FF8A3D"/>'
                  '<stop offset=".5" stop-color="#FFD45C"/><stop offset="1" stop-color="#8FD694"/></linearGradient>')
    c.defs.append('<linearGradient id="scg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/>'
                  '<stop offset=".5" stop-color="#fff" stop-opacity=".55"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    c.defs.append(f'<radialGradient id="glow" cx="{cx}" cy="{cy}" r="230" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#FF8A3D" stop-opacity=".16"/><stop offset="1" stop-color="#FF8A3D" stop-opacity="0"/></radialGradient>')
    c.add(f'<circle cx="{cx}" cy="{cy}" r="230" fill="url(#glow)"/>')

    css = """
.halo{transform-origin:CXpx CYpx;animation:breathe 6s ease-in-out infinite}
@keyframes breathe{50%{transform:scale(1.04)}}
.bar{transform-origin:CXpx CYpx;animation:barIn .9s cubic-bezier(.2,.8,.2,1) backwards}
@keyframes barIn{from{transform:scale(.5);opacity:0}}
.ring{transform-origin:CXpx CYpx;animation:spin 9s linear infinite}
.orbit{transform-origin:CXpx CYpx;animation:spin 48s linear infinite}
.chip{transform-box:fill-box;transform-origin:center;animation:spinr 48s linear infinite}
@keyframes spinr{to{transform:rotate(-360deg)}}
.t{opacity:0;transform-box:fill-box;transform-origin:center;animation:tile 14s infinite both}
@keyframes tile{0%{opacity:0;transform:translate(var(--dx),var(--dy)) rotate(var(--r))}
4%{opacity:1;transform:translate(var(--dx),var(--dy)) rotate(var(--r));animation-timing-function:cubic-bezier(.15,.8,.25,1)}
30%{opacity:1;transform:none}50%{opacity:1;transform:none}55%{opacity:0;transform:none}80%{opacity:0;transform:none}
86%{opacity:1;transform:none;animation-timing-function:cubic-bezier(.6,0,.9,.4)}
96%{opacity:0;transform:translate(var(--dx),var(--dy)) rotate(var(--r))}100%{opacity:0;transform:translate(var(--dx),var(--dy)) rotate(var(--r))}}
.photo{animation:photo 14s infinite both}
@keyframes photo{0%{opacity:0}34%{opacity:0}50%{opacity:1}80%{opacity:1}86%{opacity:0}100%{opacity:0}}
.scan{opacity:0;animation:scan 14s infinite both}
@keyframes scan{0%,56%{transform:translateY(-40px);opacity:0}58%{opacity:1}72%{transform:translateY(190px);opacity:1}74%,100%{transform:translateY(190px);opacity:0}}
.bub{animation:bob 3.4s ease-in-out infinite}
@keyframes bob{50%{transform:translateY(-5px)}}
.pulse{transform-box:fill-box;transform-origin:center;animation:pulse 1.8s ease-out infinite}
@keyframes pulse{0%{transform:scale(1);opacity:.7}100%{transform:scale(2.6);opacity:0}}
""".replace("CX", str(cx)).replace("CY", str(cy))
    c.css.append(css)

    # ---- halo: 52 weekly bars
    weeks = D["weeks"][-52:]
    sums = [sum(v for _, v in w) for w in weeks]
    mx = max(sums + [1])
    bars = []
    for i, sv in enumerate(sums):
        ang = math.radians(-90 + i * 360 / 52)
        ln = 5 + (sv / mx) * 34
        a, b = 108, 108 + ln
        col = HEAT[max(1, level(sv, mx))] if sv else HEAT[0]
        bars.append(f'<line class="bar" style="animation-delay:{r(i * 0.018)}s" x1="{r(cx + a * math.cos(ang))}" y1="{r(cy + a * math.sin(ang))}" '
                    f'x2="{r(cx + b * math.cos(ang))}" y2="{r(cy + b * math.sin(ang))}" stroke="{col}" stroke-width="4.4" stroke-linecap="round"/>')
    c.add(f'<g class="halo">{"".join(bars)}</g>')

    # ---- gradient ring
    c.add(f'<circle class="ring" cx="{cx}" cy="{cy}" r="98" fill="none" stroke="url(#rg)" stroke-width="5" stroke-dasharray="190 28" stroke-linecap="round"/>')
    c.add(f'<circle cx="{cx}" cy="{cy}" r="{RA + 1}" fill="{C["panel"]}"/>')

    # ---- avatar tiles + photo
    im = D["avatar"]
    small = im.resize((24, 24), Image.BOX)
    cell = 2 * RA / 24
    rnd = random.Random(11)
    tiles = []
    for gy in range(24):
        for gx in range(24):
            if (gx + .5 - 12) ** 2 + (gy + .5 - 12) ** 2 > 144:
                continue
            col = rgb_hex(small.getpixel((gx, gy)))
            ang, dist = rnd.uniform(0, 6.283), rnd.uniform(150, 300)
            tiles.append(f'<rect class="t" style="--dx:{r(dist * math.cos(ang), 0)}px;--dy:{r(dist * math.sin(ang), 0)}px;--r:{r(rnd.uniform(-200, 200), 0)}deg;'
                         f'animation-delay:{r(rnd.uniform(0, 1.2))}s" x="{r(cx - RA + gx * cell, 1)}" y="{r(cy - RA + gy * cell, 1)}" width="{r(cell + .45, 2)}" height="{r(cell + .45, 2)}" fill="{col}"/>')
    c.add(f'<image class="photo" href="data:image/jpeg;base64,{jpeg_b64(im, 176)}" x="{cx - RA}" y="{cy - RA}" width="{2 * RA}" height="{2 * RA}" clip-path="url(#avc)" preserveAspectRatio="xMidYMid slice"/>')
    c.add(f'<g clip-path="url(#avc)">{"".join(tiles)}<rect class="scan" x="{cx - RA}" y="{cy - RA}" width="{2 * RA}" height="40" fill="url(#scg)"/></g>')
    c.add(f'<circle cx="{cx}" cy="{cy}" r="{RA}" fill="none" stroke="#000" stroke-opacity=".35"/>')

    # ---- orbit
    OR = 172
    c.add(f'<circle cx="{cx}" cy="{cy}" r="{OR}" fill="none" stroke="#2C2F35" stroke-width="1.5" stroke-dasharray="3 8" stroke-linecap="round"/>')
    chips = []
    for i, slug in enumerate(CFG["orbit"]):
        a = math.radians(i * 45 - 90)
        x, y = cx + OR * math.cos(a), cy + OR * math.sin(a)
        col = on_dark(brand(slug))
        chips.append(f'<g transform="translate({r(x)} {r(y)})"><g class="chip"><circle r="19" fill="{C["panel"]}" stroke="#2D3036"/>'
                     f'{icon(slug, -10, -10, 20, col)}</g></g>')
    c.add(f'<g class="orbit">{"".join(chips)}</g>')

    # ---- status bubble
    lab = CFG["status"]
    bw = tw(lab, "fm", 12) + 44
    bx, by = cx + 40, cy + 128
    c.add(f'<g class="bub"><rect x="{bx}" y="{by}" width="{r(bw)}" height="28" rx="14" fill="{C["panel"]}" stroke="{C["sage"]}" stroke-opacity=".5"/>'
          f'<circle class="pulse" cx="{bx + 16}" cy="{by + 14}" r="4" fill="{C["sage"]}"/><circle cx="{bx + 16}" cy="{by + 14}" r="4" fill="{C["sage"]}"/>'
          f'{c.tx(bx + 28, by + 18.5, lab, "fm", 12, C["text"])}</g>')

    # ---- right column
    X = 486
    c.add(f'<g class="up" style="--d:.1s">{c.tx(X, 70, "~/github", "fm", 16, C["mute"])}'
          f'{c.tx(X + tw("~/github ", "fm", 16), 70, "$", "fm", 16, C["tan"])}'
          f'{c.tx(X + tw("~/github $ ", "fm", 16), 70, "whoami", "fm", 16, C["text"])}</g>')
    c.add(f'<g class="up" style="--d:.25s">{c.tx(X - 3, 148, CFG["name"], "f8", 70, C["text"])}</g>')
    c.add(f'<g class="up" style="--d:.4s">{c.tx(X, 206, ">", "fm", 24, C["mute"])}</g>')
    typewriter(c, "role", X + tw("> ", "fm", 24), 206, CFG["roles"], 24, C["tan"], C["tan"], 22)
    info = [("pin", CFG["location"]), ("cap", CFG["college"]), ("book", "Learning: " + CFG["learning"])]
    for i, (ic, txt) in enumerate(info):
        y = 262 + i * 34
        c.add(f'<g class="up" style="--d:{0.55 + i * .12}s">{stroke_icon(ic, X, y - 17, 21, C["tan"], 0.7 + i * .15)}{c.tx(X + 34, y, txt, "f5", 18, C["text"])}</g>')
    stats = [(D["followers"], "FOLLOWERS"), (D["stars"], "STARS"), (D["repos"], "REPOS"), (D["contribs"], "CONTRIBUTIONS / YR")]
    sx = X
    for i, (v, lab) in enumerate(stats):
        wv = max(tw(fnum(v), "f8", 38), tw(lab, "fm", 12)) + 40
        if i:
            c.add(f'<line x1="{r(sx - 20)}" y1="372" x2="{r(sx - 20)}" y2="420" stroke="{C["line"]}"/>')
        c.add(f'<g class="up" style="--d:{0.9 + i * .1}s">{c.tx(sx, 404, fnum(v), "f8", 38, [C["tan"], C["butter"], C["sage"], C["blush"]][i])}{c.tx(sx, 424, lab, "fm", 12, C["mute"])}</g>')
        sx += wv
    return c

# =========================================================================== 2. about (chat)
def rrect_path(x, y, w, h, tl, tr, br, bl):
    return (f"M{r(x + tl)},{r(y)}H{r(x + w - tr)}Q{r(x + w)},{r(y)} {r(x + w)},{r(y + tr)}V{r(y + h - br)}"
            f"Q{r(x + w)},{r(y + h)} {r(x + w - br)},{r(y + h)}H{r(x + bl)}Q{r(x)},{r(y + h)} {r(x)},{r(y + h - bl)}"
            f"V{r(y + tl)}Q{r(x)},{r(y)} {r(x + tl)},{r(y)}Z")

def card_about(D):
    msgs = []
    for q, a in CFG["chat"]:
        msgs.append(("q", q))
        msgs.append(("a", a))
    FS, LH, PX, PY, MAXW = 17, 24, 20, 14, 520
    WX, WW = 190, 900
    top = 24 + 84
    items, y = [], top + 18
    for kind, text in msgs:
        lines = wrap(text, "f5", FS, MAXW)
        bw = max(tw(l, "f5", FS) for l in lines) + 2 * PX
        bh = len(lines) * LH + 2 * PY - 4
        items.append((kind, lines, bw, bh, y))
        y += bh + 16
    H = int(y + 24 + 20)
    c = Card("about", 1280, H)
    LOOP = 22.0
    c.defs.append('<clipPath id="mav"><circle cx="0" cy="0" r="21"/></clipPath>')
    c.add(f'<rect x="{WX}" y="24" width="{WW}" height="{H - 48}" rx="20" fill="#121417" stroke="{C["line"]}"/>')
    c.add(f'<path d="M{WX},{24 + 84}H{WX + WW}" stroke="{C["line"]}"/>')
    c.add(f'<g transform="translate({WX + 46} 66)"><circle r="23" fill="url(#rg2)"/><image href="data:image/jpeg;base64,{jpeg_b64(D["avatar"], 48)}" x="-21" y="-21" width="42" height="42" clip-path="url(#mav)"/>'
          f'<circle cx="16" cy="16" r="7" fill="#121417"/><circle cx="16" cy="16" r="5" fill="{C["sage"]}"/></g>')
    c.defs.append('<linearGradient id="rg2" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#FF8A3D"/><stop offset="1" stop-color="#FFD45C"/></linearGradient>')
    c.t(WX + 84, 62, CFG["name"], "f7", 18, C["text"])
    c.t(WX + 84, 82, "online · usually replies in a commit", "fm", 12, C["sage"])
    css = ["@keyframes dot{0%,60%,100%{transform:translateY(0);opacity:.5}30%{transform:translateY(-5px);opacity:1}}"
           ".dot{animation:dot .9s infinite;transform-box:fill-box;transform-origin:center}"]
    for i, (kind, lines, bw, bh, by) in enumerate(items):
        t0 = 1.5 + i * 2.35
        p0, p1 = 100 * t0 / LOOP, 100 * (t0 + 0.35) / LOOP
        t_in = 100 * (t0 - 1.15) / LOOP
        css.append(kf(f"m{i}", [(0, "opacity:0;transform:translateY(10px) scale(.94)"), (p0, "opacity:0;transform:translateY(10px) scale(.94)"),
                                 (p1, "opacity:1;transform:none"), (95, "opacity:1;transform:none"), (98.5, "opacity:0;transform:none"), (100, "opacity:0")]))
        css.append(kf(f"ty{i}", [(0, "opacity:0"), (t_in, "opacity:0"), (t_in + .8, "opacity:1"), (p0 - .3, "opacity:1"), (p0, "opacity:0"), (100, "opacity:0")]))
        css.append(f".m{i}{{transform-box:fill-box;animation:m{i} {LOOP}s cubic-bezier(.2,.9,.3,1.2) infinite}}"
                   f".m{i}.q{{transform-origin:0 100%}}.m{i}.a{{transform-origin:100% 100%}}"
                   f".ty{i}{{opacity:0;animation:ty{i} {LOOP}s linear infinite}}")
        if kind == "q":
            bx = WX + 28
            path = rrect_path(bx, by, bw, bh, 18, 18, 18, 5)
            fill, tcol, stroke = "#1E2125", C["text"], f'stroke="{C["line"]}"'
            dotc = C["mute"]
        else:
            bx = WX + WW - 28 - bw
            path = rrect_path(bx, by, bw, bh, 18, 18, 5, 18)
            fill, tcol, stroke = C["tan"], C["ink"], ""
            dotc = C["ink"]
        txt = "".join(c.tx(bx + PX, by + PY + 15 + k * LH - 2, ln, "f5", FS, tcol) for k, ln in enumerate(lines))
        c.add(f'<g class="m{i} {kind}"><path d="{path}" fill="{fill}" {stroke}/>{txt}</g>')
        # typing indicator
        tbw = 64
        tx0 = bx if kind == "q" else WX + WW - 28 - tbw
        tpath = rrect_path(tx0, by, tbw, 38, 18, 18, 18, 5) if kind == "q" else rrect_path(tx0, by, tbw, 38, 18, 18, 5, 18)
        dots = "".join(f'<circle class="dot" style="animation-delay:{k * .15}s" cx="{r(tx0 + 20 + k * 12)}" cy="{by + 19}" r="3.2" fill="{dotc}"/>' for k in range(3))
        c.add(f'<g class="ty{i}"><path d="{tpath}" fill="{fill}" fill-opacity=".92" {stroke}/>{dots}</g>')
    c.css.append("".join(css))
    return c

# =========================================================================== 3. tech stack
def ball_def(c, slug):
    col = on_cream(brand(slug))
    return (f'<g id="b-{slug}"><ellipse cx="0" cy="31" rx="21" ry="4.2" fill="#000" opacity=".38"/>'
            f'<circle r="27" fill="url(#ballg)"/><circle r="27" fill="url(#ballrim)"/><circle r="26.6" fill="none" stroke="#000" stroke-opacity=".22"/>'
            f'<g transform="translate(-14 -14) scale({r(28 / 24, 4)})"><path d="{ICONS[slug]["path"]}" fill="{col}"/></g>'
            f'<ellipse cx="-9" cy="-14" rx="10" ry="5.2" transform="rotate(-32 -9 -14)" fill="url(#spec)"/></g>')

def card_tech(D):
    W, H = 1280, 430
    c = Card("tech-stack", W, H)
    c.t(44, 56, "Tech Stack", "f8", 28, C["text"])
    c.t(44, 80, "36 tools · three rings · always spinning", "fm", 13, C["mute"])
    c.defs.append('<radialGradient id="ballg" cx=".36" cy=".3" r=".85"><stop offset="0" stop-color="#FFFFFF"/><stop offset=".5" stop-color="#F3EEE6"/><stop offset="1" stop-color="#B7AD9E"/></radialGradient>'
                  '<radialGradient id="ballrim" cx=".5" cy=".5" r=".5"><stop offset=".72" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#5A4F3F" stop-opacity=".42"/></radialGradient>'
                  '<radialGradient id="spec" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#fff" stop-opacity=".95"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>')
    used = []
    for _, _, sl in CFG["rings"]:
        for s in sl:
            if s not in used:
                used.append(s)
                c.defs.append(ball_def(c, s))
    A, B, CY, N, T, SAMP = 166, 54, 268, 12, 40, 48
    centers = [213, 640, 1067]
    tilts = [-9, 7, -9]
    for ri, (title, colname, slugs) in enumerate(CFG["rings"]):
        cx, tilt, direction = centers[ri], tilts[ri], 1 if ri % 2 == 0 else -1
        col = C[colname]
        c.defs.append(f'<clipPath id="cb{ri}"><rect x="{cx - A - 80}" y="{CY - B - 120}" width="{2 * A + 160}" height="{B + 120}"/></clipPath>'
                      f'<clipPath id="cf{ri}"><rect x="{cx - A - 80}" y="{CY}" width="{2 * A + 160}" height="{B + 120}"/></clipPath>'
                      f'<radialGradient id="fl{ri}" cx="{cx}" cy="{CY}" r="{A}" gradientTransform="translate(0 {CY}) scale(1 {r(B / A, 3)}) translate(0 {-CY})" gradientUnits="userSpaceOnUse">'
                      f'<stop offset="0" stop-color="{col}" stop-opacity=".16"/><stop offset="1" stop-color="{col}" stop-opacity="0"/></radialGradient>')
        # item definitions (animated once, drawn through two clipped <use> layers)
        for j, slug in enumerate(slugs):
            th0 = 2 * math.pi * j / N
            tr, sc, op = [], [], []
            for k in range(SAMP + 1):
                th = th0 + direction * 2 * math.pi * k / SAMP
                f = (math.sin(th) + 1) / 2
                tr.append(f"{r(cx + A * math.cos(th))} {r(CY + B * math.sin(th))}")
                sc.append(r(0.7 + 0.5 * f, 3))
                op.append(r(0.42 + 0.58 * f, 3))
            f0 = (math.sin(th0) + 1) / 2
            anim_t = S(f'<animateTransform attributeName="transform" type="translate" values="{";".join(tr)}" dur="{T}s" repeatCount="indefinite"/>')
            anim_s = S(f'<animateTransform attributeName="transform" type="scale" values="{";".join(sc)}" dur="{T}s" repeatCount="indefinite"/>'
                       f'<animate attributeName="opacity" values="{";".join(op)}" dur="{T}s" repeatCount="indefinite"/>')
            c.defs.append(f'<g id="it{ri}-{j}" transform="translate({r(cx + A * math.cos(th0))} {r(CY + B * math.sin(th0))})">{anim_t}'
                          f'<g transform="scale({r(0.7 + 0.5 * f0, 3)})" opacity="{r(0.42 + 0.58 * f0, 3)}">{anim_s}'
                          f'<g transform="rotate({-tilt})"><use href="#b-{slug}"/></g></g></g>')
        uses = "".join(f'<use href="#it{ri}-{j}"/>' for j in range(N))
        c.add(f'<g transform="rotate({tilt} {cx} {CY})">'
              f'<ellipse cx="{cx}" cy="{CY}" rx="{A}" ry="{B}" fill="url(#fl{ri})"/>'
              f'<g clip-path="url(#cb{ri})">{uses}</g>'
              f'<ellipse cx="{cx}" cy="{CY}" rx="{A}" ry="{B}" fill="none" stroke="{col}" stroke-opacity=".38" stroke-width="1.5" stroke-dasharray="2 7" stroke-linecap="round"/>'
              f'<g clip-path="url(#cf{ri})">{uses}</g></g>')
        c.t(cx, CY - B - 72, title, "fm", 13, col, "middle")
        c.add(f'<line x1="{cx - 22}" y1="{CY - B - 62}" x2="{cx + 22}" y2="{CY - B - 62}" stroke="{col}" stroke-opacity=".6" stroke-linecap="round"/>')
    return c

# =========================================================================== 4a. GitHub stats (iso bars + rank coin)
def card_stats(D):
    c = Card("github-stats", 630, 470, sample=D["s_stats"])
    c.t(32, 50, "GitHub Stats", "f8", 26, C["text"])
    c.t(32, 72, f"@{CFG['user']} · {D['years']:.1f} yrs on GitHub", "fm", 12, C["mute"])
    metrics = [("STARS", D["stars"], C["butter"]), ("COMMITS", D["commits"], C["tan"]), ("PRS", D["prs"], C["sage"]),
               ("ISSUES", D["issues"], C["blush"]), ("REPOS", D["repos"], C["tan"]), ("FOLLOW", D["followers"], C["butter"])]
    ux, uy, hw, hh = 52, 26, 21, 12
    P0 = (66, 238)
    n = len(metrics)
    def pt(s, t):          # s along the bar axis, t across it (iso right-up axis)
        return (P0[0] + s * ux + t * hw, P0[1] + s * uy - t * hh)
    floor = [pt(-.62, -1.7), pt(n - .38, -1.7), pt(n - .38, 1.7), pt(-.62, 1.7)]
    c.add('<polygon points="' + " ".join(f"{r(x)},{r(y)}" for x, y in floor) + f'" fill="#141619" stroke="{C["line"]}"/>')
    grid = []
    for k in range(n + 1):
        a, b = pt(k - .5, -1.7), pt(k - .5, 1.7)
        grid.append(f'<line x1="{r(a[0])}" y1="{r(a[1])}" x2="{r(b[0])}" y2="{r(b[1])}"/>')
    for t in (-.85, 0, .85):
        a, b = pt(-.62, t), pt(n - .38, t)
        grid.append(f'<line x1="{r(a[0])}" y1="{r(a[1])}" x2="{r(b[0])}" y2="{r(b[1])}"/>')
    c.add(f'<g stroke="#23262B" stroke-width="1">{"".join(grid)}</g>')
    mx = 2200.0
    css = [f"@keyframes grow{{0%{{transform:scaleY(.001)}}14%{{transform:scaleY(1.06)}}18%{{transform:scaleY(1)}}92%{{transform:scaleY(1)}}100%{{transform:scaleY(.001)}}}}"
           ".gb{transform-box:fill-box;transform-origin:50% 100%;animation:grow 10s cubic-bezier(.2,.8,.2,1) infinite}"
           "@keyframes pop{0%,10%{opacity:0;transform:translateY(10px) scale(.6)}20%{opacity:1;transform:translateY(-3px) scale(1.15)}25%,92%{opacity:1;transform:none}100%{opacity:0;transform:translateY(8px) scale(.6)}}"
           ".pv{transform-box:fill-box;transform-origin:50% 100%;animation:pop 10s infinite}"
           "@keyframes flip{0%,60%{transform:scaleX(1)}68%{transform:scaleX(.03)}76%,100%{transform:scaleX(1)}}"
           ".coin{transform-box:fill-box;transform-origin:center;animation:flip 6s ease-in-out infinite}"
           "@keyframes shine{0%,55%{transform:translateX(-90px)}80%,100%{transform:translateX(90px)}}.cs{animation:shine 6s linear infinite}"]
    for i, (lab, v, col) in enumerate(metrics):
        x, y = pt(i, 0)
        h = 10 + 150 * math.log10(1 + v) / math.log10(1 + mx)
        top, right, left = col, mix(col, "#000000", .24), mix(col, "#000000", .46)
        d = f"animation-delay:{r(i * .09)}s"
        face = (f'<polygon points="{r(x - hw)},{r(y)} {r(x)},{r(y + hh)} {r(x)},{r(y + hh - h)} {r(x - hw)},{r(y - h)}" fill="{left}"/>'
                f'<polygon points="{r(x)},{r(y + hh)} {r(x + hw)},{r(y)} {r(x + hw)},{r(y - h)} {r(x)},{r(y + hh - h)}" fill="{right}"/>'
                f'<polygon points="{r(x)},{r(y - h - hh)} {r(x + hw)},{r(y - h)} {r(x)},{r(y - h + hh)} {r(x - hw)},{r(y - h)}" fill="{top}"/>'
                f'<polygon points="{r(x - hw)},{r(y - h)} {r(x)},{r(y - h + hh)} {r(x + hw)},{r(y - h)}" fill="none" stroke="#fff" stroke-opacity=".28"/>')
        c.add(f'<g class="gb" style="{d}">{face}</g>')
        c.add(f'<g class="pv" style="{d}">{c.tx(x, y - h - hh - 9, short(v), "f8", 16, col, "middle")}</g>')
        lx, ly = x - 6, y + hh + 22
        c.t(lx, ly, lab, "fm", 11, C["mute"], "middle")
    c.css.append("".join(css))
    # ---- rank coin
    grade, raw = rank_of(D)
    ccx, ccy, R = 520, 206, 60
    c.defs.append('<linearGradient id="gold" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#FFF0B8"/><stop offset=".45" stop-color="#FFD45C"/><stop offset="1" stop-color="#B8821F"/></linearGradient>'
                  '<linearGradient id="goldr" x1="1" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#FFE9A0"/><stop offset="1" stop-color="#9A6A14"/></linearGradient>'
                  f'<linearGradient id="shg" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".6"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
                  f'<clipPath id="coinclip"><circle cx="{ccx}" cy="{ccy}" r="{R - 3}"/></clipPath>')
    c.add(f'<ellipse cx="{ccx}" cy="{ccy + R + 18}" rx="{R - 8}" ry="9" fill="#000" opacity=".4"/>')
    coin = (f'<circle cx="{ccx}" cy="{ccy + 7}" r="{R}" fill="#7A5214"/>'
            f'<circle cx="{ccx}" cy="{ccy}" r="{R}" fill="url(#gold)"/><circle cx="{ccx}" cy="{ccy}" r="{R - 6}" fill="none" stroke="url(#goldr)" stroke-width="3"/>'
            f'<circle cx="{ccx}" cy="{ccy}" r="{R - 12}" fill="none" stroke="#8A5E12" stroke-opacity=".45" stroke-dasharray="2 5" stroke-linecap="round"/>'
            f'{c.tx(ccx + 1.5, ccy + 17.5, grade, "f8", 50, "#FFF3C4", "middle")}{c.tx(ccx, ccy + 16, grade, "f8", 50, "#7A4E0C", "middle")}'
            f'<g clip-path="url(#coinclip)"><rect class="cs" x="{ccx - 14}" y="{ccy - R}" width="28" height="{2 * R}" fill="url(#shg)" transform="skewX(-18)" style="transform-origin:{ccx}px {ccy}px"/></g>')
    c.add(f'<g class="coin">{coin}</g>')
    c.t(ccx, ccy + R + 52, "RANK", "fm", 12, C["mute"], "middle")
    c.t(ccx, ccy + R + 76, f"score {fnum(raw)}", "f7", 15, C["butter"], "middle")
    return c

# =========================================================================== 4b. languages (3D donut)
def card_langs(D):
    c = Card("top-languages", 630, 470, sample=D["s_stats"])
    c.t(32, 50, "Most Used Languages", "f8", 26, C["text"])
    c.t(32, 72, "by bytes · owned repositories", "fm", 12, C["mute"])
    langs = D["langs"][:5]
    other = sum(b for _, b in D["langs"][5:])
    if other:
        langs = langs + [("Other", other)]
    total = float(sum(b for _, b in langs)) or 1.0
    cx, cy, RX = 196, 262, 124
    RY, DEPTH, K = RX * 0.5, 26, 0.5
    sl, a = [], -math.pi / 2
    for i, (name, b) in enumerate(langs):
        span = 2 * math.pi * b / total
        sl.append((name, b / total, a, a + span, LANG_COLORS.get(name, PALETTE[i % 6]) if name != "Other" else "#6F6A63"))
        a += span
    def P(ang, rx_, dy=0):
        return cx + rx_ * math.cos(ang), cy + rx_ * K * math.sin(ang) + dy
    def samples(a0, a1):
        n = max(2, int((a1 - a0) / math.radians(3)) + 1)
        return [a0 + (a1 - a0) * k / (n - 1) for k in range(n)]
    def runs(angs, front):
        out, cur = [], []
        for ang in angs:
            ok = (math.sin(ang) >= -0.001) if front else (math.sin(ang) <= 0.001)
            if ok:
                cur.append(ang)
            elif cur:
                out.append(cur)
                cur = []
        if cur:
            out.append(cur)
        return [x for x in out if len(x) > 1]
    RIN = RX * 0.56
    order = sorted(range(len(sl)), key=lambda i: math.sin((sl[i][2] + sl[i][3]) / 2))
    css = ["@keyframes drop{0%{transform:translateY(-80px);opacity:0}9%{opacity:1}15%{transform:translateY(5px)}19%{transform:translateY(0)}90%{transform:translateY(0);opacity:1}97%{transform:translateY(-30px);opacity:0}100%{transform:translateY(-80px);opacity:0}}"
           ".sl{animation:drop 10s cubic-bezier(.3,.7,.3,1) infinite}"
           "@keyframes lift{0%,38%{transform:translateY(0)}46%,70%{transform:translateY(-14px)}78%,100%{transform:translateY(0)}}.lf{animation:lift 10s ease-in-out infinite}"]
    c.add(f'<ellipse cx="{cx}" cy="{cy + DEPTH + 10}" rx="{RX + 12}" ry="{RX * K + 8}" fill="#000" opacity=".35"/>')
    for rank_i, i in enumerate(order):
        name, frac, a0, a1, col = sl[i]
        angs = samples(a0, a1)
        top = [P(x, RX) for x in angs] + [P(x, RIN) for x in reversed(angs)]
        parts = []
        for run in runs(angs, front=False):          # inner wall seen through the hole (back half)
            pts = [P(x, RIN) for x in run] + [P(x, RIN, DEPTH) for x in reversed(run)]
            parts.append(f'<polygon points="{" ".join(f"{r(x)},{r(y)}" for x, y in pts)}" fill="{mix(col, "#000000", .62)}"/>')
        for run in runs(angs, front=True):           # extruded outer wall (front half)
            pts = [P(x, RX) for x in run] + [P(x, RX, DEPTH) for x in reversed(run)]
            parts.append(f'<polygon points="{" ".join(f"{r(x)},{r(y)}" for x, y in pts)}" fill="{mix(col, "#000000", .42)}"/>')
        # radial cut walls at slice edges
        for ang in (a0, a1):
            if math.sin(ang) > -0.05:
                p1, p2 = P(ang, RIN), P(ang, RX)
                parts.append(f'<polygon points="{r(p1[0])},{r(p1[1])} {r(p2[0])},{r(p2[1])} {r(p2[0])},{r(p2[1] + DEPTH)} {r(p1[0])},{r(p1[1] + DEPTH)}" fill="{mix(col, "#000000", .5)}"/>')
        parts.append(f'<polygon points="{" ".join(f"{r(x)},{r(y)}" for x, y in top)}" fill="{col}" stroke="{C["bg"]}" stroke-width="1.5" stroke-linejoin="round"/>')
        inner = "".join(parts)
        if i == 0:
            inner = f'<g class="lf">{inner}</g>'
        c.add(f'<g class="sl" style="animation-delay:{r(rank_i * .1)}s">{inner}</g>')
    c.t(cx, cy + 5, f"{round(sl[0][1] * 100)}%", "f8", 26, C["text"], "middle")
    c.t(cx, cy + 24, sl[0][0], "fm", 11, C["mute"], "middle")
    c.css.append("".join(css))
    lx, ly = 398, 142
    for i, (name, frac, a0, a1, col) in enumerate(sl):
        y = ly + i * 46
        c.add(f'<g class="up" style="--d:{r(.3 + i * .1)}s"><rect x="{lx}" y="{y - 12}" width="14" height="14" rx="4" fill="{col}"/>'
              f'{c.tx(lx + 24, y, name, "f7", 16, C["text"])}{c.tx(598, y, f"{frac * 100:.1f}%", "f8", 16, col if name != "Other" else C["mute"], "end")}'
              f'<rect x="{lx}" y="{y + 10}" width="200" height="4" rx="2" fill="#1C1E22"/><rect x="{lx}" y="{y + 10}" width="{r(200 * frac)}" height="4" rx="2" fill="{col}"/></g>')
    c.css.append(DRAW_CSS)
    return c

# =========================================================================== 5. streak
def card_streak(D):
    st = streaks(D["days"][-365:])
    c = Card("streak", 1280, 276, sample=D["s_cal"])
    c.css.append(DRAW_CSS)
    days = D["days"][-365:]
    cols = [213, 640, 1067]
    for x in (426, 853):
        c.add(f'<line x1="{x}" y1="44" x2="{x}" y2="232" stroke="{C["line"]}"/>')
    # total
    c.add(f'<g class="up" style="--d:.1s">{c.tx(cols[0], 74, "TOTAL CONTRIBUTIONS", "fm", 13, C["mute"], "middle")}'
          f'{c.tx(cols[0], 150, fnum(D["contribs"]), "f8", 68, C["tan"], "middle")}'
          f'{c.tx(cols[0], 190, f"{fdate(days[0][0], True)} – Present", "fm", 13, C["mute"], "middle")}</g>')
    # current streak ring
    RR = 60
    circ = 2 * math.pi * RR
    frac = min(1.0, st["cur"] / max(1, st["longest"]))
    c.defs.append('<linearGradient id="sg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#FF8A3D"/><stop offset="1" stop-color="#FFD45C"/></linearGradient>')
    c.css.append(f"@keyframes ring{{from{{stroke-dashoffset:{r(circ)}}}}}.pr{{animation:ring 1.8s cubic-bezier(.2,.8,.2,1) both .3s}}"
                 "@keyframes flick{0%,100%{transform:scale(1,1) skewX(0)}30%{transform:scale(1.07,1.14) skewX(-4deg)}62%{transform:scale(.95,1.04) skewX(4deg)}}"
                 ".fl{transform-box:fill-box;transform-origin:50% 100%;animation:flick 1.3s ease-in-out infinite}"
                 ".fi{transform-box:fill-box;transform-origin:50% 100%;animation:flick .9s ease-in-out infinite reverse}")
    c.add(f'<circle cx="{cols[1]}" cy="128" r="{RR}" fill="none" stroke="#1F2226" stroke-width="9"/>'
          f'<circle class="pr" cx="{cols[1]}" cy="128" r="{RR}" fill="none" stroke="url(#sg)" stroke-width="9" stroke-linecap="round" '
          f'stroke-dasharray="{r(circ)}" stroke-dashoffset="{r(circ * (1 - frac))}" transform="rotate(-90 {cols[1]} 128)"/>')
    c.add(f'<circle cx="{cols[1]}" cy="66" r="22" fill="{C["bg"]}"/>'
          f'<g transform="translate({cols[1] - 15} 46) scale(1.25)"><path class="fl" d="M12 1.5c.9 3.6 5.2 5.6 5.2 10.6a5.2 5.2 0 0 1-10.4 0c0-2 1-3.3 2-4.3.1 1.8.8 2.8 1.8 3.2C9.8 7.4 10.4 4.2 12 1.5z" fill="url(#sg)"/>'
          f'<path class="fi" d="M12 10c.5 1.6 2.4 2.5 2.4 4.6a2.4 2.4 0 0 1-4.8 0c0-1 .5-1.6 1-2 0 .9.4 1.3.8 1.4C11.2 12.6 11.2 11.2 12 10z" fill="#FFF0B8"/></g>')
    c.add(f'<g class="up" style="--d:.2s">{c.tx(cols[1], 146, str(st["cur"]), "f8", 54, C["text"], "middle")}'
          f'{c.tx(cols[1], 226, "CURRENT STREAK", "fm", 13, C["butter"], "middle")}'
          f'{c.tx(cols[1], 248, f"{fdate(st['cur_range'][0])} – {fdate(st['cur_range'][1])}" if st["cur"] else "no active streak", "fm", 13, C["mute"], "middle")}</g>')
    # longest
    lr = st["long_range"]
    c.add(f'<g class="up" style="--d:.3s">{c.tx(cols[2], 74, "LONGEST STREAK", "fm", 13, C["mute"], "middle")}'
          f'{c.tx(cols[2], 150, str(st["longest"]), "f8", 68, C["sage"], "middle")}'
          f'{c.tx(cols[2], 190, f"{fdate(lr[0])} – {fdate(lr[1])}" if lr[0] else "-", "fm", 13, C["mute"], "middle")}'
          f'{c.tx(cols[2], 226, "DAYS IN A ROW", "fm", 13, C["mute"], "middle")}</g>')
    c.add(f'<g class="up" style="--d:.1s">{c.tx(cols[0], 226, "LAST 12 MONTHS", "fm", 13, C["mute"], "middle")}</g>')
    return c

# =========================================================================== 6. contribution tetris
def card_tetris(D):
    weeks = D["weeks"][-53:]
    n = len(weeks)
    PITCH, SZ, X0, Y0, LOOP = 21.5, 17.5, 100, 184, 16.0
    GW = n * PITCH
    H = 420
    c = Card("contribution-tetris", 1280, H, sample=D["s_cal"])
    c.t(44, 50, "Contribution Tetris", "f8", 26, C["text"])
    c.t(1236, 52, f"{fnum(D['contribs'])} contributions in the last year", "fm", 13, C["mute"], "end")
    mx = D["maxc"]
    cells, maskcells, css = [], [], []
    best = (-1, None)
    last = None
    DROPS = lambda col: 0.7 + col * 0.125
    for ci, wk in enumerate(weeks):
        tc = DROPS(ci)
        p0 = 100 * tc / LOOP
        p1 = p0 + 100 * 0.55 / LOOP
        css.append(kf(f"col{ci}", [
            (0, "opacity:0;transform:translateY(var(--fy)) scale(.9)"), (max(0, p0 - .01), "opacity:0;transform:translateY(var(--fy)) scale(.9)"),
            (p0, "opacity:1;transform:translateY(var(--fy)) scale(1);animation-timing-function:cubic-bezier(.55,0,1,.55)"),
            (p1, "opacity:1;transform:translateY(0) scale(1.14,.82);animation-timing-function:ease-out"),
            (p1 + 1.1, "transform:scale(.96,1.07)"), (p1 + 2.2, "transform:scale(1)"), (78, "opacity:1;transform:scale(1);animation-timing-function:ease-in"),
            (82.5, "opacity:1;transform:scale(1.3)"), (88, "opacity:0;transform:scale(0)"), (100, "opacity:0;transform:scale(0)")]))
        css.append(f".k{ci}{{animation:col{ci} {LOOP}s infinite}}")
        for d, v in wk:
            row = (d.weekday() + 1) % 7
            x, y = X0 + ci * PITCH, Y0 + row * PITCH
            lv = level(v, mx)
            fy = 152 - y
            cells.append(f'<rect class="tb k{ci}" style="--fy:{r(fy, 0)}px;animation-delay:{r(row * .035)}s" x="{r(x)}" y="{r(y)}" width="{SZ}" height="{SZ}" rx="4" fill="{HEAT[lv]}"/>')
            maskcells.append(f'<rect x="{r(x)}" y="{r(y)}" width="{SZ}" height="{SZ}" rx="4"/>')
            if v > best[0]:
                best = (v, (d, x, y))
            last = (d, x, y)
    c.css.append("".join(css))
    # gantry
    GY = 88
    c.add(f'<rect x="{X0 - 30}" y="{GY - 5}" width="{r(GW + 52)}" height="10" rx="5" fill="#2E3137"/>'
          f'<line x1="{X0 - 22}" y1="{GY}" x2="{r(X0 + GW + 14)}" y2="{GY}" stroke="#4A4E56" stroke-dasharray="2 7" stroke-linecap="round"/>'
          f'<rect x="{X0 - 30}" y="{GY - 5}" width="9" height="{r(Y0 + 7 * PITCH - GY + 8)}" rx="3" fill="#25282D"/>'
          f'<rect x="{r(X0 + GW + 13)}" y="{GY - 5}" width="9" height="{r(Y0 + 7 * PITCH - GY + 8)}" rx="3" fill="#25282D"/>')
    xc0 = X0 + SZ / 2
    xcN = X0 + (n - 1) * PITCH + SZ / 2
    pf, pl = 100 * DROPS(0) / LOOP, 100 * DROPS(n - 1) / LOOP
    c.css.append(kf("troll", [(0, "transform:translateX(0)"), (pf, "transform:translateX(0)"), (pl, f"transform:translateX({r(xcN - xc0)}px)"),
                              (80, f"transform:translateX({r(xcN - xc0)}px)"), (94, "transform:translateX(0)"), (100, "transform:translateX(0)")]))
    dip = [(0, "transform:translateY(0)")]
    for ci in range(n):
        p = 100 * DROPS(ci) / LOOP
        dip += [(p, "transform:translateY(0)"), (p + .36, "transform:translateY(11px)"), (p + .78, "transform:translateY(0)")]
    dip.append((100, "transform:translateY(0)"))
    c.css.append(kf("dip", dip))
    c.css.append(f".troll{{transform:translateX({r(xcN - xc0)}px);animation:troll {LOOP}s linear infinite}}.hook{{animation:dip {LOOP}s linear infinite}}")
    c.add(f'<g class="troll"><g class="hook"><line x1="{r(xc0)}" y1="{GY + 4}" x2="{r(xc0)}" y2="130" stroke="#8B8F96" stroke-width="2"/>'
          f'<path d="M{r(xc0 - 12)} 128 Q{r(xc0 - 14)} 144 {r(xc0 - 6)} 148 M{r(xc0 + 12)} 128 Q{r(xc0 + 14)} 144 {r(xc0 + 6)} 148 M{r(xc0 - 12)} 128 H{r(xc0 + 12)}" fill="none" stroke="#B9BDC4" stroke-width="3" stroke-linecap="round"/>'
          f'<rect x="{r(xc0 - SZ / 2)}" y="134" width="{SZ}" height="{SZ}" rx="4" fill="{C["tan"]}"/></g>'
          f'<rect x="{r(xc0 - 19)}" y="{GY - 14}" width="38" height="24" rx="6" fill="{C["butter"]}"/>'
          f'<rect x="{r(xc0 - 19)}" y="{GY - 14}" width="38" height="7" rx="3" fill="#fff" opacity=".35"/>'
          f'<circle cx="{r(xc0 - 10)}" cy="{GY + 10}" r="4" fill="#3A3D44"/><circle cx="{r(xc0 + 10)}" cy="{GY + 10}" r="4" fill="#3A3D44"/></g>')
    # grid + sweep
    c.defs.append(f'<mask id="cm" maskUnits="userSpaceOnUse" x="{X0 - 4}" y="{Y0 - 4}" width="{r(GW + 8)}" height="{r(7 * PITCH + 8)}"><g fill="#fff">{"".join(maskcells)}</g></mask>'
                  '<linearGradient id="swg" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".5"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    c.add("".join(cells))
    c.css.append(f"@keyframes sweep{{0%,56%{{transform:translateX(-160px)}}76%,100%{{transform:translateX({r(GW + 160)}px)}}}}.sw{{animation:sweep {LOOP}s ease-in-out infinite}}"
                 f"@keyframes hold{{0%,54%{{opacity:0}}58%,78%{{opacity:1}}83%,100%{{opacity:0}}}}.hd{{animation:hold {LOOP}s linear infinite}}"
                 "@keyframes tp{0%{transform:scale(1);opacity:.9}100%{transform:scale(2.1);opacity:0}}.tp{transform-box:fill-box;transform-origin:center;animation:tp 1.6s ease-out infinite}")
    c.add(f'<g mask="url(#cm)"><rect class="sw" x="{X0 - 80}" y="{Y0 - 4}" width="80" height="{r(7 * PITCH + 8)}" fill="url(#swg)"/></g>')
    # today + tooltip
    if last:
        d, x, y = last
        c.add(f'<g class="hd"><rect class="tp" x="{r(x)}" y="{r(y)}" width="{SZ}" height="{SZ}" rx="4" fill="none" stroke="{C["tan"]}" stroke-width="2"/>'
              f'<rect x="{r(x - 1)}" y="{r(y - 1)}" width="{SZ + 2}" height="{SZ + 2}" rx="5" fill="none" stroke="{C["tan"]}" stroke-width="1.5"/></g>')
    if best[1]:
        d, x, y = best[1]
        label = f"{best[0]} contributions · {fdate(d)}"
        pw = tw(label, "fm", 12) + 24
        px = min(max(x + SZ / 2 - pw / 2, 40), 1280 - 40 - pw)
        py = y - 40
        c.add(f'<g class="hd"><rect x="{r(px)}" y="{r(py)}" width="{r(pw)}" height="26" rx="8" fill="{C["text"]}"/>'
              f'<path d="M{r(x + SZ / 2 - 6)} {r(py + 26)} l6 7 l6 -7z" fill="{C["text"]}"/>{c.tx(px + pw / 2, py + 17.5, label, "fm", 12, C["ink"], "middle")}'
              f'<rect x="{r(x - 1.5)}" y="{r(y - 1.5)}" width="{SZ + 3}" height="{SZ + 3}" rx="5" fill="none" stroke="{C["text"]}" stroke-width="2"/></g>')
    # labels
    gb = Y0 + 7 * PITCH
    seen = -1
    for ci, wk in enumerate(weeks):
        m = wk[0][0].month
        if m != seen and (ci == 0 or wk[0][0].day <= 14) and ci <= n - 2:
            seen = m
            c.t(X0 + ci * PITCH, gb + 20, wk[0][0].strftime("%b"), "fm", 11, C["mute"])
    for row, lab in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        c.t(X0 - 14, Y0 + row * PITCH + 13, lab, "fm", 11, C["mute"], "end")
    lx = 1236 - (5 * 20 + 6 * 0) - tw("More", "fm", 11) - tw("Less", "fm", 11) - 24
    c.t(lx, gb + 50, "Less", "fm", 11, C["mute"])
    sx = lx + tw("Less", "fm", 11) + 8
    for k in range(6):
        c.add(f'<rect x="{r(sx + k * 17)}" y="{gb + 39}" width="13" height="13" rx="3.5" fill="{HEAT[k]}"/>')
    c.t(sx + 6 * 17 + 4, gb + 50, "More", "fm", 11, C["mute"])
    c.t(44, gb + 50, "every square is a day · they fall, stack, and clear", "fm", 11, C["mute"])
    return c

# =========================================================================== 7. activity ribbon
def card_activity(D):
    days = D["days"][-60:]
    vals = [v for _, v in days]
    nv = len(vals)
    sm = [(vals[max(0, i - 1)] + 2 * vals[i] + vals[min(nv - 1, i + 1)]) / 4 for i in range(nv)]
    vmax = max(sm + [1])
    W, H = 1280, 440
    c = Card("activity", W, H, sample=D["s_cal"])
    DX, DY, BASE, X0, MAXH = 48, -28, 366, 70, 190
    step = (W - 2 * X0 - DX) / (nv - 1)
    xs = [X0 + i * step for i in range(nv)]
    hs = [10 + MAXH * v / vmax for v in sm]
    tot, peak_i = sum(vals), max(range(nv), key=lambda i: vals[i])
    c.t(44, 50, "Contribution Activity", "f8", 26, C["text"])
    c.t(44, 74, "last 60 days", "fm", 13, C["mute"])
    c.t(1236, 52, f"{fnum(tot)} total · {tot / nv:.1f}/day · peak {vals[peak_i]}", "fm", 13, C["mute"], "end")
    c.defs.append(f'<linearGradient id="face" x1="0" y1="{BASE - MAXH - 10}" x2="0" y2="{BASE}" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#FF8A3D"/><stop offset=".55" stop-color="#B8531D"/><stop offset="1" stop-color="#2A1A10"/></linearGradient>')
    # floor
    fl = [(X0, BASE), (xs[-1], BASE), (xs[-1] + DX, BASE + DY), (X0 + DX, BASE + DY)]
    c.add('<polygon points="' + " ".join(f"{r(x)},{r(y)}" for x, y in fl) + f'" fill="#14161A" stroke="{C["line"]}"/>')
    g = []
    for t in (.25, .5, .75):
        g.append(f'<line x1="{r(X0 + DX * t)}" y1="{r(BASE + DY * t)}" x2="{r(xs[-1] + DX * t)}" y2="{r(BASE + DY * t)}"/>')
    for i in range(0, nv, 6):
        g.append(f'<line x1="{r(xs[i])}" y1="{BASE}" x2="{r(xs[i] + DX)}" y2="{BASE + DY}"/>')
    c.add(f'<g stroke="#22252A">{"".join(g)}</g>')
    ribbon = []
    for i in range(nv - 1):
        t = (hs[i] + hs[i + 1]) / 2 / (MAXH + 10)
        col = mix(C["butter"], C["tan"], min(1, t * 1.15))
        pts = [(xs[i], BASE - hs[i]), (xs[i + 1], BASE - hs[i + 1]), (xs[i + 1] + DX, BASE - hs[i + 1] + DY), (xs[i] + DX, BASE - hs[i] + DY)]
        ribbon.append(f'<polygon points="{" ".join(f"{r(x)},{r(y)}" for x, y in pts)}" fill="{col}" stroke="{col}" stroke-width=".7" stroke-linejoin="round"/>')
    front = f"M{r(xs[0])},{BASE} " + " ".join(f"L{r(xs[i])},{r(BASE - hs[i])}" for i in range(nv)) + f" L{r(xs[-1])},{BASE}Z"
    cap = [(xs[-1], BASE - hs[-1]), (xs[-1] + DX, BASE - hs[-1] + DY), (xs[-1] + DX, BASE + DY), (xs[-1], BASE)]
    c.css.append(f".rise{{transform-origin:0px {BASE}px;animation:rise 14s cubic-bezier(.2,.9,.2,1) infinite}}"
                 "@keyframes rise{0%{transform:scaleY(.02)}14%{transform:scaleY(1.03)}17%,90%{transform:scaleY(1)}96%,100%{transform:scaleY(.02)}}"
                 "@keyframes tagin{0%,16%{opacity:0;transform:translateY(8px)}22%,90%{opacity:1;transform:none}95%,100%{opacity:0}}.tag{animation:tagin 14s infinite}")
    c.add('<g class="rise">' + f'<polygon points="{" ".join(f"{r(x)},{r(y)}" for x, y in cap)}" fill="#7A3A12"/>' + "".join(ribbon) +
          f'<path d="{front}" fill="url(#face)"/><path d="M{" L".join(f"{r(xs[i])},{r(BASE - hs[i])}" for i in range(nv))}" fill="none" stroke="#FFD45C" stroke-opacity=".8" stroke-width="1.6" stroke-linejoin="round"/></g>')
    for i in range(0, nv, 10):
        c.t(xs[i], BASE + 24, fdate(days[i][0]), "fm", 11, C["mute"], "middle")
    c.t(xs[-1], BASE + 24, fdate(days[-1][0]), "fm", 11, C["mute"], "middle")
    # ridge rider
    ridge = [(xs[i] + DX / 2, BASE - hs[i] + DY / 2) for i in range(nv)]
    path = "M" + " L".join(f"{r(x)},{r(y)}" for x, y in ridge)
    px, py = ridge[peak_i]
    anim_o = S('<animate attributeName="opacity" values="0;0;1;1;0" keyTimes="0;.16;.2;.9;1" dur="14s" repeatCount="indefinite"/>')
    anim_m = S(f'<animateMotion dur="14s" repeatCount="indefinite" path="{path}" keyPoints="0;0;1;1" keyTimes="0;.18;.88;1" calcMode="linear"/>')
    inner = (f'{anim_o}<circle r="11" fill="{C["butter"]}" opacity=".25"/><circle r="5.5" fill="#fff"/>'
             f'<circle r="3.2" fill="{C["tan"]}"/>{anim_m}')
    rider = f'<g transform="translate({r(px)} {r(py)})">{inner}</g>' if STATIC else f'<g>{inner}</g>'
    c.add(rider)
    label = f"peak · {vals[peak_i]} on {fdate(days[peak_i][0])}"
    pw = tw(label, "fm", 12) + 26
    tx_ = min(max(px - pw / 2, 30), W - 30 - pw)
    ty = py - 44
    c.add(f'<g class="tag"><rect x="{r(tx_)}" y="{r(ty)}" width="{r(pw)}" height="26" rx="13" fill="{C["butter"]}"/>'
          f'<path d="M{r(px - 6)} {r(ty + 26)} l6 8 l6 -8z" fill="{C["butter"]}"/>{c.tx(tx_ + pw / 2, ty + 17.5, label, "fm", 12, C["ink"], "middle")}</g>')
    return c

# =========================================================================== 8. trophy cabinet
METAL = {"gold": ["#7A5416", "#C99A2E", "#FFE9A0", "#D4A53A", "#6E4A12"],
         "silver": ["#575C64", "#A9AFB8", "#F6F8FA", "#B7BDC6", "#4F545C"],
         "bronze": ["#5A2F14", "#A5622E", "#F0B284", "#B06B35", "#53290F"]}
TIER_LABEL = {"gold": "GOLD", "silver": "SILVER", "bronze": "BRONZE"}

def card_trophies(D):
    c = Card("trophy-cabinet", 1280, 450, sample=D["s_stats"])
    c.t(44, 50, "Trophy Cabinet", "f8", 26, C["text"])
    c.t(44, 74, "auto-ranked from live stats · bronze → silver → gold", "fm", 13, C["mute"])
    metrics = [("COMMITS", D["commits"], (100, 500, 1000)), ("STARS", D["stars"], (5, 25, 100)),
               ("PULL REQUESTS", D["prs"], (5, 25, 100)), ("REPOSITORIES", D["repos"], (5, 15, 30)),
               ("FOLLOWERS", D["followers"], (10, 50, 200)), ("ISSUES", D["issues"], (5, 20, 50)),
               ("YEARS ON GITHUB", int(D["years"]), (1, 3, 5))]
    for tier, st in METAL.items():
        c.defs.append(f'<linearGradient id="m-{tier}" x1="0" y1="0" x2="1" y2="0">' +
                      "".join(f'<stop offset="{o}" stop-color="{col}"/>' for o, col in zip((0, .25, .45, .7, 1), st)) + '</linearGradient>')
    c.defs.append('<linearGradient id="ped" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#17191C"/><stop offset=".4" stop-color="#363A41"/><stop offset="1" stop-color="#16181B"/></linearGradient>'
                  '<linearGradient id="hl" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".6"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
                  '<linearGradient id="spot" x1="0" y1="62" x2="0" y2="252" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#FFD45C" stop-opacity=".24"/><stop offset="1" stop-color="#FFD45C" stop-opacity=".02"/></linearGradient>')
    SIL = ('<path d="M-30,0H30V-6Q30,-10 26,-10H-26Q-30,-10 -30,-6Z"/><path d="M-7,-10H7L5,-40H-5Z"/><ellipse cx="0" cy="-26" rx="11" ry="5"/>'
           '<path d="M-38,-124H38C38,-84 22,-52 6,-42H-6C-22,-52 -38,-84 -38,-124Z"/><ellipse cx="0" cy="-124" rx="38" ry="7"/>')
    c.css.append("@keyframes flo{0%,100%{transform:translateY(0)}50%{transform:translateY(-6px)}}.tf{animation:flo 3.4s ease-in-out infinite}"
                 "@keyframes slide{0%{transform:translateX(-62px)}100%{transform:translateX(62px)}}.hb{animation:slide 3.6s linear infinite}"
                 "@keyframes lamp{0%,100%{opacity:.75}50%{opacity:1}}.lp{animation:lamp 3s ease-in-out infinite}")
    SLOT = 172
    x0 = (1280 - SLOT * 7) / 2
    for i, (lab, v, (b, s, g)) in enumerate(metrics):
        tier = "gold" if v >= g else "silver" if v >= s else "bronze"
        nxt = {"bronze": s, "silver": g, "gold": None}[tier]
        prog = 1.0 if nxt is None else min(1.0, v / nxt)
        cx = x0 + SLOT * i + SLOT / 2
        st = METAL[tier]
        d = f"animation-delay:{r(i * .35)}s"
        c.defs.append(f'<clipPath id="tc{i}"><g transform="translate({r(cx)} 248)">{SIL}</g></clipPath>')
        c.add(f'<polygon points="{r(cx - 6)},62 {r(cx + 6)},62 {r(cx + 74)},250 {r(cx - 74)},250" fill="url(#spot)"/>'
              f'<rect x="{r(cx - 15)}" y="50" width="30" height="12" rx="5" fill="#2E3137"/><circle class="lp" cx="{r(cx)}" cy="64" r="5" fill="{C["butter"]}" style="{d}"/>')
        # pedestal
        c.add(f'<path d="M{r(cx - 62)},252 V300 A62 12 0 0 0 {r(cx + 62)},300 V252Z" fill="url(#ped)"/>'
              f'<ellipse cx="{r(cx)}" cy="252" rx="62" ry="12" fill="#2A2D33" stroke="#3A3E45"/>'
              f'<ellipse cx="{r(cx)}" cy="251" rx="46" ry="8" fill="none" stroke="{st[1]}" stroke-opacity=".45"/>'
              f'{c.tx(cx, 291, fnum(v), "f8", 22, C["text"], "middle")}')
        trophy = (f'<g transform="translate({r(cx)} 248)">'
                  f'<ellipse cx="0" cy="3" rx="36" ry="6" fill="#000" opacity=".4"/>'
                  f'<path d="M-37,-114C-64,-114 -62,-80 -27,-72M37,-114C64,-114 62,-80 27,-72" fill="none" stroke="{st[1]}" stroke-width="7" stroke-linecap="round"/>'
                  f'<path d="M-37,-114C-64,-114 -62,-80 -27,-72M37,-114C64,-114 62,-80 27,-72" fill="none" stroke="{st[2]}" stroke-width="2" stroke-linecap="round" opacity=".7"/>'
                  f'<g fill="url(#m-{tier})">{SIL}</g>'
                  f'<ellipse cx="0" cy="-124" rx="33" ry="5.2" fill="{st[0]}"/><ellipse cx="0" cy="-124" rx="38" ry="7" fill="none" stroke="{st[2]}" stroke-opacity=".8"/>'
                  f'<g clip-path="url(#tc{i})" transform="translate(0 0)"><g transform="translate(0 -248) translate(0 248)"></g></g>'
                  f'{c.tx(0, -78.8, TIER_LABEL[tier], "f8", 11, st[2], "middle", "opacity=\".85\"")}{c.tx(0, -80, TIER_LABEL[tier], "f8", 11, st[0], "middle")}'
                  f'</g>')
        # highlight band clipped to the silhouette (clipPath is in absolute coords)
        band = (f'<g clip-path="url(#tc{i})"><g transform="translate({r(cx)} 0)"><rect class="hb" style="{d}" x="-10" y="110" width="20" height="142" fill="url(#hl)"/></g></g>')
        c.add(f'<g class="tf" style="{d}">{trophy}{band}</g>')
        # labels + progress
        c.t(cx, 336, lab, "fm", 12, C["mute"], "middle")
        c.add(f'<rect x="{r(cx - 52)}" y="348" width="104" height="6" rx="3" fill="#1C1E22"/>'
              f'<rect class="pb" style="animation-delay:{r(.2 + i * .1)}s" x="{r(cx - 52)}" y="348" width="{r(104 * prog)}" height="6" rx="3" fill="{st[1]}"/>')
        c.t(cx, 376, "max rank" if nxt is None else f"next · {fnum(nxt)}", "fm", 11, st[2] if nxt is None else C["mute"], "middle")
        c.t(cx, 400, TIER_LABEL[tier], "f7", 13, st[2], "middle")
    c.css.append("@keyframes pbg{from{transform:scaleX(0)}}.pb{transform-box:fill-box;transform-origin:0 50%;animation:pbg 1.4s cubic-bezier(.2,.8,.2,1) both}")
    return c

# =========================================================================== 9. achievements
GLYPHS = {
    "pull-shark": '<path d="M-15,10C-6,10 -2,-4 2,-15C4,-4 10,4 15,10Z"/><path d="M-15,15q4,-4 7.5,0t7.5,0t7.5,0t7.5,0"/>',
    "quickdraw": '<path d="M5,-17L-9,3H0L-5,17L10,-4H1Z"/>',
    "yolo": '<path d="M0,-15V4"/><circle cx="0" cy="12" r="1.6" fill="currentColor"/><path d="M-11,-8L-11,0M11,-8L11,0"/>',
    "starstruck": '<path d="M0,-16L4.6,-5.2L16,-4.2L7.4,3.6L10,15L0,9L-10,15L-7.4,3.6L-16,-4.2L-4.6,-5.2Z"/>',
    "galaxy-brain": '<path d="M0,0m-2,0a2,2 0 1 1 2,2a5,5 0 1 1 -5,-5a8,8 0 1 1 8,8a11,11 0 1 1 -11,-11"/>',
    "pair-extraordinaire": '<circle cx="-7" cy="0" r="10"/><circle cx="7" cy="0" r="10"/>',
    "arctic-code-vault-contributor": '<path d="M0,-16V16M-14,-8L14,8M-14,8L14,-8"/><path d="M-4,-13L0,-9L4,-13M-4,13L0,9L4,13"/>',
    "mars-2020-contributor": '<path d="M-16,-12H16M0,-12V-6"/><circle cx="0" cy="0" r="6"/><path d="M6,0H17M-7,10H7M-4,6L-6,10M4,6L6,10"/>',
    "public-sponsor": '<path d="M0,14C-18,3 -14,-12 -6,-12C-2,-12 0,-9 0,-8C0,-9 2,-12 6,-12C14,-12 18,3 0,14Z"/>',
    "heart-on-your-sleeve": '<path d="M0,12C-15,2 -12,-10 -5,-10C-2,-10 0,-7 0,-6C0,-7 2,-10 5,-10C12,-10 15,2 0,12Z"/><path d="M12,-15L14,-11M15,-8L19,-7M8,-17L8,-13"/>',
    "open-sourcerer": '<path d="M-6,-9L-15,0L-6,9M6,-9L15,0L6,9M3,-13L-3,13"/>',
    "highlight": '<path d="M-9,-15H9V15L0,8L-9,15Z"/>',
}

def card_achievements(D):
    c = Card("achievements", 1280, 430, sample=D["s_ach"])
    earned = sum(1 for s, _ in ACH_ALL if s in D["ach"])
    c.t(44, 50, "GitHub Achievements", "f8", 26, C["text"])
    c.t(44, 74, f"{earned} of {len(ACH_ALL)} unlocked · tiers shown as x2, x3", "fm", 13, C["mute"])
    c.css.append("@keyframes spinin{from{transform:rotate(-220deg) scale(0);opacity:0}}.si{transform-box:fill-box;transform-origin:center;animation:spinin .9s cubic-bezier(.2,.9,.3,1.2) backwards}"
                 "@keyframes flipb{0%,86%{transform:scaleX(1)}91%{transform:scaleX(.04)}96%,100%{transform:scaleX(1)}}.fb{transform-box:fill-box;transform-origin:center;animation:flipb 11s ease-in-out infinite}")
    cols = [C["tan"], C["butter"], C["sage"], C["blush"]]
    R = 46
    hexp = lambda rad: " ".join(f"{r(rad * math.cos(math.radians(-90 + 60 * k)))},{r(rad * math.sin(math.radians(-90 + 60 * k)))}" for k in range(6))
    for i, (slug, name) in enumerate(ACH_ALL):
        row, col = divmod(i, 6)
        cx, cy = 1280 / 12 + col * (1280 / 6), 160 + row * 156
        got = slug in D["ach"]
        tier = D["ach"].get(slug, 0)
        color = cols[i % 4] if got else "#4A4D54"
        glyph = GLYPHS[slug].replace("currentColor", color)
        body = (f'<polygon points="{hexp(R)}" fill="{color}" fill-opacity="{".14" if got else ".04"}" stroke="{color}" stroke-width="{3 if got else 1.6}" stroke-linejoin="round" {"" if got else "stroke-dasharray=" + chr(34) + "4 6" + chr(34)}/>'
                f'<polygon points="{hexp(R - 9)}" fill="none" stroke="{color}" stroke-opacity=".28" stroke-linejoin="round"/>'
                f'<g fill="none" stroke="{color}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" opacity="{1 if got else .55}">{glyph}</g>')
        if got and tier > 1:
            body += f'<g transform="translate(26 -36)"><rect x="-17" y="-10" width="34" height="20" rx="10" fill="{color}" stroke="{C["bg"]}" stroke-width="3"/>{c.tx(0, 4.5, f"x{tier}", "f8", 12, C["ink"], "middle")}</g>'
        inner = f'<g class="fb" style="animation-delay:{r((i % 6) * .55)}s">{body}</g>' if got else body
        c.add(f'<g transform="translate({r(cx)} {cy})"><g class="si" style="animation-delay:{r(i * .07)}s">{inner}</g>'
              f'{c.tx(0, R + 28, name, "f7", 14, C["text"] if got else C["mute"], "middle")}'
              f'{c.tx(0, R + 46, "unlocked" if got else "locked", "fm", 11, C["sage"] if got else "#5A5D63", "middle")}</g>')
    return c

# =========================================================================== 10. competitive programming
# def card_cp(p, idx):
#     W, Hc = 310, 232
#     c = Card(f"cp-{p['slug']}", W, Hc + 16, frame=False)
#     col = C[p["color"]]
#     ink = C["ink"]
#     c.defs.append(f'<clipPath id="cc"><rect x="0" y="0" width="{W}" height="{Hc}" rx="18"/></clipPath>'
#                   '<linearGradient id="shn" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".42"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
#     c.css.append(f"@keyframes cfl{{0%,100%{{transform:translateY(0)}}50%{{transform:translateY(-6px)}}}}.cf{{animation:cfl 4.4s ease-in-out infinite;animation-delay:{idx * .5}s}}"
#                  f"@keyframes shn{{0%,60%{{transform:translateX(-120px)}}100%{{transform:translateX({W + 120}px)}}}}.sh{{animation:shn 5s ease-in-out infinite;animation-delay:{idx * .7}s}}"
#                  "@keyframes pg{from{transform:scaleX(0)}}.pg{transform-box:fill-box;transform-origin:0 50%;animation:pg 1.6s cubic-bezier(.2,.8,.2,1) both .3s}")
#     bw = W - 52
#     c.add(f'<g class="cf"><g transform="translate(0 12)"><rect width="{W}" height="{Hc}" rx="18" fill="{col}"/>'
#           f'<g clip-path="url(#cc)">'
#           f'<g transform="rotate(-12 230 70)" opacity=".13">{icon(p["slug"], 130, -20, 200, ink)}</g>'
#           f'<rect class="sh" x="0" y="-20" width="70" height="{Hc + 40}" fill="url(#shn)" transform="skewX(-16)"/></g>'
#           f'<circle cx="40" cy="42" r="21" fill="{ink}" fill-opacity=".12"/>{icon(p["slug"], 28, 30, 24, ink)}'
#           f'{c.tx(74, 49, p["name"], "f8", 21, ink)}'
#           f'{c.tx(26, 130, p["value"], "f8", 58, ink)}'
#           f'{c.tx(28, 156, p["unit"], "f7", 15, ink, extra="opacity=" + chr(34) + ".72" + chr(34))}'
#           f'<rect x="26" y="180" width="{bw}" height="8" rx="4" fill="{ink}" fill-opacity=".16"/>'
#           f'<rect class="pg" x="26" y="180" width="{r(bw * p["prog"])}" height="8" rx="4" fill="{ink}"/>'
#           f'{c.tx(26, 214, "@" + p["handle"], "fm", 12, ink, extra="opacity=" + chr(34) + ".78" + chr(34))}'
#           f'{c.tx(W - 26, 214, f"{int(p['prog'] * 100)}% of goal", "fm", 12, ink, "end", "opacity=" + chr(34) + ".78" + chr(34))}'
#           f'</g></g>')
#     return c

# =========================================================================== 11. projects
def card_project(p, idx):
    W, Hc = 630, 206
    c = Card(f"project-{p['repo']}", W, Hc + 16, frame=False)
    col, ink = C[p["color"]], C["ink"]
    c.defs.append(f'<clipPath id="pc"><rect width="{W}" height="{Hc}" rx="18"/></clipPath>'
                  '<linearGradient id="shn" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".4"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    c.css.append(f"@keyframes cfl{{0%,100%{{transform:translateY(0)}}50%{{transform:translateY(-5px)}}}}.cf{{animation:cfl 4.8s ease-in-out infinite;animation-delay:{idx * .6}s}}"
                 f"@keyframes shn{{0%,62%{{transform:translateX(-140px)}}100%{{transform:translateX({W + 140}px)}}}}.sh{{animation:shn 6s ease-in-out infinite;animation-delay:{idx * .8}s}}")
    lines = wrap(p["desc"], "f5", 16, W - 56)[:2]
    pub_w = tw("Public", "fm", 12) + 24
    body = (f'<rect width="{W}" height="{Hc}" rx="18" fill="{col}"/>'
            f'<g clip-path="url(#pc)"><circle cx="{W - 20}" cy="20" r="130" fill="#fff" opacity=".1"/>'
            f'<rect class="sh" x="0" y="-20" width="80" height="{Hc + 40}" fill="url(#shn)" transform="skewX(-16)"/></g>'
            f'{stroke_icon("book", 26, 28, 24, ink, 0)}'
            f'{c.tx(60, 49, p["repo"], "f8", 24, ink)}'
            f'<rect x="{r(W - 26 - pub_w)}" y="30" width="{r(pub_w)}" height="24" rx="12" fill="none" stroke="{ink}" stroke-opacity=".5"/>'
            f'{c.tx(W - 26 - pub_w / 2, 46.5, "Public", "fm", 12, ink, "middle")}')
    for k, ln in enumerate(lines):
        body += c.tx(28, 88 + k * 23, ln, "f5", 16, ink, extra='opacity=".82"')
    lw = tw("JavaScript", "fm", 12) + 38
    body += (f'<rect x="26" y="146" width="{r(lw)}" height="32" rx="16" fill="{ink}" fill-opacity=".12"/><circle cx="43" cy="162" r="5" fill="#F7DF1E" stroke="{ink}" stroke-opacity=".5"/>'
             f'{c.tx(56, 166.5, "JavaScript", "fm", 12, ink)}')
    x = 26 + lw + 12
    for slug in p["tech"]:
        body += f'<rect x="{r(x)}" y="146" width="32" height="32" rx="10" fill="{ink}" fill-opacity=".12"/>{icon(slug, x + 7, 153, 18, ink)}'
        x += 40
    c.add(f'<g class="cf"><g transform="translate(0 12)">{body}</g></g>')
    return c

# =========================================================================== 12. links, section headers, footer
def card_link(label, slug, idx):
    W, H = 172, 70
    c = Card(f"link-{label}", W, H, frame=False)
    col = on_dark(brand(slug))
    total = 24 + 10 + tw(label, "f7", 15)
    x = (W - total) / 2
    c.defs.append('<linearGradient id="ug" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#FF8A3D"/><stop offset=".5" stop-color="#FFD45C"/><stop offset="1" stop-color="#8FD694"/></linearGradient>'
                  '<filter id="gl" x="-30%" y="-400%" width="160%" height="900%"><feGaussianBlur stdDeviation="4"/></filter>')
    c.css.append(f"@keyframes ulp{{0%,100%{{transform:scaleX(.4);opacity:.65}}50%{{transform:scaleX(1);opacity:1}}}}.ul{{transform-box:fill-box;transform-origin:center;animation:ulp 2.8s ease-in-out infinite;animation-delay:{idx * .3}s}}"
                 "@keyframes bg{0%,100%{fill:#0F1012}50%{fill:#15171A}}")
    c.add(f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="16" fill="{C["bg"]}" stroke="{C["line"]}"/>'
          f'<rect class="ul" x="22" y="54" width="{W - 44}" height="3" rx="1.5" fill="url(#ug)" filter="url(#gl)" opacity=".8"/>'
          f'<rect class="ul" x="22" y="54" width="{W - 44}" height="3" rx="1.5" fill="url(#ug)"/>'
          f'{icon(slug, x, 17, 24, col)}{c.tx(x + 34, 35, label, "f7", 15, C["text"])}')
    return c

def card_section(title, kicker):
    c = Card("section-" + kicker, 1280, 100)
    c.css.append(DRAW_CSS)
    w = tw(title, "f8", 30)
    c.add(f'<g class="up">{c.tx(32, 58, kicker, "fm", 14, C["tan"])}{c.tx(32 + tw(kicker, "fm", 14) + 16, 60, title, "f8", 30, C["text"])}</g>')
    x = 32 + tw(kicker, "fm", 14) + 16 + w + 22
    c.add(f'<line x1="{r(x)}" y1="50" x2="1248" y2="50" stroke="{C["line"]}" stroke-width="2" stroke-linecap="round" stroke-dasharray="1 9"/>')
    return c

def card_footer():
    c = Card("footer", 1280, 140)
    text = CFG["footer"]
    size = 19
    w = tw(text, "fm", size)
    c.add(f'<line x1="40" y1="0" x2="1240" y2="0" stroke="{C["line"]}"/>')
    typewriter(c, "ft", (1280 - w) / 2, 80, [text], size, C["text"], C["tan"], 13, hold_frac=0.75)
    c.t(640, 114, "profile cards regenerate daily via GitHub Actions", "fm", 12, C["mute"], "middle")
    return c

# =========================================================================== build everything
def build_all(D):
    cards = {
        "header": card_header(D), "about": card_about(D), "tech": card_tech(D),
        "stats": card_stats(D), "langs": card_langs(D), "streak": card_streak(D),
        "tetris": card_tetris(D), "activity": card_activity(D), "trophies": card_trophies(D),
        "achievements": card_achievements(D),
        "section-cp": card_section("Competitive Programming", "04 /"),
        "section-projects": card_section("Featured Projects", "05 /"),
        "section-connect": card_section("Let's Connect", "06 /"),
        "footer": card_footer(),
    }
    for i, p in enumerate(CFG["platforms"]):
        cards[f"cp-{i + 1}"] = card_cp(p, i)
    for i, p in enumerate(CFG["projects"]):
        cards[f"project-{i + 1}"] = card_project(p, i)
    for i, (label, slug, _) in enumerate(CFG["links"]):
        cards[f"link-{i + 1}"] = card_link(label, slug, i)
    return cards

def readme():
    U = CFG["user"]
    img = lambda n, w="100%", alt="": f'<img src="profile/cards/{n}.svg" width="{w}" alt="{esc(alt or n)}">'
    cp = "".join(f'<a href="{p["url"]}">{img(f"cp-{i + 1}", "24%", p["name"])}</a>\n' for i, p in enumerate(CFG["platforms"]))
    pr = "".join(f'<a href="{p["url"]}">{img(f"project-{i + 1}", "49%", p["repo"])}</a>\n' for i, p in enumerate(CFG["projects"]))
    ln = "".join(f'<a href="{u}">{img(f"link-{i + 1}", "13.4%", l)}</a>\n' for i, (l, _, u) in enumerate(CFG["links"]))
    return f"""<div align="center">

{img("header", alt=f"{CFG['name']} — profile header")}

<img src="https://komarev.com/ghpvc/?username={U}&label=PROFILE+VIEWS&color=FF8A3D&style=flat-square&labelColor=0F1012" alt="profile views">

{img("about", alt="About me, as a chat")}

{img("tech", alt="Tech stack")}

{img("stats", "49%", "GitHub stats")}
{img("langs", "49%", "Most used languages")}

{img("streak", alt="Contribution streak")}

{img("tetris", alt="Contribution Tetris")}

{img("activity", alt="Contribution activity, last 60 days")}

{img("trophies", alt="Trophy cabinet")}

{img("achievements", alt="GitHub achievements")}

{img("section-cp", alt="Competitive Programming")}

{cp}
{img("section-projects", alt="Featured Projects")}

{pr}
{img("section-connect", alt="Let's Connect")}

{ln}
{img("footer", alt="Thanks for stopping by")}

</div>
"""

WORKFLOW = """name: profile-cards

on:
  schedule:
    - cron: "17 2 * * *"
  workflow_dispatch:
  push:
    paths:
      - "profile/**"

permissions:
  contents: write

jobs:
  render:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install fonttools pillow
      - name: Render cards
        run: python profile/render.py
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
      - name: Commit changes
        run: |
          git config user.name "github-actions[bot]"
          git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
          git add profile/cards
          git diff --staged --quiet || (git commit -m "chore: refresh profile cards" && git push)
"""

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    D = load_data()
    cards = build_all(D)
    for name, card in cards.items():
        svg = card.svg()
        (OUT / f"{name}.svg").write_text(svg, encoding="utf8")
        print(f"  {name:18s} {card.w}x{card.h}  {len(svg) / 1024:6.1f} KB")
    root = HERE.parent
    (root / "README.md").write_text(readme(), encoding="utf8")
    wf = root / ".github" / "workflows"
    wf.mkdir(parents=True, exist_ok=True)
    (wf / "profile-cards.yml").write_text(WORKFLOW, encoding="utf8")
    print("done")

if __name__ == "__main__":
    main()
