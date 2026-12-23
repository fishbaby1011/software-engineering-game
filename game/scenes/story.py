from random import sample

import pygame

from core.scenes import Scene
from ui import theme as T
from ui.journey import RULE, SELECTED, SOFT, footer, play_time
from ui.painter import SIZE


def story_background(paint, canvas):
    if "story" not in paint.backgrounds:
        background = pygame.Surface(SIZE).convert()
        paint.cover(background, "menu-img.png", (-211, -379, 2200, 1645))
        paint.gradient(background, background.get_rect(), T.BG, [(0, .52), (1, .78)])
        paint.backgrounds["story"] = background
    canvas.blit(paint.backgrounds["story"], (0, 0))


def story_header(paint, canvas, title, tag, subtitle):
    story_background(paint, canvas)
    paint.text(canvas, "◆  制衡老王", (168, 54), 30, pixel=True)
    paint.right_text(canvas, tag, 1752, 62, 23, T.MUTED)
    paint.text(canvas, title, (168, 118), 64, pixel=True)
    paint.text(canvas, subtitle, (172, 218), 25, T.MUTED)
    pygame.draw.line(canvas, RULE, (168, 256), (1752, 256))


def story_panel(paint, canvas, rect, selected=False):
    paint.panel(canvas, rect, T.GOLD if selected else RULE, "#211811")


class PuzzleScene(Scene):
    name = "puzzle"
    symbols = "◆▲●■▲◆■●●■◆▲■●▲◆"
    cells = tuple(pygame.Rect(232 + 196 * (i % 4), 352 + 140 * (i // 4), 164, 112) for i in range(16))
    royal_cells = tuple(pygame.Rect(250 + 382 * (i % 2), 352 + 252 * (i // 2), 338, 208) for i in range(4))
    royal_labels = ("王座", "火塔", "城門", "石階")
    royal_order = "●▲■◆"
    reset_button = pygame.Rect(840, 993, 240, 47)
    exit_button = pygame.Rect(1492, 993, 260, 47)

    def __init__(self, app, finish, royal=False):
        super().__init__(app)
        self.finish = finish
        self.royal = royal
        self.columns = 2 if royal else 4
        if royal:
            self.cells = self.royal_cells
        else:
            # Four of each totem, in a new order every time the puzzle is opened.
            self.symbols = "".join(sample(self.symbols, len(self.symbols)))
        self.cursor = 0
        self.selected = set()
        self.notice = ""

    @property
    def target(self):
        if self.royal:
            return None
        return self.symbols[next(iter(self.selected))] if self.selected else None

    def select(self):
        self.notice = ""
        if self.royal:
            if self.symbols[self.cursor] != self.royal_order[len(self.selected)]:
                self.reset()
                self.notice = "順序錯了。請從城門重新開始。"
                return
            self.selected.add(self.cursor)
            if len(self.selected) == len(self.royal_order):
                self.finish()
            return
        if self.cursor in self.selected:
            self.selected.remove(self.cursor)
            return
        target = self.target
        if target and self.symbols[self.cursor] != target:
            self.notice = f"這格與 {target} 不同。請選金框中的相同圖騰。"
            return
        self.selected.add(self.cursor)
        if len(self.selected) == 4:
            self.finish()

    def reset(self):
        self.selected.clear()
        self.notice = ""

    def handle(self, event):
        inputs = self.app.input
        if inputs.pressed(event, "cancel"):
            self.app.stack.pop()
        elif inputs.pressed(event, "confirm"):
            self.select()
        elif (event.type == pygame.KEYDOWN and not getattr(event, "repeat", False)
              and (event.key == pygame.K_BACKSPACE
                   or (event.key == pygame.K_r and "r" not in self.app.settings.keys.values()))):
            self.reset()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            point = self.app.viewport.point(event.pos)
            if self.exit_button.collidepoint(point):
                self.app.stack.pop()
                return
            if self.reset_button.collidepoint(point):
                self.reset()
                return
            for i, rect in enumerate(self.cells):
                if rect.collidepoint(point):
                    self.cursor = i
                    self.select()
                    break
        else:
            row, col = divmod(self.cursor, self.columns)
            for action, dx, dy in (("left", -1, 0), ("right", 1, 0), ("up", 0, -1), ("down", 0, 1)):
                if inputs.pressed(event, action):
                    self.cursor = ((row + dy) % self.columns) * self.columns + (col + dx) % self.columns
                    break

    def render(self, canvas):
        p = self.app.paint
        if self.royal:
            story_header(p, canvas, "王城封印", "解謎  PUZZLE", "依石碑記載的路徑，依序啟動四枚印記。")
        else:
            story_header(p, canvas, "介面解謎", "解謎  PUZZLE", "選出四個相同的圖騰，解除神器的封印。")
        story_panel(p, canvas, (168, 292, 900, 640))
        story_panel(p, canvas, (1116, 292, 636, 640))
        target = self.target
        for i, rect in enumerate(self.cells):
            picked = i in self.selected
            symbol = self.symbols[i]
            matches = symbol == target or (self.royal and picked)
            p.panel(canvas, rect, T.GOLD if matches else RULE, SELECTED if picked else T.BG)
            p.center_text(canvas, symbol, rect.centerx, rect.y + (45 if self.royal else 26),
                          52, T.GOLD if matches else T.TEXT)
            if self.royal:
                p.center_text(canvas, self.royal_labels[i], rect.centerx, rect.y + 128, 28)
            if picked:
                x, y = rect.right - 35, rect.y + 18
                pygame.draw.lines(canvas, T.GOLD, False, ((x, y + 7), (x + 6, y + 13), (x + 17, y)), 3)
            if i == self.cursor:
                pygame.draw.rect(canvas, T.TEXT, rect.inflate(-12, -12), 2)
        p.center_text(canvas, f"已選取 {len(self.selected)} / 4", 618, 896, 23, T.MUTED)
        if self.royal:
            p.text(canvas, "石碑上的銘文", (1164, 332), 32, pixel=True)
            p.wrap(canvas, "自城門入，循火塔行，拾石階而上，最後抵達王座。", (1164, 400), 540, 28)
            pygame.draw.line(canvas, RULE, (1164, 560), (1704, 560))
            p.text(canvas, "已啟動的印記", (1164, 590), 27)
            p.text(canvas, "   ".join(self.royal_order[:len(self.selected)]) or "—", (1164, 655), 44, T.GOLD)
            p.wrap(canvas, self.notice or "選錯會清除已啟動的印記。", (1164, 798), 540, 23,
                   T.ERROR if self.notice else T.MUTED)
            self.draw_controls(canvas)
            return
        p.text(canvas, "解謎方式", (1164, 332), 31, pixel=True)
        p.wrap(canvas, "先任選一格，再找出另外三個一樣的圖騰。選取順序不限。",
               (1164, 390), 540, 26)
        pygame.draw.line(canvas, RULE, (1164, 504), (1704, 504))
        p.text(canvas, "要找的圖騰", (1164, 533), 27, pixel=True)
        p.panel(canvas, (1164, 592, 100, 100), T.GOLD if target else RULE, T.BG)
        p.center_text(canvas, target or "—", 1214, 610, 48, T.GOLD if target else T.MUTED)
        hint = f"還差 {4 - len(self.selected)} 個" if target else "點選任意圖騰開始"
        p.text(canvas, hint, (1292, 606), 30, T.GOLD if target else T.TEXT)
        if target:
            p.text(canvas, "金框標出同樣的圖騰。", (1292, 659), 23, T.MUTED)
        pygame.draw.line(canvas, RULE, (1164, 756), (1704, 756))
        p.wrap(canvas, self.notice or "再次選取可取消。按重置可以更換圖騰。", (1164, 798), 540, 23,
               T.ERROR if self.notice else T.MUTED)
        self.draw_controls(canvas)

    def draw_controls(self, canvas):
        p = self.app.paint
        footer(p, canvas, "點選圖騰，或用方向鍵移動並按 Enter 選取", "")
        key = "Backspace" if "r" in self.app.settings.keys.values() else "R"
        p.button(canvas, self.reset_button, f"{key} 重置", enabled=bool(self.selected), size=20)
        p.button(canvas, self.exit_button, "Esc 離開解謎", size=20)


class VictoryScene(Scene):
    name = "victory"
    labels = ("回到主選單", "製作人員")
    buttons = tuple(pygame.Rect(660, y, 600, 80) for y in (525, 621))

    def __init__(self, app):
        super().__init__(app)
        self.selection = 0

    def choose(self):
        if self.selection == 0:
            self.app.return_to_menu()
        else:
            from scenes.menu import CreditsScene
            self.app.stack.push(CreditsScene(self.app))

    def handle(self, event):
        inputs = self.app.input
        if inputs.pressed(event, "up"):
            self.selection = (self.selection - 1) % len(self.buttons)
        elif inputs.pressed(event, "down"):
            self.selection = (self.selection + 1) % len(self.buttons)
        elif inputs.pressed(event, "confirm"):
            self.choose()
        elif inputs.pressed(event, "cancel"):
            self.app.return_to_menu()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            point = self.app.viewport.point(event.pos)
            for i, rect in enumerate(self.buttons):
                if rect.collidepoint(point):
                    self.selection = i
                    self.choose()
                    break

    def render(self, canvas):
        p = self.app.paint
        story_background(p, canvas)
        p.center_text(canvas, "—  VICTORY  —", 960, 132, 28, T.GOLD, pixel=True)
        p.center_text(canvas, "老王已被制衡", 960, 178, 88, pixel=True)
        p.center_text(canvas, "王座沉默了，火光重新照亮這片土地。", 960, 303, 27, T.MUTED)
        story_panel(p, canvas, (560, 386, 800, 92))
        session = self.app.session
        p.center_text(canvas, f"擊敗老王  ·  等級 {session.player.level:02d}  ·  {play_time(session)}", 960, 416, 26)
        for i, rect in enumerate(self.buttons):
            focused = i == self.selection
            if focused:
                pygame.draw.rect(canvas, SELECTED, rect)
                pygame.draw.rect(canvas, T.GOLD, (rect.x, rect.y, 3, rect.h))
            p.text(canvas, ">" if focused else f"{i + 1:02d}", (700, rect.y + 22), 28,
                   T.GOLD if focused else SOFT)
            p.text(canvas, self.labels[i], (790, rect.y + 14), 38, T.GOLD if focused else T.TEXT, pixel=True)
        p.center_text(canvas, "感謝遊玩《制衡老王》", 960, 866, 23, T.MUTED)
        footer(p, canvas, "↑ ↓ 選擇     ·     Enter 確認", "Esc 回到主選單")
