"""Real Chromium UI flow against a running development or preview server."""
import argparse
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "artifacts"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:5173/")
    parser.add_argument("--device-scale-factor", type=float, default=1)
    args = parser.parse_args()
    local_libs = Path.home() / ".local/share/kr-tools/browser-libs"
    if local_libs.exists():
        os.environ["LD_LIBRARY_PATH"] = ":".join([
            str(local_libs / "usr/lib/x86_64-linux-gnu"),
            str(local_libs / "lib/x86_64-linux-gnu"), os.environ.get("LD_LIBRARY_PATH", ""),
        ])
        if (local_libs / "fonts.conf").exists():
            os.environ["FONTCONFIG_FILE"] = str(local_libs / "fonts.conf")
    ARTIFACTS.mkdir(exist_ok=True)
    logs, errors, checks = [], [], []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1440, "height": 1000},
                                device_scale_factor=args.device_scale_factor, reduced_motion="reduce")
        page.on("console", lambda message: logs.append(message.type + ": " + message.text))
        page.on("pageerror", lambda error: errors.append(str(error)))

        def scene(name):
            page.wait_for_function(
                "name => document.querySelector('iframe')?.contentWindow.krScene === name", arg=name, timeout=60_000)

        def click(x, y):
            box = page.frame_locator('iframe[title="制衡老王遊戲畫面"]').locator("#canvas").bounding_box()
            assert box
            page.mouse.click(box["x"] + x / 1920 * box["width"], box["y"] + y / 1080 * box["height"])
            page.wait_for_timeout(120)

        def press(key):
            page.keyboard.press(key)
            page.wait_for_timeout(120)

        def stored(key):
            raw = page.evaluate("key => localStorage.getItem(key)", key)
            return json.loads(raw) if raw is not None else None

        def fills_window():
            bounds = page.locator('.stage').bounding_box()
            assert bounds and bounds == {"x": 0, "y": 0, **page.viewport_size}
            assert page.locator('header, footer').count() == 0
            assert page.get_by_role('button', name='全螢幕').count() == 0
            assert page.evaluate("document.fullscreenElement === null")
            assert page.evaluate("document.documentElement.scrollHeight <= innerHeight && document.documentElement.scrollWidth <= innerWidth")

        def sharp_canvas(density=None):
            game = next(frame for frame in page.frames if '/game/index.html' in frame.url)
            game.wait_for_function('''({ width, height, density }) => {
              const canvas = document.getElementById('canvas'), box = canvas.getBoundingClientRect();
              const scale = Math.min(width / 1920, height / 1080);
              return innerWidth === width && innerHeight === height
                && (density === null || devicePixelRatio === density)
                && box.width === Math.max(1, Math.floor(1920 * scale))
                && box.height === Math.max(1, Math.floor(1080 * scale))
                && canvas.width === Math.round(box.width * devicePixelRatio)
                && canvas.height === Math.round(box.height * devicePixelRatio);
            }''', arg={**page.viewport_size, "density": density}, timeout=10_000)
            info = game.evaluate('''() => {
              const canvas = document.getElementById('canvas'), box = canvas.getBoundingClientRect();
              return { viewport: [innerWidth, innerHeight], buffer: [canvas.width, canvas.height], dpr: devicePixelRatio,
                display: [box.width, box.height],
                target: [Math.round(box.width * devicePixelRatio), Math.round(box.height * devicePixelRatio)],
                interpolation: getComputedStyle(canvas).imageRendering,
                smoothing: canvas.getContext('2d').imageSmoothingEnabled };
            }''')
            assert info['buffer'] == info['target'], info
            assert info['interpolation'] == 'pixelated', info
            assert info['smoothing'] is False, info
            return info

        try:
            page.goto(args.url, wait_until="domcontentloaded")
            page.get_by_role("heading", name="正在深入地城").wait_for()
            fills_window()
            page.screenshot(path=str(ARTIFACTS / "web-entry.png"))
            scene("menu")
            page.locator(".loading").wait_for(state="hidden")
            page.wait_for_timeout(500)
            fills_window()
            assert page.locator('iframe').bounding_box() == {"x": 0, "y": 0, **page.viewport_size}
            render_info = sharp_canvas()
            page.screenshot(path=str(ARTIFACTS / "web-menu.png"))
            checks.append("Automatic startup via the loading screen, Chinese fonts and menu rendering")
            print(checks[-1], flush=True)

            click(300, 600)
            scene("settings")
            click(554, 468)  # 40% master volume
            click(1450, 704)  # skill binding
            press("l")
            click(530, 815)
            scene("rename")
            name_field = page.frame_locator("iframe").get_by_role("textbox", name="玩家名稱")
            # Dispatch keyboard events so SDL's text-entry handling is exercised.
            page.keyboard.type("Ray Z9")
            assert name_field.input_value() == "Ray Z9"
            press("Enter")
            scene("settings")
            click(1650, 904)
            assert stored("kr.settings")["volumes"]["master"] == 40
            assert stored("kr.settings")["keys"]["skill"] == "l"
            assert stored("kr.settings")["defaultPlayerName"] == "Ray Z9"
            click(1450, 704)
            press("w")  # conflict must not replace the binding
            assert stored("kr.settings")["keys"]["skill"] == "l"
            press("Escape")  # cancel key capture
            page.screenshot(path=str(ARTIFACTS / "web-settings.png"))
            press("Escape")
            scene("menu")
            checks.append("English name entry, volume persistence, key rebinding and conflict handling")
            print(checks[-1], flush=True)

            click(300, 490)
            scene("prologue")
            press("Escape")
            scene("world")
            press("Enter")  # start dialogue
            page.wait_for_timeout(250)
            page.screenshot(path=str(ARTIFACTS / "web-dialogue.png"))
            for _ in range(6):
                press("Enter")
            scene("tutorial")
            press("Escape")
            scene("world")
            for _ in range(20):  # the father's farewell
                if page.evaluate("document.querySelector('iframe').contentWindow.krScene") == "opening":
                    break
                press("Enter")
            scene("opening")
            press("Escape")
            scene("subtitles")
            press("Escape")
            scene("world")
            page.wait_for_timeout(250)
            page.screenshot(path=str(ARTIFACTS / "web-companion.png"))
            for _ in range(6):  # the companion's greeting
                press("Enter")
            page.keyboard.down("d")
            page.wait_for_timeout(90)
            page.keyboard.up("d")
            press("Escape")
            scene("pause")
            click(430, 598)
            scene("saves")
            click(1000, 400)
            save = stored("kr.save.1")
            assert save and save["flags"]["father_talked"] is True
            assert save["player"]["name"] == "Ray Z9"
            assert save["world"]["mapId"] == "ruined_city"
            assert save["world"]["position"][0] > 432
            saved_position = save["world"]["position"]
            for slot, y in [(2, 590), (3, 770)]:
                click(1000, y)
                assert stored(f"kr.save.{slot}") is not None
            click(1000, 400)
            scene("confirm")
            press("Enter")  # cancel is the default
            scene("saves")
            page.screenshot(path=str(ARTIFACTS / "web-saves.png"))
            checks.append("Dialogue, tutorial, farewell, opening, companion, and save slots")
            print(checks[-1], flush=True)

            page.reload(wait_until="domcontentloaded")
            scene("menu")
            page.locator(".loading").wait_for(state="hidden")
            click(300, 680)
            scene("saves")
            click(1000, 400)
            scene("world")
            assert stored("kr.save.1")["world"]["position"] == saved_position
            assert stored("kr.settings")["volumes"]["master"] == 40
            page.screenshot(path=str(ARTIFACTS / "web-world.png"))
            checks.append("Reloading the website and restoring saved progress/settings")
            print(checks[-1], flush=True)

            page.set_viewport_size({"width": 1100, "height": 900})
            page.wait_for_timeout(300)
            fills_window()
            resized_render_info = sharp_canvas()
            assert resized_render_info['buffer'] != render_info['buffer']
            click(1550, 857)
            scene("pause")
            press("Escape")
            scene("world")
            # Move focus out of the game without adding website controls.
            page.evaluate("document.body.tabIndex = -1; document.body.focus()")
            scene("pause")
            page.screenshot(path=str(ARTIFACTS / "web-resize-pause.png"))
            checks.append("Scaled click coordinates and focus-loss pause")
            print(checks[-1], flush=True)

            resize_matrix = []
            for width, height in [(960, 540), (1918, 910), (2560, 1440), (1100, 900)]:
                page.set_viewport_size({"width": width, "height": height})
                fills_window()
                resize_matrix.append(sharp_canvas())
                click(430, 598)  # the same logical pause-menu button at every size
                scene("saves")
                press("Escape")
                scene("pause")
            # Exercise density changes without a CSS viewport resize, as when
            # moving an open game between monitors with different scaling.
            cdp = page.context.new_cdp_session(page)
            for density in [2, args.device_scale_factor]:
                cdp.send("Emulation.setDeviceMetricsOverride", {
                    **page.viewport_size, "deviceScaleFactor": density, "mobile": False,
                })
                resize_matrix.append(sharp_canvas(density))
                click(430, 598)
                scene("saves")
                press("Escape")
                scene("pause")
            assert stored("kr.save.1") == save, "Resizing changed the stored game"
            checks.append("Live viewport and pixel-density changes preserve state and click coordinates")
            print(checks[-1], flush=True)

            assert not errors, errors
            assert not any("Traceback (most recent call last)" in line for line in logs), logs[-10:]
            report = {"browser": browser.version, "render": render_info, "resizedRender": resized_render_info,
                      "resizeMatrix": resize_matrix,
                      "checks": checks, "pageErrors": errors, "result": "passed"}
            (ARTIFACTS / "browser-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
            print(json.dumps(report, ensure_ascii=False), flush=True)
        except Exception:
            page.screenshot(path=str(ARTIFACTS / "browser-failure.png"))
            print("\n".join(logs[-35:]), flush=True)
            raise
        finally:
            (ARTIFACTS / "browser-console.log").write_text("\n".join(logs), encoding="utf-8")
            browser.close()


if __name__ == "__main__":
    main()
