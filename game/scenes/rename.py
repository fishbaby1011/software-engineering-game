import json

import pygame

from core.scenes import Scene
from domain.session import PLAYER_NAME_LIMIT, normalize_player_name
from ui import theme as T
from ui.painter import SIZE


class RenamePlayerScene(Scene):
    name = "rename"
    transparent = True
    field = pygame.Rect(580, 469, 760, 68)
    cancel_button = pygame.Rect(580, 646, 340, 72)
    apply_button = pygame.Rect(1000, 646, 340, 72)

    def __init__(self, app, value, changed):
        super().__init__(app)
        self.value = value
        self.changed = changed
        self.error = ""
        self.cursor = len(self.value)
        self.selected = True
        self.composition = ""

    def enter(self):
        if self.app.browser is not None:
            self.app.browser.krOpenPlayerNameEdit(json.dumps(self.value), *self.field)
        else:
            pygame.key.start_text_input()
            self.position_ime()

    def exit(self):
        if self.app.browser is not None:
            self.app.browser.krClosePlayerNameEdit()
        else:
            pygame.key.stop_text_input()

    def position_ime(self):
        box = self.app.viewport.bounds()
        sx, sy = box.w / SIZE[0], box.h / SIZE[1]
        pygame.key.set_text_input_rect(pygame.Rect(box.x + round(self.field.x * sx),
                                                  box.y + round(self.field.y * sy),
                                                  round(self.field.w * sx), round(self.field.h * sy)))

    def apply(self):
        browser = self.app.browser
        value = self.value if browser is None else json.loads(str(browser.krReadPlayerNameEdit()))
        try:
            name = normalize_player_name(value)
        except ValueError as error:
            self.error = str(error)
            if browser is not None:
                browser.krFocusPlayerNameEdit()
            return
        self.app.stack.pop()
        self.changed(name)

    def update(self, dt):
        if self.app.browser is None:
            return
        action = str(self.app.browser.krTakePlayerNameAction())
        if action == "apply":
            self.apply()
        elif action == "cancel":
            self.app.stack.pop()

    def replace(self, start, stop, value=""):
        self.value = self.value[:start] + value + self.value[stop:]
        self.cursor = start + len(value)
        self.error = self.composition = ""
        self.selected = False

    def edit_key(self, event):
        key = event.key
        if key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            if not self.composition and not getattr(event, "repeat", False):
                self.apply()
        elif key == pygame.K_ESCAPE:
            if not self.composition:
                self.app.stack.pop()
        elif key == pygame.K_a and getattr(event, "mod", 0) & (pygame.KMOD_CTRL | pygame.KMOD_GUI):
            self.selected = True
        elif key in (pygame.K_BACKSPACE, pygame.K_DELETE):
            if self.selected:
                self.replace(0, len(self.value))
            elif key == pygame.K_BACKSPACE and self.cursor:
                self.replace(self.cursor - 1, self.cursor)
            elif key == pygame.K_DELETE and self.cursor < len(self.value):
                self.replace(self.cursor, self.cursor + 1)
        elif key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_HOME, pygame.K_END):
            start = key in (pygame.K_LEFT, pygame.K_HOME)
            end = key in (pygame.K_HOME, pygame.K_END) or self.selected
            self.cursor = (0 if start else len(self.value)) if end else min(
                len(self.value), max(0, self.cursor + (-1 if start else 1)))
            self.selected = False

    def handle(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            point = self.app.viewport.point(event.pos)
            if self.cancel_button.collidepoint(point):
                self.app.stack.pop()
            elif self.apply_button.collidepoint(point):
                self.apply()
            return
        if self.app.browser is not None:
            return
        if event.type == pygame.TEXTINPUT:
            start, stop = (0, len(self.value)) if self.selected else (self.cursor, self.cursor)
            self.replace(start, stop, event.text)
        elif event.type == pygame.TEXTEDITING:
            self.composition = event.text
        elif event.type == pygame.KEYDOWN:
            self.edit_key(event)
        elif event.type in (pygame.WINDOWRESIZED, pygame.WINDOWSIZECHANGED):
            self.position_ime()

    def draw_desktop_field(self, canvas):
        p = self.app.paint
        clip = canvas.get_clip()
        canvas.set_clip(self.field.inflate(-24, -8).clip(clip))
        left, top, right = self.field.x + 14, self.field.y + 8, self.field.right - 14
        if self.selected and self.composition:
            prefix, suffix = "", ""
        else:
            prefix, suffix = self.value[:self.cursor], self.value[self.cursor:]
        font = p.font(30)
        cursor = font.size(prefix + self.composition)[0]
        x = min(left, right - cursor - 2)
        if self.selected and not self.composition:
            pygame.draw.rect(canvas, T.HOVER, (x, top, font.size(self.value)[0], font.get_height()))
        for value, color in ((prefix, T.TEXT), (self.composition, T.GOLD), (suffix, T.TEXT)):
            drawn = p.text(canvas, value, (x, top), 30, color)
            x = drawn.right
        if not self.selected or self.composition:
            x = min(left, right - cursor - 2) + cursor
            pygame.draw.line(canvas, T.GOLD, (x, top + 6), (x, top + 43), 2)
        canvas.set_clip(clip)

    def render(self, canvas):
        p = self.app.paint
        p.veil(canvas)
        p.panel(canvas, (520, 296, 880, 488), T.GOLD)
        p.text(canvas, "修改玩家名稱", (580, 332), 44, T.GOLD)
        p.text(canvas, "玩家名稱", (580, 422), 24)
        p.panel(canvas, self.field, T.GOLD, T.BG)
        if self.app.browser is None:
            self.draw_desktop_field(canvas)
        hint = f"請輸入 1 至 {PLAYER_NAME_LIMIT} 個字元，並在設定頁儲存。"
        p.text(canvas, self.error or hint, (580, 556), 24, T.ERROR if self.error else T.MUTED)
        p.button(canvas, self.cancel_button, "取消  Esc")
        p.button(canvas, self.apply_button, "確定  Enter", focused=True)
