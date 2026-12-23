from dataclasses import dataclass
from typing import Callable

import pygame
from core.scenes import Scene
from domain.items import ITEMS, item_name
from scenes.common import ConfirmScene
from systems import dev
from ui import theme as T
from ui.journey import BACK, MAP_NAMES, RULE, SOFT, footer, heading, map_name

# Scenes that can safely sit under the panel.
PANEL_SCENES = ("world", "battle", "tutorial", "opening", "subtitles", "pause", "talents", "inventory", "shop")
BADGE = pygame.Rect(16, 2, 212, 42)
SKIP = pygame.Rect(236, 2, 150, 42)
WIN = pygame.Rect(394, 2, 166, 42)


def handle_shortcut(app, event):
    """Run a developer key or badge click. Returns whether the event was used."""
    if not app.dev.enabled:
        return False
    point = None
    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
        point = app.viewport.point(event.pos)
    elif event.type != pygame.KEYDOWN or getattr(event, "repeat", False):
        return False

    def chosen(key, rect):
        return rect.collidepoint(point) if point is not None else event.key == key

    top = app.stack.top
    if top.name in PANEL_SCENES and chosen(pygame.K_F2, BADGE):
        app.stack.push(DevScene(app))
    elif top.name == "battle" and chosen(pygame.K_F4, SKIP):
        top.skip()
    elif top.name == "battle" and chosen(pygame.K_F8, WIN):
        top.win_now()
    else:
        return False
    return True


def draw_badge(app, canvas):
    p = app.paint
    top = app.stack.top.name
    usable = top in PANEL_SCENES
    buttons = [(BADGE, "開發者模式  F2" if usable else "開發者模式")]
    if top == "battle":
        buttons += [(SKIP, "跳出戰鬥  F4"), (WIN, "直接打贏  F8")]
    for rect, label in buttons:
        p.panel(canvas, rect, T.GOLD, T.BG)
        p.center_text(canvas, label, rect.centerx, rect.y + 6, 20, T.GOLD)


@dataclass(frozen=True)
class Button:
    rect: pygame.Rect
    label: str
    action: Callable
    active: bool = False


class DevScene(Scene):
    name = "dev"
    tabs = ("開關", "傳送", "角色", "道具", "存檔")

    def __init__(self, app):
        super().__init__(app)
        self.tab = 0
        self.selection = 0
        self.notice = ""

    @property
    def session(self):
        return self.app.session

    def buttons(self):
        page = (self.switch_buttons, self.travel_buttons, self.stat_buttons, self.item_buttons, self.save_buttons)
        tabs = [Button(pygame.Rect(168 + 246 * i, 232, 230, 60), label, lambda i=i: self.open_tab(i), i == self.tab)
                for i, label in enumerate(self.tabs)]
        return tabs + page[self.tab]()

    def open_tab(self, index):
        self.tab = index % len(self.tabs)
        self.selection = self.tab
        self.notice = ""

    def changed(self, notice):
        self.app.dirty = True
        self.notice = notice

    # Pages ----------------------------------------------------------------

    def switch_buttons(self):
        modes = self.app.dev
        rows = [Button(pygame.Rect(1040, 350 + 122 * i, 160, 64), "開" if modes.switches[name] else "關",
                       lambda name=name: modes.toggle(name), modes.switches[name])
                for i, name in enumerate(dev.SWITCHES)]
        return rows + [
            Button(pygame.Rect(1300, 350, 452, 64), "全部開啟", lambda: modes.set_all(True)),
            Button(pygame.Rect(1300, 430, 452, 64), "全部關閉", lambda: modes.set_all(False)),
            Button(pygame.Rect(1300, 510, 452, 64), "補滿生命", self.heal),
        ]

    def heal(self):
        self.session.player.hp = self.session.player.max_hp
        self.changed("生命值已補滿。")

    def travel_buttons(self):
        maps = [Button(pygame.Rect(168, 380 + 88 * i, 560, 68), MAP_NAMES[map_id],
                       lambda map_id=map_id: self.travel(dev.go_to_map, map_id)) for i, map_id in enumerate(dev.MAP_STARTS)]
        bosses = [Button(pygame.Rect(808, 380 + 88 * i, 560, 68), start.name,
                         lambda boss=boss: self.travel(dev.go_to_boss, boss))
                  for i, (boss, start) in enumerate(dev.BOSS_STARTS.items())]
        return maps + bosses

    def travel(self, go, target):
        try:
            go(self.app, target)
        except (ValueError, KeyError, TypeError) as error:
            self.notice = f"無法傳送：{error}"

    def stat_buttons(self):
        result = []
        for row, stat in enumerate(dev.STATS):
            for delta, x in ((-10, 500), (-1, 620), (1, 900), (10, 1020)):
                result.append(Button(pygame.Rect(x, 350 + 100 * row, 108, 64), f"{delta:+d}".replace("-", "−"),
                                     lambda stat=stat, delta=delta: self.adjust(stat, delta)))
        return result + [
            Button(pygame.Rect(1300, 350, 452, 64), "天賦全滿", self.fill_talents),
            Button(pygame.Rect(1300, 430, 452, 64), "清空天賦", self.clear_talents),
            Button(pygame.Rect(1300, 510, 452, 64), "補滿生命", self.heal),
        ]

    def adjust(self, stat, delta):
        dev.change_stat(self.session.player, stat, delta)
        self.changed("")

    def fill_talents(self):
        dev.max_talents(self.session)
        self.changed("所有天賦已點滿。")

    def clear_talents(self):
        self.session.skills.clear()
        self.changed("已清空天賦，不退還點數。")

    def item_buttons(self):
        result = []
        for i, item in enumerate(ITEMS):
            x, y = 168 + 808 * (i % 2), 322 + 65 * (i // 2)
            for quantity, offset in ((1, 520), (10, 640)):
                result.append(Button(pygame.Rect(x + offset, y, 108, 56), f"+{quantity}",
                                     lambda item=item, quantity=quantity: self.give(item, quantity)))
        return result

    def give(self, item, quantity):
        added = dev.give_item(self.session, item, quantity)
        if added:
            self.changed(f"已取得{item_name(item)} × {added}。")
        else:
            self.notice = "這件道具已達上限，或背包已滿。"

    def save_buttons(self):
        from scenes.saves import SaveSlotsScene
        copies = [Button(pygame.Rect(1040, 380 + 100 * i, 260, 64), "複製進來", lambda slot=slot: self.request_copy(slot))
                  for i, slot in enumerate(self.official) if slot["state"] == "valid"]
        return copies + [Button(pygame.Rect(168, 780, 560, 68), "開啟測試存檔",
                                lambda: self.app.stack.push(SaveSlotsScene(self.app, "save")))]

    def enter(self):
        # Official saves are only ever read here.
        self.official = self.app.official_saves.list_slots()

    def request_copy(self, slot):
        def copy():
            try:
                self.app.load_session(slot["session"])
                self.app.toast(f"已複製正式存檔 {slot['slot']}，原檔不會改變。")
            except (ValueError, OSError) as error:
                self.notice = f"無法複製：{error}"
        self.app.stack.push(ConfirmScene(self.app, "複製這個存檔？", "目前的測試進度會被取代，正式存檔不會改變。", copy))

    # Input ----------------------------------------------------------------

    def move(self, dx, dy):
        """Select the nearest button in one direction."""
        buttons = self.buttons()
        x, y = buttons[self.selection].rect.center
        best = None
        for index, button in enumerate(buttons):
            along = (button.rect.centerx - x) * dx + (button.rect.centery - y) * dy
            across = abs((button.rect.centerx - x) * dy) + abs((button.rect.centery - y) * dx)
            if along > 8 and (not dx or across < 32):
                score = along + 2 * across
                if best is None or score < best[0]:
                    best = score, index
        if best is not None:
            self.selection = best[1]

    def handle(self, event):
        inputs = self.app.input
        key = event.key if event.type == pygame.KEYDOWN and not getattr(event, "repeat", False) else None
        if inputs.pressed(event, "cancel") or key == pygame.K_F2:
            self.app.stack.pop()
        elif key == pygame.K_TAB:
            self.open_tab(self.tab + 1)
        elif inputs.pressed(event, "confirm"):
            self.buttons()[self.selection].action()
        elif event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
            point = self.app.viewport.point(event.pos)
            click = event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
            if click and (BACK.collidepoint(point) or BADGE.collidepoint(point)):
                self.app.stack.pop()
                return
            for index, button in enumerate(self.buttons()):
                if button.rect.collidepoint(point):
                    self.selection = index
                    if click:
                        button.action()
                    return
        else:
            for action, step in (("up", (0, -1)), ("down", (0, 1)), ("left", (-1, 0)), ("right", (1, 0))):
                if inputs.pressed(event, action):
                    self.move(*step)
                    return

    # Drawing --------------------------------------------------------------

    def render(self, canvas):
        p = self.app.paint
        heading(p, canvas, "開發者面板", "DEV MODE", pixel=False)
        p.panel(canvas, (136, 308, 1648, 660), RULE, "#141112")
        (self.draw_switches, self.draw_travel, self.draw_stats, self.draw_items, self.draw_saves)[self.tab](canvas)
        for index, button in enumerate(self.buttons()):
            focused = index == self.selection
            p.panel(canvas, button.rect, T.GOLD if focused or button.active else RULE, T.HOVER if focused else T.PANEL)
            p.center_text(canvas, button.label, button.rect.centerx, button.rect.centery - 19, 26,
                          T.GOLD if focused or button.active else T.TEXT)
        if self.notice:
            p.text(canvas, self.notice, (168, 926), 24, T.GOLD)
        footer(p, canvas, "方向鍵 選擇    ·    Enter 確認    ·    Tab 換頁", "Esc 返回")

    def draw_switches(self, canvas):
        p = self.app.paint
        for i, (title, description) in enumerate(dev.SWITCHES.values()):
            y = 340 + 122 * i
            p.text(canvas, title, (168, y), 32)
            p.text(canvas, description, (168, y + 48), 21, SOFT)
        p.wrap(canvas, "戰鬥中按 F4 跳出、F8 直接打贏。跳出沒有獎勵，直接打贏會給獎勵並推進劇情。", (1300, 620), 452, 22, SOFT)

    def draw_travel(self, canvas):
        p = self.app.paint
        p.text(canvas, "地圖", (168, 330), 26, T.GOLD)
        p.text(canvas, "Boss 前方", (808, 330), 26, T.GOLD)
        p.wrap(canvas, "傳送到 Boss 前會把劇情調到開打前，可以重複挑戰。按 E 或 Enter 開打。", (808, 670), 560, 22, SOFT)
        p.wrap(canvas, f"目前位置　{map_name(self.session)}", (168, 760), 560, 22, SOFT)

    def draw_stats(self, canvas):
        p = self.app.paint
        player = self.session.player
        for row, (stat, (label, _, _)) in enumerate(dev.STATS.items()):
            y = 350 + 100 * row
            p.text(canvas, label, (168, y + 10), 30)
            p.center_text(canvas, str(getattr(player, stat)), 814, y + 8, 34, T.GOLD, pixel=True)
        p.text(canvas, f"目前生命　{player.hp} / {player.max_hp}　　已點天賦　{len(self.session.skills)}", (168, 770), 24, SOFT)
        p.wrap(canvas, "每調整一級，生命上限會跟著變 5。攻擊、防禦立刻生效，天賦和裝備從下一場戰鬥開始生效。", (1300, 620), 452, 22, SOFT)

    def draw_items(self, canvas):
        p = self.app.paint
        for i, item in enumerate(ITEMS):
            x, y = 168 + 808 * (i % 2), 322 + 65 * (i // 2)
            p.text(canvas, item_name(item), (x, y + 9), 27)
            p.right_text(canvas, f"持有 {self.session.inventory.get(item, 0)}", x + 490, y + 12, 22, SOFT)

    def draw_saves(self, canvas):
        p = self.app.paint
        p.text(canvas, "從正式存檔複製進度（只讀取，不會改寫）", (168, 326), 26, T.GOLD)
        for i, slot in enumerate(self.official):
            y = 380 + 100 * i
            p.text(canvas, f"欄位 {slot['slot']}", (168, y + 12), 30)
            if slot["state"] == "valid":
                session = slot["session"]
                detail = f"{map_name(session)}　{p.ellipsize(session.player.name, 300, 26)}　等級 {session.player.level}"
            else:
                detail = "尚無存檔" if slot["state"] == "empty" else "無法讀取"
            p.text(canvas, detail, (340, y + 15), 26, SOFT)
        p.text(canvas, "測試存檔", (168, 730), 26, T.GOLD)
        p.wrap(canvas, "開發者模式的存檔和讀檔都用另一組欄位，跟正式存檔分開。", (808, 794), 700, 22, SOFT)
