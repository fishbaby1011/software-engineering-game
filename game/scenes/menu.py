import json
import pygame
from core.scenes import Scene
from ui import theme as T
from ui.journey import BACK, RULE, SOFT, footer, heading

# Figma 17:19 / 17:26,37,47,57,63. Exact exported timeline values.
TIMELINE_SECONDS = 20.663704
TRACKS = [
    ([0, .04854, 1], [-1233, 0, 0]),
    ([0, .05798, .05812, .10401, 1], [-526, -526, -367, 0, 0]),
    ([0, .11595, .11605, .16459, 1], [-276, -276, -147, 0, 0]),
    ([0, .17427, .17451, .22256, 1], [-244, -244, -297, 0, 0]),
    ([0, .23518, .23544, .28348, 1], [-244, -244, -300, 0, 0]),
]


def keyframe(times, values, progress):
    for index in range(len(times) - 1):
        a, b = times[index:index + 2]
        if a <= progress <= b:
            return values[index] + (values[index + 1] - values[index]) * (progress - a) / (b - a)
    return values[-1]


class MenuScene(Scene):
    name = "menu"
    music = "menu"
    labels = ["開始遊戲", "選項", "存檔", "製作人員"]
    assets = ["menu-img2.svg", "menu-imgAlignJustify.svg", "menu-imgVector.svg", "menu-imgUsers.svg"]
    rows = [(446, 102), (572, 56), (652, 56), (732, 56)]

    def __init__(self, app):
        super().__init__(app)
        self.selection = 0
        self.elapsed = 0

    def offset(self, track):
        if self.app.reduced_motion:
            return 0
        return round(keyframe(*TRACKS[track], (self.elapsed % TIMELINE_SECONDS) / TIMELINE_SECONDS))

    def rect(self, i):
        y, height = self.rows[i]
        return pygame.Rect(168 + self.offset(i + 1), y, 502 if i == 0 else 300, height)

    def activate(self):
        from scenes.subtitles import PrologueScene
        from scenes.settings import SettingsScene
        from scenes.saves import SaveSlotsScene
        self.app.audio.play("ui")
        if self.selection == 0:
            self.app.stack.push(PrologueScene(self.app, self.app.new_game))
        elif self.selection == 1:
            self.app.stack.push(SettingsScene(self.app))
        elif self.selection == 2:
            self.app.stack.push(SaveSlotsScene(self.app, "load"))
        else:
            self.app.stack.push(CreditsScene(self.app))

    def update(self, dt):
        self.elapsed += dt

    def handle(self, event):
        inputs = self.app.input
        if inputs.pressed(event, "up"):
            self.selection = (self.selection - 1) % 4
            self.app.audio.play("ui")
        elif inputs.pressed(event, "down"):
            self.selection = (self.selection + 1) % 4
            self.app.audio.play("ui")
        elif inputs.pressed(event, "confirm"):
            self.activate()
        elif event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
            for i in range(4):
                visible = self.rect(i).clip(pygame.Rect(168, 446, 651, 378))
                if visible.collidepoint(self.app.viewport.point(event.pos)):
                    self.selection = i
                    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        self.activate()
                    break

    def render(self, canvas):
        p = self.app.paint
        p.background(canvas)
        dy = self.offset(0)
        p.icon(canvas, "menu-img1.svg", (168, 155 + dy))
        p.text(canvas, "制衡老王", (168, 197 + dy), 128, T.TEXT, pixel=True)
        previous_clip = canvas.get_clip()
        canvas.set_clip(pygame.Rect(168, 446, 651, 378))
        for i, label in enumerate(self.labels):
            rect = self.rect(i)
            focused = i == self.selection
            if focused:
                pygame.draw.rect(canvas, T.HOVER, rect)
                pygame.draw.rect(canvas, T.GOLD, (rect.x, rect.y, 3, rect.h))
                pygame.draw.line(canvas, T.BORDER, (rect.x + 3, rect.y), (rect.right, rect.y))
                pygame.draw.line(canvas, T.BORDER, (rect.x + 3, rect.bottom), (rect.right, rect.bottom))
            image = p.image(self.assets[i])
            p.icon(canvas, self.assets[i], (rect.x + 24 - (1 if i == 2 else 0), rect.centery - image.get_height() // 2))
            size = 48 if i == 0 else 44
            x = rect.x + [68, 66, 68, 70][i]
            p.text(canvas, label, (x, rect.centery - p.font(size).get_height() // 2),
                   size, T.GOLD if focused else T.MUTED, weight="medium" if i == 0 else "regular")
        canvas.set_clip(previous_clip)
        p.text(canvas, "↑ ↓ 選擇", (168, 944), 24, T.DIM)
        pygame.draw.rect(canvas, T.BORDER, (320, 963, 3, 3))
        p.text(canvas, "Enter 確認", (343, 944), 24, T.DIM)
        p.text(canvas, "v1.0.0", (1663, 968), 36, T.DIM, pixel=True)


class CreditsScene(Scene):
    name = "credits"
    back = BACK

    def enter(self):
        self.people = json.loads((self.app.root / "data" / "credits.json").read_text(encoding="utf-8"))

    def handle(self, event):
        if self.app.input.pressed(event, "cancel") or self.app.input.pressed(event, "confirm"):
            self.app.stack.pop()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.back.collidepoint(self.app.viewport.point(event.pos)):
            self.app.stack.pop()

    def render(self, canvas):
        p = self.app.paint
        heading(p, canvas, "製作人員", "CREDITS", "credits")
        p.panel(canvas, (168, 276, 1040, 624), RULE)
        p.text(canvas, "製作團隊", (216, 308), 26, T.GOLD)
        for i, person in enumerate(self.people):
            y = 382 + i * 76
            p.text(canvas, person["role"], (216, y), 30)
            p.text(canvas, person["name"], (708, y), 28, T.MUTED)
            if i < len(self.people) - 1:
                pygame.draw.line(canvas, "#34281d", (216, y + 58), (1160, y + 58))
        p.text(canvas, "特別感謝", (1308, 320), 28, T.GOLD)
        p.text(canvas, "每一位", (1308, 392), 44, pixel=True)
        p.text(canvas, "走入地城的旅人", (1308, 456), 44, pixel=True)
        pygame.draw.line(canvas, RULE, (1308, 552), (1752, 552))
        p.text(canvas, "感謝你的遊玩。", (1308, 586), 28, T.MUTED)
        p.text(canvas, "因為有你，", (1308, 668), 28, T.MUTED)
        p.text(canvas, "這段旅程才有了意義。", (1308, 710), 28, T.MUTED)
        p.text(canvas, "v1.0.0", (1308, 840), 24, SOFT, pixel=True)
        footer(p, canvas, "", "Esc 返回暫停" if self.app.session else "Esc 返回主選單")
