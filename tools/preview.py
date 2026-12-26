"""Build a local preview of the live home page with the new skin applied.

The live page is server-rendered, so its HTML is the real markup; this script
only swaps the stylesheet for the local one and injects the new elements, so
the skin can be checked at 390 and 1280 before anything is pushed.

Usage: python3 tools/preview.py            (writes /tmp/pv/home-<theme>.html)
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIVE = "https://beyond-the-riff.ethiodeploy.app/"
OUT = "/tmp/pv"

PLAYER = """
<div class="riff-player" data-riff-player>
  <button type="button" class="riff-btn" data-riff-toggle aria-pressed="false" aria-label="Play the riff">
    <span class="riff-btn__icon" aria-hidden="true">
      <svg class="rp-play" viewBox="0 0 24 24" fill="currentColor"><path d="M7 4.5v15l13-7.5z"/></svg>
      <svg class="rp-stop" viewBox="0 0 24 24" fill="currentColor"><rect x="5.5" y="5.5" width="13" height="13"/></svg>
    </span>
    <span class="riff-btn__label">Riff</span>
    <span class="riff-bars" aria-hidden="true"><i></i><i></i><i></i></span>
  </button>
  <audio data-riff-audio loop preload="none" src="/static/audio/riff.mp3"></audio>
</div>
"""


def build(theme):
    with open(os.path.join(OUT, "live.html"), encoding="utf-8") as fh:
        html = fh.read()

    # local stylesheets, in order, after the live one is dropped
    html = re.sub(
        r'<link rel="stylesheet" href="/static/css/style\.css\?v=[^"]*">',
        '<link rel="stylesheet" href="file://%s/static/css/style.css">\n'
        '  <link rel="stylesheet" href="file://%s/static/css/blood.css">'
        % (ROOT, ROOT),
        html,
    )
    html = html.replace("<head>", '<head>\n  <base href="%s">' % LIVE, 1)
    # pin the theme instead of reading the visitor's saved one
    html = html.replace("document.documentElement.setAttribute('data-theme', saved || system);",
                        "document.documentElement.setAttribute('data-theme', '%s');" % theme)

    # the stain on the hero
    html = html.replace('<section class="hero">',
                        '<section class="hero">\n  <span class="hero__splat" aria-hidden="true"></span>', 1)

    # the marquee runs off the press, and bleeds into the collection
    html = html.replace('<div class="marquee" aria-hidden="true">',
                        '<div class="marquee-wrap">\n<div class="marquee" aria-hidden="true">', 1)
    html = html.replace('</div>\n</div>\n\n<section class="section" id="collection">',
                        '</div>\n</div>\n</div>\n\n'
                        '<section class="section" id="collection">', 1)

    # one divider mid-page, where the eye needs a break
    html = html.replace('<section class="section section--tight">\n  <div class="wrap">\n    <ul class="specs">',
                        '<div class="bleed" aria-hidden="true"></div>\n'
                        '<section class="section section--tight">\n  <div class="wrap">\n    <ul class="specs">', 1)

    html = html.replace("</body>", PLAYER + "</body>", 1)

    path = os.path.join(OUT, "home-%s.html" % theme)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(html)
    return path


def shot(html, name, width, height):
    png = os.path.join(OUT, name + ".png")
    subprocess.run([
        "google-chrome", "--headless=new", "--disable-gpu", "--no-sandbox",
        "--allow-file-access-from-files", "--hide-scrollbars",
        "--force-device-scale-factor=1",
        "--window-size=%d,%d" % (width, height),
        "--screenshot=" + png, "file://" + html,
    ], capture_output=True)
    print(png)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for theme in ("dark", "light"):
        path = build(theme)
        shot(path, "d-%s" % theme, 1280, 900)
        shot(path, "d-%s-full" % theme, 1280, 3400)
        shot(path, "m-%s" % theme, 390, 844)
        shot(path, "m-%s-full" % theme, 390, 3000)
