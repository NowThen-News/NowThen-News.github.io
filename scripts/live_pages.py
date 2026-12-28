#!/usr/bin/env python3
"""Builds /live.html and /live/<id>.html from the channel's own public feed: every live with its player, summary and timeline.
Reads only public pages, no key. Run by .github/workflows/live-pages.yml; `python3 scripts/live_pages.py --test` checks itself."""
import html, json, re, sys, urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HANDLE = "https://www.youtube.com/@NowThen.NewsChannel"
DATA = ROOT / "live" / "lives.json"
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015", "m": "http://search.yahoo.com/mrss/"}
# only our lives carry one of these lines; bulletins and Shorts do not
LIVE = re.compile(r"NowThen live coverage:|^(?:In|Coming up in) this live:", re.M)
SKIP = re.compile(r"^(?:🔔|NowThen live coverage:|Every new development|This is an interactive|Subscribe\b|Support |Researched, written|Narrated with|Sources:|Chapters:|https?:|#|Photo|Thumbnail)", re.I)
CHAPTER = re.compile(r"^((?:\d+:)?\d{1,2}:\d{2})\s+[-–—]?\s*(.+)$", re.M)
esc = lambda s: html.escape(str(s), quote=True)


def get(url):
    req = urllib.request.Request(url, headers={"user-agent": "Mozilla/5.0 (NowThen site builder)", "accept-language": "en"})
    return urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")


def seconds(t):
    n = 0
    for x in t.split(":"):
        n = n * 60 + int(x)
    return n


def lives_in(feed):
    out = {}
    for e in ET.fromstring(feed).findall("a:entry", NS):
        desc = e.findtext("m:group/m:description", "", NS) or ""
        vid = e.findtext("yt:videoId", "", NS)
        if LIVE.search(desc) and re.fullmatch(r"[\w-]{11}", vid):
            out[vid] = {"title": e.findtext("a:title", "", NS), "published": e.findtext("a:published", "", NS), "description": desc}
    return out


def page(title, about, body, path, ld=None):
    data = "" if ld is None else '<script type="application/ld+json">' + json.dumps(ld).replace("<", "\\u003c") + "</script>\n"
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(about[:200])}">
<link rel="canonical" href="https://www.nowthen.news/{path}">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;800&display=swap">
<link rel="stylesheet" href="/style.css">
{data}</head>
<body>
<main>
{body}
  <footer><nav><a href="/">Home</a><a href="/live.html">Live coverage</a><a href="/privacy.html">Privacy policy</a><a href="/terms.html">Terms of service</a></nav></footer>
</main>
</body>
</html>
"""


def player(vid, title):
    # the player loads only on a press, as the privacy policy says; without script the link opens YouTube
    src = f"https://www.youtube-nocookie.com/embed/{vid}?autoplay=1"
    return (f'  <a class="player" href="https://www.youtube.com/watch?v={vid}" data-src="{src}" aria-label="Play: {esc(title)}">'
            f'<img src="https://i.ytimg.com/vi/{vid}/hqdefault.jpg" alt=""><span aria-hidden="true">▶</span></a>\n'
            "  <script>document.querySelectorAll('a.player').forEach((a) => a.addEventListener('click', (e) => { e.preventDefault(); const f = document.createElement('iframe'); "
            "f.src = a.dataset.src; f.title = a.getAttribute('aria-label'); f.allow = 'autoplay; encrypted-media; picture-in-picture; fullscreen'; f.allowFullscreen = true; "
            "const d = document.createElement('div'); d.className = 'player'; d.append(f); a.replaceWith(d); f.focus(); }));</script>\n")


def live_body(vid, v, on_air):
    paras = [p.strip() for p in v["description"].split("\n\n")]
    text = [p for p in paras if p and not SKIP.search(p) and not CHAPTER.search(p)]
    marks = [(t, name.strip()) for t, name in CHAPTER.findall(v["description"])]
    b = f'  <h2>{"Live now" if on_air else "Live coverage, " + esc(v["published"][:10])}</h2>\n  <p class="lead">{esc(v["title"])}</p>\n' + player(vid, v["title"])
    if text:
        b += "  <section>\n    <h2>What happened</h2>\n" + "".join(f"    <p>{esc(p)}</p>\n" for p in text) + "  </section>\n"
    if marks:
        b += "  <section>\n    <h2>Timeline</h2>\n    <ul class=\"timeline\">\n" + "".join(
            f'      <li><a href="https://www.youtube.com/watch?v={vid}&amp;t={seconds(t)}s">{esc(t)}</a> {esc(name)}</li>\n' for t, name in marks) + "    </ul>\n  </section>\n"
    return b, (text[0] if text else v["title"])


def build(lives, on_air=None, root=ROOT):
    (root / "live").mkdir(exist_ok=True)
    order = sorted(lives, key=lambda k: lives[k]["published"], reverse=True)
    for vid in order:
        v = lives[vid]
        body, about = live_body(vid, v, vid == on_air)
        ld = {"@context": "https://schema.org", "@type": "VideoObject", "name": v["title"], "description": about, "uploadDate": v["published"],
              "thumbnailUrl": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg", "embedUrl": f"https://www.youtube.com/embed/{vid}"}
        (root / "live" / f"{vid}.html").write_text(page(f'{v["title"]} | NowThen', about, body, f"live/{vid}.html", ld))
    top = on_air if on_air in lives else (order[0] if order else None)
    body = "  <h1>NowThen live coverage</h1>\n" + (live_body(top, lives[top], top == on_air)[0] if top else '  <p class="lead">No live coverage yet.</p>\n')
    if len(order) > 1:
        body += "  <section>\n    <h2>Earlier live coverage</h2>\n    <ul class=\"timeline\">\n" + "".join(
            f'      <li><a href="/live/{k}.html">{esc(lives[k]["title"])}</a> {esc(lives[k]["published"][:10])}</li>\n' for k in order if k != top) + "    </ul>\n  </section>\n"
    (root / "live.html").write_text(page("Live coverage | NowThen News", "NowThen's live coverage of breaking news: the live player, what happened, and a timeline.", body, "live.html"))
    (root / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "".join(
        f"  <url><loc>https://www.nowthen.news/{p}</loc></url>\n" for p in ["", "live.html", *(f"live/{k}.html" for k in order)]) + "</urlset>\n")


def test():
    import tempfile
    desc = "The U.S. struck <Havana>.\n\nIn this live: the statement\n\nChapters:\n0:00 Opening\n1:02:03 Trump speaks\n\nSubscribe and tap the bell"
    feed = f"""<feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="{NS['yt']}" xmlns:media="{NS['m']}">
<entry><yt:videoId>abcdefghijk</yt:videoId><title>US attacks "Cuba"</title><published>2026-12-28T07:40:00+00:00</published><media:group><media:description>{esc(desc)}</media:description></media:group></entry>
<entry><yt:videoId>shortshorts</yt:videoId><title>A Short</title><published>2026-12-28T09:00:00+00:00</published><media:group><media:description>Sources: x</media:description></media:group></entry></feed>"""
    got = lives_in(feed)
    assert list(got) == ["abcdefghijk"]
    root = Path(tempfile.mkdtemp())
    build(got, "abcdefghijk", root)
    p = (root / "live" / "abcdefghijk.html").read_text()
    assert "&lt;Havana&gt;" in p and "<Havana>" not in p and "t=3723s" in p and "Subscribe" not in p
    assert "Live now" in (root / "live.html").read_text()
    print("ok")


def main():
    kept = json.loads(DATA.read_text()) if DATA.exists() else {"channel": "", "lives": {}}
    if not kept["channel"]:
        m = re.search(r'"(?:externalId|channelId)":"(UC[\w-]{22})"', get(HANDLE))
        if not m:
            sys.exit("the channel's id was not found")
        kept["channel"] = m[1]
    fresh = lives_in(get(f"https://www.youtube.com/feeds/videos.xml?channel_id={kept['channel']}"))
    kept["lives"].update(fresh)
    on_air = None
    try:
        now = get(f"https://www.youtube.com/channel/{kept['channel']}/live")
        m = re.search(r'<link rel="canonical" href="https://www\.youtube\.com/watch\?v=([\w-]{11})"', now)
        on_air = m[1] if m and '"isLiveNow":true' in now else None
    except OSError as e:
        print(f"live check failed: {e}")
    build(kept["lives"], on_air)
    DATA.write_text(json.dumps(kept, indent=1, ensure_ascii=False) + "\n")
    print(f"{len(fresh)} lives in the feed, {len(kept['lives'])} kept, on air: {on_air}")


test() if "--test" in sys.argv else main()
