import pygame
from core.scenes import Scene
from domain.settings import Settings, VOLUMES
from adapters.storage import StorageError
from scenes.common import ConfirmScene
from ui import theme as T
from ui.journey import BACK, RULE, SELECTED, SOFT, footer, heading

VOLUME_LABELS = ["主音量", "音樂音量", "音效音量", "環境音量"]
KEY_GROUPS = [
    ("移動", ("up", "left", "down", "right"), " / 方向鍵"),
    ("確認 / 互動", ("confirm",), " / Z"),
    ("取消 / 返回", ("cancel",), " / X"),
    ("衝刺", ("sprint",), ""),
    ("攻擊 / 技能", ("attack", "skill"), ""),
    ("開啟選單", ("menu",), ""),
]
KEY_ACTIONS = [action for _, actions, _ in KEY_GROUPS for action in actions]
NAME_INDEX = len(VOLUME_LABELS)
FIRST_KEY = NAME_INDEX + 1
BACK_INDEX = FIRST_KEY + len(KEY_ACTIONS)
RESET_INDEX = BACK_INDEX + 1
SAVE_INDEX = RESET_INDEX + 1
KEY_DISPLAY = {"return": "Enter", "escape": "Esc", "left shift": "Shift", "right shift": "RShift",
               "left ctrl": "Ctrl", "right ctrl": "RCtrl", "space": "Space", "tab": "Tab",
               "up": "↑", "down": "↓", "left": "←", "right": "→"}


class SettingsScene(Scene):
    name = "settings"
    name_row = pygame.Rect(168, 778, 754, 74)

    def __init__(self, app):
        super().__init__(app)
        self.draft = app.settings.copy()
        self.player = app.session.player if app.session is not None else None
        self.name_draft = self.current_name()
        self.selection = 0
        self.capture = None
        self.dragging = None
        self.sliders = [pygame.Rect(418, 447 + i * 90, 340, 42) for i in range(4)]
        self.key_rects = [pygame.Rect(1282 + col * (68 if row == 0 else 126), 448 + row * 58,
                                      64 if row == 0 else 120, 46)
                          for row, (_, actions, _) in enumerate(KEY_GROUPS) for col in range(len(actions))]
        self.footer = [BACK, pygame.Rect(1006, 874, 300, 64), pygame.Rect(1360, 874, 392, 64)]

    def enter(self):
        self.app.audio.settings = self.draft
        self.app.audio.refresh_volume()

    def exit(self):
        self.app.audio.settings = self.app.settings
        self.app.audio.refresh_volume()

    def back(self):
        if self.draft != self.app.settings or self.name_draft != self.current_name():
            self.app.stack.push(ConfirmScene(self.app, "放棄未儲存的設定？", "本次修改的設定將不會套用。", self.app.stack.pop))
        else:
            self.app.stack.pop()

    def current_name(self):
        return self.player.name if self.player is not None else self.app.settings.default_player_name

    def set_name(self, name):
        self.name_draft = name

    def apply(self):
        if self.player is None:
            self.draft.default_player_name = self.name_draft
        try:
            self.app.settings_service.save(self.draft)
            self.app.settings = self.draft.copy()
            self.app.input.settings = self.app.settings
            if self.player is not None and self.player.name != self.name_draft:
                self.player.name = self.name_draft
                self.app.dirty = True
                self.app.toast("玩家名稱已更新。請存下遊戲進度以保留名稱。")
            else:
                self.app.toast("設定已儲存。")
        except (StorageError, ValueError) as error:
            self.app.toast(str(error), error=True)

    def activate(self):
        if self.selection < NAME_INDEX:
            return
        if self.selection == NAME_INDEX:
            from scenes.rename import RenamePlayerScene
            self.app.stack.push(RenamePlayerScene(self.app, self.name_draft, self.set_name))
        elif self.selection < BACK_INDEX:
            self.capture = KEY_ACTIONS[self.selection - FIRST_KEY]
        elif self.selection == BACK_INDEX:
            self.back()
        elif self.selection == RESET_INDEX:
            def reset():
                self.draft = Settings(default_player_name=self.app.settings.default_player_name)
                self.app.audio.settings = self.draft
                self.app.audio.refresh_volume()
                self.app.toast("已重設，請儲存設定以套用。")
            self.app.stack.push(ConfirmScene(self.app, "重設預設值？", "所有音量與鍵位將恢復預設。儲存後才會永久套用。", reset))
        else:
            self.apply()

    def set_volume(self, index, value):
        name = list(VOLUMES)[index]
        value = max(0, min(100, round(value)))
        if self.draft.volumes[name] != value:
            self.draft.volumes[name] = value
            self.app.audio.refresh_volume()

    def handle(self, event):
        inputs = self.app.input
        if self.capture is not None:
            if event.type == pygame.KEYDOWN and not getattr(event, "repeat", False):
                key = pygame.key.name(event.key)
                if key == "escape":
                    self.capture = None
                else:
                    try:
                        self.draft.rebind(self.capture, key)
                        self.capture = None
                        self.app.toast("鍵位已修改，請儲存設定。")
                    except ValueError as error:
                        self.app.toast(str(error), error=True)
            return
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self.dragging = None
        elif event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
            pos = self.app.viewport.point(event.pos)
            click = event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
            if self.dragging is not None:
                rect = self.sliders[self.dragging]
                self.set_volume(self.dragging, (pos[0] - rect.x) / rect.w * 100)
                return
            for i, rect in enumerate(self.sliders):
                if rect.inflate(8, 8).collidepoint(pos):
                    self.selection = i
                    if click:
                        self.dragging = i
                        self.set_volume(i, (pos[0] - rect.x) / rect.w * 100)
                    return
            if self.name_row.collidepoint(pos):
                self.selection = NAME_INDEX
                if click:
                    self.activate()
                return
            for i, rect in enumerate(self.key_rects):
                if rect.collidepoint(pos):
                    self.selection = FIRST_KEY + i
                    if click:
                        self.activate()
                    return
            for i, rect in enumerate(self.footer):
                if rect.collidepoint(pos):
                    self.selection = BACK_INDEX + i
                    if click:
                        self.activate()
                    return
        elif inputs.pressed(event, "cancel"):
            self.back()
        elif inputs.pressed(event, "up"):
            self.selection = (self.selection - 1) % (SAVE_INDEX + 1)
        elif inputs.pressed(event, "down") or (event.type == pygame.KEYDOWN and event.key == pygame.K_TAB):
            self.selection = (self.selection + 1) % (SAVE_INDEX + 1)
        elif inputs.pressed(event, "left") or inputs.pressed(event, "right"):
            delta = -1 if inputs.pressed(event, "left") else 1
            if self.selection < NAME_INDEX:
                name = list(VOLUMES)[self.selection]
                self.set_volume(self.selection, self.draft.volumes[name] + delta * 5)
            elif self.selection == NAME_INDEX:
                self.selection += delta
            elif self.selection >= BACK_INDEX:
                self.selection = BACK_INDEX + (self.selection - BACK_INDEX + delta) % len(self.footer)
            else:
                self.selection = FIRST_KEY + (self.selection - FIRST_KEY + delta) % len(KEY_ACTIONS)
        elif inputs.pressed(event, "confirm"):
            self.activate()

    def render(self, canvas):
        p = self.app.paint
        heading(p, canvas, "設定", "SETTINGS")
        p.text(canvas, "調整聲音、操作和玩家名稱。", (168, 260), 28, SOFT)
        p.panel(canvas, (168, 342, 754, 422), RULE)
        p.panel(canvas, (966, 342, 786, 510), RULE)
        p.text(canvas, "聲音設定", (208, 372), 36, T.GOLD)
        p.text(canvas, "鍵位設定", (1006, 372), 36, T.GOLD)
        for i, name in enumerate(VOLUMES):
            rect = self.sliders[i]
            value = self.draft.volumes[name]
            color = T.GOLD if self.selection == i else T.TEXT
            p.text(canvas, VOLUME_LABELS[i], (208, rect.y - 3), 28, color)
            pygame.draw.rect(canvas, RULE, (rect.x, rect.centery - 2, rect.w, 4))
            fill = round(rect.w * value / 100)
            pygame.draw.rect(canvas, T.GOLD, (rect.x, rect.centery - 2, fill, 4))
            pygame.draw.rect(canvas, T.GOLD, (rect.x + fill - 6, rect.centery - 11, 12, 22))
            p.text(canvas, f"{value}%", (788, rect.y - 4), 28, T.MUTED, pixel=True)
        focused = self.selection == NAME_INDEX
        p.button(canvas, self.name_row, "玩家名稱" if self.player is not None else "新遊戲名稱", focused, size=24)
        name_y = self.name_row.centery - p.font(24).get_height() // 2
        p.text(canvas, p.ellipsize(self.name_draft, 340, 24), (418, name_y), 24)
        p.right_text(canvas, "修改", 888, name_y, 24, T.GOLD if focused else T.MUTED)
        if self.name_draft != self.current_name():
            p.text(canvas, "請儲存設定以套用名稱。", (208, 888), 23, T.GOLD)
        key_index = 0
        for row, (label, actions, alternate) in enumerate(KEY_GROUPS):
            y = 452 + 58 * row
            p.text(canvas, label, (1006, y), 26, T.MUTED)
            for action in actions:
                rect = self.key_rects[key_index]
                key = self.draft.keys[action]
                value = "…" if self.capture == action else KEY_DISPLAY.get(key, key.upper())
                if self.selection == key_index + FIRST_KEY:
                    pygame.draw.rect(canvas, SELECTED, rect)
                size = 20 if row == 0 and len(value) > 3 else 26
                p.text(canvas, value, (rect.x + 4, y), size,
                       T.GOLD if self.selection == key_index + FIRST_KEY else T.TEXT, pixel=True)
                key_index += 1
            if alternate:
                rect = self.key_rects[key_index - 1]
                p.text(canvas, alternate, (rect.right - 22 if row == 0 else rect.right, y), 26)
            if row < len(KEY_GROUPS) - 1:
                pygame.draw.line(canvas, "#2d241c", (1006, y + 46), (1712, y + 46))
        p.text(canvas, "重設預設值", (1038, 885), 27, T.GOLD if self.selection == RESET_INDEX else T.MUTED)
        p.panel(canvas, self.footer[2], T.TEXT if self.selection == SAVE_INDEX else T.GOLD, SELECTED)
        p.text(canvas, "儲存設定", (1500, 885), 28, T.GOLD)
        if self.capture:
            hint = "請在鍵盤上按下新按鍵    ·    Esc 取消"
        elif self.selection < NAME_INDEX:
            hint = "↑ ↓ 選擇    ·    ← → 調整音量"
        else:
            hint = "↑ ↓ 選擇    ·    Enter 確認"
        if self.selection == BACK_INDEX:
            pygame.draw.rect(canvas, SELECTED, BACK)
        footer(p, canvas, hint, "Esc 返回暫停" if self.app.session else "Esc 返回主選單")
