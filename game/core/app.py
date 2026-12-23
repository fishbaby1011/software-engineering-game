import asyncio
import json
import os
import sys
from pathlib import Path
import pygame
from core.scenes import SceneStack
from core.input import Input
from core.audio import Audio
from adapters.storage import create_storage
from domain.session import GameSession
from services.saves import SaveService, SettingsService
from services.content import ContentRepository
from systems.dev import DevMode, requested
from systems.world import World
from ui.painter import Painter, Viewport, SIZE
from ui import theme as T


class App:
    @property
    def dirty(self):
        return getattr(self, "_dirty", False)

    @dirty.setter
    def dirty(self, value):
        changed = getattr(self, "_dirty", None) != bool(value)
        self._dirty = bool(value)
        if changed and sys.platform == "emscripten":
            from platform import window
            window.parent.postMessage("kr:dirty:" + ("true" if value else "false"), window.location.origin)

    def __init__(self):
        self.root = Path(__file__).resolve().parents[1]
        if sys.platform == "emscripten":
            pygame.display.init()
            pygame.font.init()
        else:
            pygame.init()
        pygame.display.set_caption("制衡老王 · 開發預覽")
        self.browser = None
        if sys.platform == "emscripten":
            from platform import window as browser
            self.browser = browser
            window = pygame.display.set_mode(self.browser_display_size())
            self.browser.krFitGameCanvas()
        else:
            window = pygame.display.set_mode((1280, 720), pygame.RESIZABLE)
        self.viewport = Viewport(window)
        self.paint = Painter(self.root / "assets")
        storage = create_storage(os.environ.get("KR_SAVE_DIR", str(self.root.parent / ".local-data")))
        self.settings_service = SettingsService(storage)
        self.settings, notice = self.settings_service.load()
        self.dev = DevMode(requested(self.browser))
        self.official_saves = SaveService(storage)
        # Developer mode keeps its own slots, so testing never overwrites real progress.
        self.saves = SaveService(storage, "kr.dev.save") if self.dev.enabled else self.official_saves
        self.input = Input(self.settings)
        web_audio = getattr(self.browser, "krAudio", None)
        self.audio = Audio(self.settings, self.paint.assets, web_audio)
        if self.browser is None:
            self.audio.enable()
        self.content = ContentRepository(self.root / "data")
        self.session = None
        self.dirty = False
        self.running = True
        self.toast_message = notice
        self.toast_time = 8 if notice else 0
        self.toast_error = bool(notice)
        self.reduced_motion = os.environ.get("KR_REDUCED_MOTION") == "1"
        if sys.platform == "emscripten":
            from platform import window
            self.reduced_motion = bool(window.matchMedia("(prefers-reduced-motion: reduce)").matches)
        self.stack = SceneStack(self)
        from scenes.menu import MenuScene
        self.stack.push(MenuScene(self))

    def browser_display_size(self):
        try:
            size = json.loads(str(self.browser.krGetCanvasRequest()))
            if isinstance(size, list) and len(size) == 2 and all(type(value) is int and value > 0 for value in size):
                return tuple(size)
        except (ValueError, TypeError):
            pass
        return SIZE

    def sync_browser_viewport(self):
        if self.browser is None:
            return
        size = self.browser_display_size()
        if self.viewport.window.get_size() != size:
            self.viewport.window = pygame.display.set_mode(size)
            self.browser.krFitGameCanvas()
            self.input.clear()

    def toast(self, message, error=False):
        self.toast_message, self.toast_error, self.toast_time = message, error, 4.5

    def notify_scene(self):
        track = next((scene.music for scene in reversed(self.stack.scenes) if scene.music), None)
        self.audio.set_music(track)
        if sys.platform == "emscripten":
            from platform import window
            window.parent.postMessage("kr:ready", window.location.origin)
            window.parent.postMessage("kr:scene:" + self.stack.top.name, window.location.origin)
            window.krScene = self.stack.top.name

    def new_game(self):
        from scenes.world import WorldScene
        session = GameSession()
        session.player.name = self.settings.default_player_name
        world = World(self.content.load_map(session.map_id))
        session.map_layout_version = world.props.get("layoutVersion", 0)
        if "start" in world.spawns:
            session.position = world.arrival_at("start")
        scene = WorldScene(self, world)
        self.session = session
        self.dirty = True
        self.stack.replace(scene)

    def load_session(self, session):
        from scenes.world import WorldScene
        # Validate before replacing the current session or scene.
        world = World(self.content.load_map(session.map_id), session.flags)
        position = session.position
        layout_version = world.props.get("layoutVersion", 0)
        if not world.walkable(position) or session.map_layout_version != layout_version:
            recovery = world.props.get("recoverySpawn")
            if recovery is None:
                raise ValueError("存檔座標位於地圖外或障礙物中。")
            position = world.arrival_at(recovery)
        if session.boss_results.get("king") == "defeated":
            from scenes.story import VictoryScene
            scene = VictoryScene(self)
        else:
            scene = WorldScene(self, world)
        session.position = position
        session.map_layout_version = layout_version
        self.session = session
        self.dirty = False
        self.stack.replace(scene)

    def enter_map(self, map_id, spawn):
        from scenes.world import WorldScene
        world = World(self.content.load_map(map_id), self.session.flags)
        position = world.arrival_at(spawn)
        scene = WorldScene(self, world)
        self.session.map_id = map_id
        self.session.position = position
        self.session.map_layout_version = world.props.get("layoutVersion", 0)
        self.dirty = True
        self.stack.replace(scene)

    def return_to_menu(self):
        from scenes.common import ConfirmScene
        from scenes.menu import MenuScene
        def leave():
            self.stack.replace(MenuScene(self))
            self.session = None
            self.dirty = False
        if self.dirty:
            self.stack.push(ConfirmScene(self, "返回主選單？", "尚未儲存的旅程將會遺失。已儲存的記錄會保留。", leave))
        else:
            leave()

    def update(self, dt):
        self.toast_time = max(0, self.toast_time - dt)
        self.stack.top.update(dt)

    def handle_events(self, events):
        for event in events:
            if self.browser is not None and event.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
                self.audio.enable()
            self.input.feed(event)
        from scenes.dev import handle_shortcut
        current = self.stack.top
        for event in events:
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.WINDOWFOCUSLOST:
                self.input.clear()
                if self.stack.top.name in ("world", "battle"):
                    from scenes.common import PauseScene
                    self.stack.push(PauseScene(self, focus_lost=True))
            elif self.stack.top is current and not handle_shortcut(self, event):
                self.stack.top.handle(event)

    def render(self):
        canvas = self.viewport.canvas
        self.stack.render(canvas)
        if self.dev.enabled:
            from scenes.dev import draw_badge
            draw_badge(self, canvas)
        if self.toast_time > 0 and self.toast_message:
            self.paint.panel(canvas, (460, 18, 1290, 60), T.ERROR if self.toast_error else T.GOLD)
            self.paint.text(canvas, self.toast_message, (480, 25), 26, T.ERROR if self.toast_error else T.TEXT)
        self.viewport.present()

    async def run(self):
        clock = pygame.time.Clock()
        while self.running:
            dt = min(clock.tick(60) / 1000, .05)
            self.sync_browser_viewport()
            self.handle_events(pygame.event.get())
            self.update(dt)
            self.render()
            await asyncio.sleep(0)
