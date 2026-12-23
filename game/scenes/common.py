import pygame
from core.scenes import Scene
from ui import theme as T
from ui.journey import BACK, RULE, SELECTED, SOFT, footer, heading, map_name, play_time


class ConfirmScene(Scene):
    name = "confirm"
    transparent = True

    def __init__(self, app, title, message, confirmed):
        super().__init__(app)
        self.title, self.message, self.confirmed = title, message, confirmed
        self.selection = 0
        self.buttons = [pygame.Rect(600, 670, 320, 80), pygame.Rect(1000, 670, 320, 80)]

    def choose(self):
        confirmed = self.selection == 1
        self.app.stack.pop()
        if confirmed:
            self.confirmed()

    def handle(self, event):
        inputs = self.app.input
        if inputs.pressed(event, "cancel"):
            self.app.stack.pop()
        elif inputs.pressed(event, "left") or inputs.pressed(event, "right"):
            self.selection = 1 - self.selection
        elif inputs.pressed(event, "confirm"):
            self.choose()
        elif event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
            pos = self.app.viewport.point(event.pos)
            for i, rect in enumerate(self.buttons):
                if rect.collidepoint(pos):
                    self.selection = i
                    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        self.choose()
                    break

    def render(self, canvas):
        p = self.app.paint
        p.veil(canvas)
        p.panel(canvas, (500, 300, 920, 520), T.GOLD)
        p.text(canvas, self.title, (560, 345), 46, T.GOLD)
        p.wrap(canvas, self.message, (560, 435), 800, 30)
        for i, label in enumerate(["取消", "確認"]):
            p.button(canvas, self.buttons[i], label, i == self.selection)


class PauseScene(Scene):
    name = "pause"
    labels = ["返回遊戲", "設定", "存檔", "製作人員", "結束遊戲"]

    def __init__(self, app, focus_lost=False):
        super().__init__(app)
        self.selection = 0
        self.focus_lost = focus_lost
        self.buttons = [pygame.Rect(168, 346 + 104 * i, 650, 88) for i in range(len(self.labels))]

    def activate(self):
        from scenes.settings import SettingsScene
        from scenes.saves import SaveSlotsScene
        from scenes.menu import CreditsScene
        if self.selection == 0:
            self.app.stack.pop()
        elif self.selection == 1:
            self.app.stack.push(SettingsScene(self.app))
        elif self.selection == 2:
            self.app.stack.push(SaveSlotsScene(self.app, "save"))
        elif self.selection == 3:
            self.app.stack.push(CreditsScene(self.app))
        else:
            from scenes.game_over import GameOverScene
            self.app.stack.push(ConfirmScene(
                self.app, "結束這趟旅程？", "確認後會進入結束畫面。未儲存的進度會在離開後消失。",
                lambda: self.app.stack.replace(GameOverScene(self.app)),
            ))

    def handle(self, event):
        inputs = self.app.input
        if inputs.pressed(event, "cancel") or inputs.pressed(event, "menu"):
            self.app.stack.pop()
        elif inputs.pressed(event, "up"):
            self.selection = (self.selection - 1) % len(self.buttons)
        elif inputs.pressed(event, "down"):
            self.selection = (self.selection + 1) % len(self.buttons)
        elif inputs.pressed(event, "confirm"):
            self.activate()
        elif event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
            point = self.app.viewport.point(event.pos)
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and BACK.collidepoint(point):
                self.app.stack.pop()
                return
            for i, rect in enumerate(self.buttons):
                if rect.collidepoint(point):
                    self.selection = i
                    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        self.activate()
                    break

    def render(self, canvas):
        p = self.app.paint
        heading(p, canvas, "遊戲暫停", "PAUSED")
        subtitle = "已離開遊戲視窗，旅程已暫停。" if self.focus_lost else "火光未熄，旅途仍在。"
        p.text(canvas, subtitle, (168, 260), 28, SOFT)
        for i, label in enumerate(self.labels):
            rect = self.buttons[i]
            focused = i == self.selection
            if focused:
                pygame.draw.rect(canvas, SELECTED, rect)
                pygame.draw.rect(canvas, T.GOLD, (rect.x, rect.y, 3, rect.h))
            p.text(canvas, ">" if focused else f"{i + 1:02d}", (rect.x + 22, rect.y + 20),
                   32, T.GOLD if focused else SOFT, pixel=True)
            p.text(canvas, label, (rect.x + 78, rect.y + 17), 36, T.GOLD if focused else T.MUTED)
        p.panel(canvas, (1048, 346, 704, 450), RULE)
        p.text(canvas, "當前旅途", (1096, 384), 26, T.GOLD)
        session = self.app.session
        if session is not None:
            p.text(canvas, map_name(session), (1096, 440), 48, pixel=True)
            pygame.draw.line(canvas, RULE, (1096, 528), (1704, 528))
            name = p.ellipsize(session.player.name, 448, 28)
            p.text(canvas, f"{name}   /   等級 {session.player.level:02d}", (1096, 560), 28, T.MUTED)
            p.text(canvas, f"HP   {session.player.hp} / {session.player.max_hp}", (1096, 615), 28, pixel=True)
            p.text(canvas, f"遊玩時間   {play_time(session)}", (1096, 672), 26, SOFT)
        p.text(canvas, "遊戲已暫停，不會推進回合。", (1048, 834), 25, SOFT)
        footer(p, canvas, "↑ ↓ 選擇    ·    Enter 確認", "Esc 返回遊戲")
