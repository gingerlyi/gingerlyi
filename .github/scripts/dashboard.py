# Renders a GitHub stats dashboard SVG (profile, streak, radar, 31-day graph, heatmap, stats, languages).
# Usage: GITHUB_TOKEN=... python dashboard.py <out.svg> [user] [data.json]   (data.json skips the API, for previews)
import base64, json, math, os, sys, urllib.request
from datetime import date

OUT = sys.argv[1]
USER = sys.argv[2] if len(sys.argv) > 2 else "gingerlyi"
HERE = os.path.dirname(os.path.abspath(__file__))
C = dict(bg="#161b33", panel="#1f2547", line="#2c335e", yel="#ffd23f", sky="#7cc6ff", mint="#8ef0d0",
         cream="#fff4e0", text="#e8e6f5", muted="#8f93b8", heat=["#2c335e", "#5a4b1e", "#8f7424", "#c9a22c", "#ffd23f"])

QUERY = """query($login:String!){user(login:$login){name login avatarUrl(size:240) bio company location
followers{totalCount} following{totalCount} pullRequests{totalCount} issues{totalCount} allRepos:repositories(ownerAffiliations:OWNER){totalCount}
repositories(ownerAffiliations:OWNER,isFork:false,first:100){nodes{stargazerCount
 languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name color}}}}}
contributionsCollection{totalCommitContributions totalPullRequestContributions totalIssueContributions
 totalPullRequestReviewContributions totalRepositoriesWithContributedCommits restrictedContributionsCount
 contributionCalendar{totalContributions weeks{contributionDays{date contributionCount weekday}}}}}}"""


def fetch():
    if len(sys.argv) > 3:
        return json.load(open(sys.argv[3], encoding="utf-8"))
    req = urllib.request.Request("https://api.github.com/graphql",
                                 json.dumps({"query": QUERY, "variables": {"login": USER}}).encode(),
                                 {"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}", "User-Agent": "profile-dashboard"})
    res = json.load(urllib.request.urlopen(req, timeout=30))
    if "errors" in res:
        sys.exit(f"GraphQL error: {res['errors']}")
    return res["data"]["user"]


def avatar(url):
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return f"data:{r.headers.get_content_type()};base64,{base64.b64encode(r.read()).decode()}"
    except Exception:
        return None


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def fmt(n):
    return f"{n / 1000:.1f}k" if n >= 1000 else str(n)


def clip(s, n):
    return s if len(s) <= n else s[: n - 1] + "…"


def card(x, y, w, h, s, fill):  # rectangle with stepped pixel corners
    p = [(x+2*s, y), (x+w-2*s, y), (x+w-2*s, y+s), (x+w-s, y+s), (x+w-s, y+2*s), (x+w, y+2*s),
         (x+w, y+h-2*s), (x+w-s, y+h-2*s), (x+w-s, y+h-s), (x+w-2*s, y+h-s), (x+w-2*s, y+h),
         (x+2*s, y+h), (x+2*s, y+h-s), (x+s, y+h-s), (x+s, y+h-2*s), (x, y+h-2*s), (x, y+2*s),
         (x+s, y+2*s), (x+s, y+s), (x+2*s, y+s)]
    return f'<polygon points="{" ".join(f"{a},{b}" for a, b in p)}" fill="{fill}"/>'


def T(x, y, s, size, fill, anchor="start", extra=""):
    if size < 22:  # Pixelify blurs C into O at small sizes; VT323 stays legible (needs ~1.35x size)
        size, extra = round(size * 1.35), extra + ' class="s"'
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" {extra}>{esc(s)}</text>'


def streaks(days):
    counts = [d["contributionCount"] for d in days]
    longest = run = 0
    for c in counts:
        run = run + 1 if c else 0
        longest = max(longest, run)
    i = len(counts) - 1
    if i >= 0 and counts[i] == 0:  # today not done yet doesn't break the streak
        i -= 1
    cur = 0
    while i >= 0 and counts[i]:
        cur, i = cur + 1, i - 1
    return cur, longest


def rank(commits, prs, issues, reviews, stars, followers):  # github-readme-stats rank formula
    exp_cdf = lambda x: 1 - 2 ** -x
    log_cdf = lambda x: x / (1 + x)
    score = (2 * exp_cdf(commits / 250) + 3 * exp_cdf(prs / 50) + exp_cdf(issues / 25) + exp_cdf(reviews / 2)
             + 4 * log_cdf(stars / 50) + log_cdf(followers / 10)) / 12
    pct = (1 - score) * 100
    for t, lvl in zip([1, 12.5, 25, 37.5, 50, 62.5, 75, 87.5, 100], ["S", "A+", "A", "A-", "B+", "B", "B-", "C+", "C"]):
        if pct <= t:
            return lvl, pct
    return "C", pct


def render(u, avatar_uri):
    cc = u["contributionsCollection"]
    cal = cc["contributionCalendar"]
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    total = cal["totalContributions"]
    cur, longest = streaks(days)
    commits = cc["totalCommitContributions"] + cc["restrictedContributionsCount"]
    prs, issues = cc["totalPullRequestContributions"], cc["totalIssueContributions"]
    reviews, contributed = cc["totalPullRequestReviewContributions"], cc["totalRepositoriesWithContributedCommits"]
    repos = u["repositories"]["nodes"]
    stars = sum(r["stargazerCount"] for r in repos)
    followers = u["followers"]["totalCount"]
    langs = {}
    for r in repos:
        for e in r["languages"]["edges"]:
            n = e["node"]["name"]
            size, color = langs.get(n, (0, e["node"]["color"]))
            langs[n] = (size + e["size"], color or C["muted"])
    top = sorted(langs.items(), key=lambda kv: -kv[1][0])[:5]
    lang_total = sum(v[0] for _, v in top) or 1
    level, pct = rank(commits, u["pullRequests"]["totalCount"], u["issues"]["totalCount"], reviews, stars, followers)

    W, H = 1280, 720
    o = [card(0, 0, W, H, 6, C["yel"]), card(6, 6, W - 12, H - 12, 6, C["bg"])]
    for x, y, w, h in [(30, 30, 440, 660), (500, 30, 750, 170), (500, 215, 750, 185), (500, 415, 750, 275)]:
        o.append(card(x, y, w, h, 4, C["panel"]))

    # --- profile ---
    if avatar_uri:
        o.append(f'<clipPath id="av"><circle cx="110" cy="115" r="58"/></clipPath>'
                 f'<image href="{avatar_uri}" x="52" y="57" width="116" height="116" clip-path="url(#av)" preserveAspectRatio="xMidYMid slice"/>')
    o.append(f'<circle cx="110" cy="115" r="60" fill="none" stroke="{C["yel"]}" stroke-width="5" class="g"/>')
    y = 96
    o.append(T(196, y, clip(u["name"] or u["login"], 20), 24, C["cream"]))
    y += 28
    o.append(T(196, y, "@" + u["login"], 18, C["sky"]))
    for icon, val in [("", u.get("bio")), ("@ ", u.get("company")), ("> ", u.get("location"))]:
        if val and y < 200:
            y += 26
            o.append(T(196, y, clip(icon + " ".join(val.split()), 26), 16, C["muted"] if not icon else C["text"]))

    for cx, num, label in [(105, u["allRepos"]["totalCount"], "Repos"), (250, followers, "Followers"),
                           (395, u["following"]["totalCount"], "Following")]:
        o += [T(cx, 262, fmt(num), 30, C["cream"], "middle"), T(cx, 288, label, 15, C["muted"], "middle")]
    o.append(f'<path d="M60 318h380" stroke="{C["line"]}" stroke-width="2"/>')

    # --- streak ---
    o += [T(105, 385, fmt(total), 34, C["cream"], "middle"), T(105, 432, "Total Contributions", 14, C["muted"], "middle"),
          T(395, 385, fmt(longest), 34, C["cream"], "middle"), T(395, 432, "Longest Streak", 14, C["muted"], "middle"),
          f'<path d="M178 336v80M322 336v80" stroke="{C["line"]}" stroke-width="2"/>',
          f'<circle cx="250" cy="372" r="38" fill="none" stroke="{C["line"]}" stroke-width="7" class="g"/>',
          f'<circle cx="250" cy="372" r="38" fill="none" stroke="{C["yel"]}" stroke-width="7" pathLength="100" '
          f'stroke-dasharray="100 100" transform="rotate(-90 250 372)" class="g ring"/>',
          # pixel flame on top of the ring
          f'<g class="flame" transform="translate(0 -16)"><path d="M246 338h8v4h4v8h4v8h-4v4h-16v-4h-4v-8h4v-8h4z" fill="{C["yel"]}"/>'
          f'<path d="M248 350h4v4h4v4h-12v-4h4z" fill="#ff9d2e"/></g>',
          T(250, 385, fmt(cur), 34, C["cream"], "middle"), T(250, 432, "Current Streak", 14, C["muted"], "middle")]

    # --- radar ---
    cx, cy, R = 250, 590, 72
    axes = [("Commits", commits), ("PRs", prs), ("Issues", issues), ("Reviews", reviews), ("Repos", contributed)]
    mx = max(v for _, v in axes) or 1
    ang = [math.radians(-90 + 72 * i) for i in range(5)]
    pt = lambda r, a: f"{cx + r * math.cos(a):.1f},{cy + r * math.sin(a):.1f}"
    for k in (1, 2, 3):
        o.append(f'<polygon points="{" ".join(pt(R * k / 3, a) for a in ang)}" fill="none" stroke="{C["line"]}" stroke-width="2" class="g"/>')
    o += [f'<path d="M{cx} {cy}L{pt(R, a)}" stroke="{C["line"]}" stroke-width="2" class="g"/>' for a in ang]
    shape = " ".join(pt(R * max(0.06, math.sqrt(v / mx)), a) for (_, v), a in zip(axes, ang))
    o.append(f'<polygon points="{shape}" fill="{C["yel"]}" fill-opacity=".25" stroke="{C["yel"]}" stroke-width="3" '
             f'stroke-linejoin="round" class="g pop"/>')
    for (name, v), a in zip(axes, ang):
        lx, ly = cx + (R + 34) * math.cos(a), cy + (R + 24) * math.sin(a)
        anchor = "middle" if abs(math.cos(a)) < .3 else ("start" if math.cos(a) > 0 else "end")
        if ly < cy - R:
            ly -= 14
        o += [T(f"{lx:.0f}", f"{ly:.0f}", name, 14, C["text"], anchor), T(f"{lx:.0f}", f"{ly + 18:.0f}", fmt(v), 15, C["yel"], anchor)]

    # --- 31-day line graph ---
    last = days[-31:]
    gx, gy, gw, gh = 560, 70, 660, 95
    peak = max([d["contributionCount"] for d in last] + [1])
    step = gw / (len(last) - 1)
    pts = [(gx + i * step, gy + gh - d["contributionCount"] / peak * gh) for i, d in enumerate(last)]
    o.append(T(530, 56, "Contributions · last 31 days", 16, C["yel"]))
    for k in range(3):
        yy = gy + gh * k / 2
        o += [f'<path d="M{gx} {yy:.0f}h{gw}" stroke="{C["line"]}" stroke-width="1" stroke-dasharray="4 4"/>',
              T(gx - 10, f"{yy + 4:.0f}", round(peak * (1 - k / 2)), 11, C["muted"], "end")]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    o += [f'<polygon points="{gx},{gy + gh} {line} {gx + gw},{gy + gh}" fill="{C["sky"]}" fill-opacity=".14" class="g fade"/>',
          f'<polyline points="{line}" fill="none" stroke="{C["sky"]}" stroke-width="3" stroke-linejoin="round" pathLength="1" class="g draw"/>']
    o += [f'<rect x="{x - 3:.0f}" y="{y - 3:.0f}" width="6" height="6" fill="{C["cream"]}" class="fade"/>' for x, y in pts]
    for i in range(0, len(last), 5):
        dt = date.fromisoformat(last[i]["date"])
        o.append(T(f"{gx + i * step:.0f}", 188, f"{dt.month}/{dt.day}", 11, C["muted"], "middle"))

    # --- heatmap ---
    o.append(T(530, 245, f"{total:,} contributions in the last year", 18, C["cream"]))
    hx, hy, cs = 575, 278, 12
    nz = sorted(d["contributionCount"] for d in days if d["contributionCount"])
    q = [nz[int(len(nz) * f)] for f in (.25, .5, .75)] if nz else [1, 1, 1]
    lvl = lambda c: 0 if c == 0 else 1 + sum(c > t for t in q)
    prev_month = None
    cells = {i: [] for i in range(5)}
    for col, w in enumerate(cal["weeks"]):
        m = date.fromisoformat(w["contributionDays"][0]["date"]).month
        if prev_month is not None and m != prev_month:
            o.append(T(hx + col * cs, hy - 8, date(2000, m, 1).strftime("%b"), 12, C["muted"]))
        prev_month = m
        for d in w["contributionDays"]:
            cells[lvl(d["contributionCount"])].append(f'M{hx + col * cs} {hy + d["weekday"] * cs}h10v10h-10z')
    o += [f'<path d="{"".join(p)}" fill="{C["heat"][k]}"/>' for k, p in cells.items() if p]
    o += [T(hx - 10, hy + r * cs + 9, n, 11, C["muted"], "end") for r, n in [(1, "Mon"), (3, "Wed"), (5, "Fri")]]
    lx = 1080
    o.append(T(lx - 8, 389, "Less", 11, C["muted"], "end"))
    o += [f'<rect x="{lx + k * 14}" y="380" width="10" height="10" fill="{c}"/>' for k, c in enumerate(C["heat"])]
    o.append(T(lx + 76, 389, "More", 11, C["muted"]))

    # --- stats + rank ---
    o.append(T(530, 450, f"{u['login']}'s GitHub Stats", 18, C["yel"]))
    rows = [("*", "Total Stars Earned", stars), ("o", "Total Commits (last year)", commits),
            ("+", "Total PRs", u["pullRequests"]["totalCount"]), ("!", "Total Issues", u["issues"]["totalCount"]),
            ("#", "Contributed to (last year)", contributed)]
    for i, (ic, label, v) in enumerate(rows):
        yy = 482 + i * 22
        o += [f'<rect x="532" y="{yy - 10}" width="8" height="8" fill="{[C["yel"], C["sky"], C["mint"], "#ff7a7a", "#c49bff"][i]}"/>',
              T(552, yy, label, 15, C["text"]), T(900, yy, fmt(v), 15, C["cream"], "end")]
    rx, ry = 1110, 512
    o += [f'<circle cx="{rx}" cy="{ry}" r="56" fill="none" stroke="{C["line"]}" stroke-width="12" class="g"/>',
          f'<circle cx="{rx}" cy="{ry}" r="56" fill="none" stroke="{C["yel"]}" stroke-width="12" pathLength="100" '
          f'stroke-dasharray="{100 - pct:.1f} 100" transform="rotate(-90 {rx} {ry})" class="g rank"/>',
          T(rx, ry + 13, level, 38, C["cream"], "middle")]

    # --- top languages ---
    for i, (name, (size, color)) in enumerate(top):
        yy = 600 + i * 18
        share = size / lang_total
        o += [T(530, yy + 9, clip(name, 14), 14, C["text"]),
              f'<rect x="660" y="{yy}" width="470" height="10" fill="{C["line"]}"/>',
              f'<rect x="660" y="{yy}" width="{max(4, 470 * share):.0f}" height="10" fill="{color}" class="bar"/>',
              T(1220, yy + 9, f"{share * 100:.1f}%", 13, C["muted"], "end")]
    if not top:
        o.append(T(530, 620, "No public language data yet", 14, C["muted"]))

    b64 = lambda n: base64.b64encode(open(os.path.join(HERE, n), "rb").read()).decode()
    css = (f"@font-face{{font-family:P;src:url(data:font/woff;base64,{b64('pixelify.woff')}) format('woff')}}"
           f"@font-face{{font-family:V;src:url(data:font/woff;base64,{b64('vt323.woff')}) format('woff')}}"
           "text{font-family:P,monospace}.s{font-family:V,monospace}.g{shape-rendering:geometricPrecision}"
           f".ring{{animation:ring 1.4s ease-out both}}@keyframes ring{{from{{stroke-dasharray:0 100}}}}"
           f".rank{{animation:rank 1.6s ease-out both}}@keyframes rank{{from{{stroke-dasharray:0 100}}}}"
           ".draw{stroke-dasharray:1;stroke-dashoffset:1;animation:draw 2s ease-out .2s forwards}"
           "@keyframes draw{to{stroke-dashoffset:0}}"
           ".fade{opacity:0;animation:fade .8s ease-out 1.2s forwards}@keyframes fade{to{opacity:1}}"
           ".bar{transform-box:fill-box;transform-origin:left;animation:bar 1.2s ease-out both}"
           "@keyframes bar{from{transform:scaleX(0)}}"
           ".pop{transform-box:fill-box;transform-origin:center;animation:pop 1s ease-out both}"
           "@keyframes pop{from{transform:scale(0)}}"
           ".flame{transform-box:fill-box;transform-origin:bottom;animation:fl 1.2s steps(2) infinite}"
           "@keyframes fl{50%{transform:scaleY(.85)}}")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
            f'shape-rendering="crispEdges"><title>{esc(u["login"])} GitHub dashboard</title>'
            f'<style>{css}</style>{"".join(o)}</svg>')


if __name__ == "__main__":
    u = fetch()
    svg = render(u, avatar(u["avatarUrl"]) if u.get("avatarUrl") else None)
    os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
    open(OUT, "w", encoding="utf-8").write(svg)
    print(f"wrote {OUT} ({len(svg) // 1024} KB)")
