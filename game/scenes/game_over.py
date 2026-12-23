from datetime import datetime

import pygame

from core.scenes import Scene
from ui import theme as T
from ui.journey import RULE, SELECTED, SOFT, footer, map_name, play_time


class GameOverScene(Scene):
    name = "game_over"
    labels = ("讀取最近存檔", "重新開始", "回到主選單")
    buttons = tuple(pygame.Rect(660, y, 600, 88) for y in (602, 710, 818))

    def __init__(self, app):
        super().__init__(app)
        p = app.paint
        self.background = pygame.Surface(app.viewport.canvas.get_size()).convert()
        p.cover(self.background, "menu-img.png", (-211, -379, 2200, 1645))
        p.gradient(self.background, self.background.get_rect(), "#0c0a0c",
                   [(0, .333), (.28, 0), (.75, 0), (1, .8)])
        p.gradient(self.background, self.background.get_rect(), T.BG, [(0, .7), (1, .7)])
        candidates = [slot for slot in app.saves.list_slots()
                      if slot["state"] == "valid" and slot["session"].player.hp > 0]
        self.latest = max(candidates, key=lambda slot: datetime.fromisoformat(slot["savedAt"])
                          .astimezone().timestamp(), default=None)
        self.selection = 0 if self.latest else 1

    def choose(self):
        if self.selection == 0 and self.latest:
            try:
                self.app.load_session(self.latest["session"])
            except (OSError, ValueError) as error:
                self.app.toast(f"無法讀取：{error}", error=True)
        elif self.selection == 1:
            self.app.new_game()
        elif self.selection == 2:
            self.app.return_to_menu()

    def handle(self, event):
        inputs = self.app.input
        first = 0 if self.latest else 1
        if inputs.pressed(event, "cancel"):
            self.app.return_to_menu()
        elif inputs.pressed(event, "up"):
            self.selection = 2 if self.selection == first else self.selection - 1
        elif inputs.pressed(event, "down"):
            self.selection = first if self.selection == 2 else self.selection + 1
        elif inputs.pressed(event, "confirm"):
            self.choose()
        elif event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
            point = self.app.viewport.point(event.pos)
            for i in range(first, len(self.buttons)):
                if self.buttons[i].collidepoint(point):
                    self.selection = i
                    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        self.choose()
                    break

    def render(self, canvas):
        p = self.app.paint
        canvas.blit(self.background, (0, 0))
        p.center_text(canvas, "—  GAME OVER  —", 960, 124, 28, T.GOLD, pixel=True)
        p.center_text(canvas, "旅途暫告一段落", 960, 186, 82, pixel=True)
        p.center_text(canvas, "火光會記得你走過的路。", 960, 330, 30, T.MUTED)
        p.panel(canvas, (560, 432, 800, 112), RULE)
        session = self.app.session
        summary = f"{map_name(session)}  ·  等級 {session.player.level:02d}  ·  {play_time(session)}"
        p.center_text(canvas, summary, 960, 466, 28, pixel=True)
        for i, (rect, label) in enumerate(zip(self.buttons, self.labels)):
            focused = i == self.selection
            enabled = i != 0 or self.latest is not None
            if focused:
                pygame.draw.rect(canvas, SELECTED, rect)
                pygame.draw.rect(canvas, T.GOLD, (rect.x, rect.y, 3, rect.h))
            p.text(canvas, ">" if focused else f"{i + 1:02d}", (rect.x + 22, rect.y + 20),
                   32, T.GOLD if focused else SOFT, pixel=True)
            p.text(canvas, label if enabled else "尚無可讀取存檔", (rect.x + 78, rect.y + 17),
                   36, T.GOLD if focused else T.MUTED if enabled else T.DIM)
        p.center_text(canvas, "未儲存的進度將不會保留。", 960, 938, 24, SOFT)
        footer(p, canvas, "↑ ↓ 選擇    ·    Enter 確認", "Esc 回到主選單")
