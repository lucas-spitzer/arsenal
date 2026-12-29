import base64
import subprocess
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

from app.mathesys.content import Manifest, Style
from playwright.sync_api import sync_playwright


class Overflow(ValueError):
    pass


def image(data, kind):
    if not data:
        return ""
    encoded = base64.b64encode(data).decode("ascii")
    return f'<img class="{kind}" src="data:image/png;base64,{encoded}">'


def poster(config, manifest, logo=None, illustration=None, *, executable=None):
    style = Style.model_validate(config["style"])
    plan = Manifest.model_validate(manifest)
    layout = config["layout"]
    cards = []
    for i, point in enumerate(plan.points, 1):
        marker = f"{i:02} / " if layout == "Panels" else ""
        cards.append(
            f"<section><b>{marker}{escape(point.label)}</b>"
            f"<div>{escape(point.detail)}</div></section>"
        )
    connector = "<center>↓</center>" if layout == "Diagram" else ""
    html = f"""<!doctype html><meta charset="utf-8">
    <style>
    * {{box-sizing:border-box;overflow-wrap:anywhere}}
    body {{margin:0;background:{style.paper};color:{style.ink};font:42px/1.18 {style.font},sans-serif}}
    main {{padding:120px 84px 180px;height:1920px;display:flex;flex-direction:column;justify-content:center;gap:40px}}
    main>* {{flex:none}}
    header {{display:flex;align-items:center;gap:20px;font-size:34px;letter-spacing:2px}}
    .logo {{max-width:190px;max-height:84px}}
    .art {{width:100%;height:340px;object-fit:contain}}
    h1 {{font-size:1.85em;line-height:1.05;margin:0}}
    section {{padding:22px 28px;border-left:10px solid {style.accent};background:color-mix(in srgb,{style.accent} 8%,transparent)}}
    b,center {{color:{style.accent}}}
    .Panels section+section {{margin-top:20px}}
    .Table section {{display:grid;grid-template-columns:32% 1fr;gap:20px;border:0;border-top:3px solid {style.accent}}}
    .Diagram section {{border:4px solid {style.accent};border-radius:36px;text-align:center}}
    footer {{border-top:8px solid {style.accent};padding-top:24px;font-weight:bold}}
    </style><main><header>{image(logo, "logo")}{escape(style.brand)}</header>
    <h1>{escape(plan.headline)}</h1>{image(illustration, "art")}
    <article class="{escape(layout)}">{connector.join(cards)}</article>
    <footer>{escape(plan.takeaway)}</footer></main>"""
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=executable)
        page = browser.new_page(viewport={"width": 1080, "height": 1920}, offline=True)
        page.set_content(html)
        for size in range(46, 31, -2):
            page.evaluate("(n) => {document.body.style.fontSize = n+'px'}", size)
            if page.evaluate("""() => {
                const main = document.querySelector('main')
                return main.firstChild.offsetTop >= 100 &&
                    main.lastChild.getBoundingClientRect().bottom <= 1760 &&
                    main.scrollWidth <= 1080 && [...document.images].every(i=>i.naturalWidth)
            }"""):
                return page.screenshot()
    raise Overflow("Shorten the headline, points or brand to fit the poster.")


def encode(audio: bytes, png: bytes | None = None) -> bytes:
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "sound").write_bytes(audio)
        args = ["ffmpeg", "-nostdin", "-loglevel", "error"]
        if png:
            (root / "frame.png").write_bytes(png)
            args += [
                "-loop",
                "1",
                "-framerate",
                "5",
                "-i",
                "frame.png",
                "-i",
                "sound",
                "-c:v",
                "libx264",
                "-threads",
                "2",
                "-tune",
                "stillimage",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-shortest",
                "-movflags",
                "+faststart",
                "out.mp4",
            ]
        else:
            args += [
                "-i",
                "sound",
                "-vn",
                "-c:a",
                "libmp3lame",
                "-b:a",
                "160k",
                "out.mp3",
            ]
        subprocess.run(args, cwd=root, check=True, timeout=300, capture_output=True)
        return (root / args[-1]).read_bytes()
