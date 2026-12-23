"""Build the Pygame archive and copy its complete output into Vite public/."""
from pathlib import Path
import hashlib
import shutil
import subprocess
import sys
import re

ROOT = Path(__file__).resolve().parents[1]


def main():
    source = ROOT / "game" / "build" / "web"
    source.mkdir(parents=True, exist_ok=True)
    result = subprocess.run([
        sys.executable, "-m", "pygbag", "--build", "--no_opt", "--ume_block", "0",
        "--can_close", "1",
        "--width", "1920", "--height", "1080",
        "--title", "制衡老王", "--package", "edu.kr.preview", str(ROOT / "game"),
    ], cwd=ROOT, text=True, capture_output=True)
    if result.returncode:
        print(result.stdout)
        print(result.stderr, file=sys.stderr)
        raise SystemExit(result.returncode)
    target = ROOT / "web" / "public" / "game"
    target.mkdir(parents=True, exist_ok=True)
    for path in source.iterdir():
        if path.is_file():
            shutil.copy2(path, target / path.name)
    index = target / "index.html"
    html = index.read_text(encoding="utf-8")
    html = html.replace('<html lang="en-us">', '<html lang="zh-Hant">')
    for archive_name in ("game.apk", "game.tar.gz"):
        archive_version = hashlib.sha256((target / archive_name).read_bytes()).hexdigest()[:12]
        html = html.replace(f'"{archive_name}"', f'"{archive_name}?v={archive_version}"')
    # Our runtime synchronizes CSS size and physical display pixels. Keep
    # the stock handler from independently resizing the same SDL buffer.
    html = html.replace('width="1px"\nheight="1px"', 'width="1920"\nheight="1080"', 1)
    html = html.replace('user_canvas_managed : 0,', 'user_canvas_managed : 1,')
    # The upstream 0.9.3 BrowserFS URL is missing; serve the verified MIT bundle.
    html = re.sub(r'<script src="[^"]*/browserfs\.min\.js"></script>',
                  '<script src="./browserfs.min.js"></script>', html)
    shutil.copy2(ROOT / "scripts" / "vendor" / "browserfs.min.js", target / "browserfs.min.js")
    shutil.copy2(ROOT / "scripts" / "vendor" / "BrowserFS-LICENSE.txt", target / "BrowserFS-LICENSE.txt")
    html = html.replace('platform.document.body.style.background = "#7f7f7f"',
                        'platform.document.body.style.background = "#100e10"')
    html = html.replace('gui_divider : 2,', 'gui_divider : 1,')
    # Vite serves .gz with Content-Encoding: gzip; fetch may already decode it.
    # Accept either the original compressed archive or an HTTP-decoded tar.
    html = html.replace('tarfile.open(fileobj=archive, mode="r:gz")',
                        'tarfile.open(fileobj=archive, mode="r:*")')
    # The stock 0.9.3 template can wait for a click even with --ume_block=0.
    # Game loading starts on page entry; preview sounds follow in-game input.
    html = html.replace('if not platform.window.MM.UME:',
                        'if platform.window.config.ume_block and not platform.window.MM.UME:', 1)
    # Preserve the runtime stream while making Python startup failures visible
    # in the browser developer console, where our browser checks collect them.
    bridge = '''
class BrowserStream:
    def __init__(self, original):
        self.original = original
    def __getattr__(self, name):
        return getattr(self.original, name)
    def write(self, text):
        result = self.original.write(text)
        if text.strip():
            platform.window.console.log(str(text))
        return result
    def flush(self):
        return self.original.flush()

sys.stdout = BrowserStream(sys.stdout)
sys.stderr = BrowserStream(sys.stderr)
'''
    html = html.replace('# do not rename', bridge + '\n# do not rename', 1)
    guarded = '''async def guarded_custom_site():
    try:
        await custom_site()
    except Exception:
        import traceback
        platform.window.console.error(traceback.format_exc())
        platform.window.parent.postMessage("kr:error", platform.window.location.origin)

asyncio.run(guarded_custom_site())'''
    html = html.replace('asyncio.run( custom_site() )', guarded, 1)
    # Reverse proxies/CDNs may retain .js for hours despite Vite's no-cache.
    # Change the URL with its contents so a rebuilt game loads matching code.
    canvas_source = ROOT / "web" / "runtime" / "canvas.js"
    canvas_name = "canvas-" + hashlib.sha256(canvas_source.read_bytes()).hexdigest()[:12] + ".js"
    audio_source = ROOT / "web" / "runtime" / "audio.js"
    audio_name = "audio-" + hashlib.sha256(audio_source.read_bytes()).hexdigest()[:12] + ".js"
    audio_assets = ROOT / "game" / "assets" / "audio"
    audio_hash = hashlib.sha256()
    for clip in sorted(audio_assets.glob("*.ogg")):
        audio_hash.update(clip.name.encode())
        audio_hash.update(clip.read_bytes())
    audio_version = audio_hash.hexdigest()[:12]
    shutil.copytree(audio_assets, target / "audio", dirs_exist_ok=True)
    shutil.copy2(audio_source, target / audio_name)
    custom = '''<style>
html, body { background: #100e10 !important; overflow: hidden; }
#pyconsole, #crt { display: none !important; }
#infobox { background: #1a1410; color: #d5c3a1; border: 1px solid #705032; font: 14px sans-serif; }
canvas { outline: none; image-rendering: pixelated; }
@font-face { font-family: "KR Input"; src: url('../fonts/NotoSansTC.ttf') format('truetype'); font-display: swap; }
#player-name {
    position: fixed;
    z-index: 1000;
    box-sizing: border-box;
    border: 1px solid #e1ad61;
    border-radius: 0;
    outline: none;
    background: #100e10;
    color: #d5c3a1;
    caret-color: #e1ad61;
    font-family: "KR Input", sans-serif;
}
#player-name::selection { background: #634628; color: #fff0cf; }
</style>''' + f'<script src="./{canvas_name}" defer></script>'
    custom += f'<script src="./{audio_name}" data-version="{audio_version}" defer></script>'
    index.write_text(html.replace('</head>', custom + '\n</head>'), encoding="utf-8")
    shutil.copy2(canvas_source, target / canvas_name)
    fonts = ROOT / "web" / "public" / "fonts"
    fonts.mkdir(exist_ok=True)
    shutil.copy2(ROOT / "game" / "assets" / "fonts" / "NotoSansTC.ttf", fonts / "NotoSansTC.ttf")
    shutil.copy2(ROOT / "game" / "assets" / "fonts" / "NotoSansTC-OFL.txt", fonts / "OFL.txt")
    print(f"Game archive built: {target.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
