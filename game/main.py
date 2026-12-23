import asyncio
import sys
import traceback
import pygame


async def main():
    try:
        from core.app import App
        await App().run()
    except Exception:
        traceback.print_exc()
        if sys.platform == "emscripten":
            from platform import window
            window.console.error(traceback.format_exc())
            window.parent.postMessage("kr:error", window.location.origin)
        else:
            raise


asyncio.run(main())
