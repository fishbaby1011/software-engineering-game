import pygame
from core.scenes import Scene
from domain.items import (
    EQUIPMENT_SLOTS, INVENTORY_CAPACITY, ITEMS, POTION, POTIONS, RELIC, RESET_BOOK, Gear,
    change_equipment, heal_with_potion, item_name, remove_items,
)
from domain.session import RELIC_BONUS, integer
from scenes.common import ConfirmScene
from ui import theme as T
from ui.journey import RULE, SOFT, map_name

CATEGORIES = ("全部", "消耗品", "裝備", "素材", "任務", "特殊")
BAG_PANEL = "#141112"
POTION_LAYERS = (
    ("imgGlassBottle", 20, 20), ("imgHealingLiquid", 26, 38),
    ("imgSquareCork", 29, 14), ("imgNeckTwine", 26, 23), ("imgPaleReflection", 26, 35),
)
DETAIL_LAYERS = (
    ("imgGlassBottle2", 30, 35), ("imgHealingLiquid1", 35, 60),
    ("imgSquareCork2", 45, 25), ("imgNeckTwine1", 45, 40), ("imgPaleReflection1", 40, 65),
)
SWORD_LAYERS = (
    ("imgIronBlade", 14, 11), ("imgLeatherGrip", 17, 44),
    ("imgBronzeCrossguard", 23, 35), ("imgBronzePommel", 14, 56),
)


class InventoryScene(Scene):
    name = "inventory"
    tabs = [pygame.Rect(200 + 157 * i, 224, 149, 56) for i in range(len(CATEGORIES))]
    cells = [pygame.Rect(200 + 118 * (i % 8), 344 + 118 * (i // 8), 106, 106)
             for i in range(INVENTORY_CAPACITY)]
    use_rect = pygame.Rect(1224, 764, 241, 72)
    discard_rect = pygame.Rect(1481, 764, 239, 72)
    back_rect = pygame.Rect(1504, 952, 248, 72)

    def __init__(self, app, session=None, on_potion=None):
        super().__init__(app)
        self.session = app.session if session is None else session
        self.on_potion = on_potion
        self.tab = 0
        self.selection = 0

    def item_groups(self):
        session = self.session
        bag = session.inventory
        regular = [item for item in ITEMS if item in bag]
        regular.extend(sorted(item for item in bag if item not in ITEMS and item != RELIC))
        keepsakes = [item for item in regular if item in ITEMS and ITEMS[item].category == "任務"]
        quest = ([RELIC] if session.flags.get("relic_obtained") else []) + keepsakes
        # Quest items remain reachable from their own tab when the regular grid is full.
        all_items = (regular + [item for item in quest if item not in regular])[:len(self.cells)]
        return (all_items, [item for item in regular if item in ITEMS and ITEMS[item].category == "藥水"],
                [item for item in regular if isinstance(ITEMS.get(item), Gear)],
                [item for item in regular if item not in ITEMS], quest,
                [item for item in regular if item in ITEMS and ITEMS[item].category == "特殊"])

    @property
    def items(self):
        return self.item_groups()[self.tab]

    @property
    def selected(self):
        items = self.items
        return items[self.selection] if self.selection < len(items) else None

    def select_tab(self, index):
        self.tab = index % len(CATEGORIES)
        self.selection = 0

    def discard_item(self, item):
        remove_items(self.session.inventory, item, 1)
        self.app.dirty = True

    def use(self):
        item = self.selected
        data = ITEMS.get(item)
        if self.on_potion is not None and item != POTION:
            return
        if isinstance(data, Gear):
            equipment = self.session.equipment
            unequip = equipment.get(data.slot) == item
            change_equipment(self.session, data.slot, None if unequip else item)
            self.app.dirty = True
            self.app.toast(f"已{'卸下' if unequip else '裝備'}{data.name}。")
            return
        if item == RESET_BOOK:
            self.request_talent_reset()
            return
        if item not in POTIONS:
            if data:
                self.app.toast("這是任務道具，無法使用。" if data.category == "任務" else "這件道具只能在戰鬥中使用。")
            return
        amount = heal_with_potion(self.session, item)
        if not amount:
            self.app.toast("生命值已滿。")
            return
        if self.on_potion is not None:
            self.on_potion()
            return
        self.app.dirty = True
        self.app.toast(f"已使用{item_name(item)}，恢復 {amount} 點生命值。")

    def request_talent_reset(self):
        session = self.session
        if not session.skills:
            self.app.toast("目前沒有已投入的天賦點。")
            return
        points = len(session.skills)
        if not integer(session.player.skill_points + points):
            self.app.toast("退回後會超過天賦點上限。")
            return

        def reset():
            remove_items(session.inventory, RESET_BOOK, 1)
            session.player.skill_points += points
            session.skills.clear()
            self.app.dirty = True
            self.app.toast(f"已重置天賦，退回 {points} 點。")

        self.app.stack.push(ConfirmScene(self.app, "使用遺忘之書？", f"消耗 1 本遺忘之書，退回 {points} 點天賦。", reset))

    def discard(self):
        item = self.selected
        if item in ITEMS and self.on_potion is None and ITEMS[item].category != "任務":
            if item in self.session.equipment.values():
                self.app.toast("請先卸下裝備，再丟棄。")
                return
            name = item_name(item)
            self.app.stack.push(ConfirmScene(self.app, f"丟棄{name}？", f"將從背包移除 1 件{name}。",
                                             lambda: self.discard_item(item)))

    def use_label(self, item):
        data = ITEMS.get(item)
        if self.on_potion is not None and item != POTION:
            return ""
        if isinstance(data, Gear):
            return "卸下" if self.session.equipment.get(data.slot) == item else "裝備"
        return "使用" if item in POTIONS or item == RESET_BOOK else ""

    def practice_use(self, event):
        # The tutorial teaches U; every other bag keeps the confirm key.
        return self.on_potion is not None and event.type == pygame.KEYDOWN and event.key == pygame.K_u

    def handle(self, event):
        inputs = self.app.input
        if inputs.pressed(event, "cancel"):
            self.app.stack.pop()
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_TAB:
            self.select_tab(self.tab + 1)
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_DELETE:
            self.discard()
        elif inputs.pressed(event, "confirm") or self.practice_use(event):
            self.use()
        elif any(inputs.pressed(event, action) for action in ("up", "down", "left", "right")):
            for action, step in (("up", -8), ("down", 8), ("left", -1), ("right", 1)):
                if inputs.pressed(event, action):
                    self.selection = (self.selection + step) % len(self.cells)
                    break
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            point = self.app.viewport.point(event.pos)
            if self.back_rect.collidepoint(point):
                self.app.stack.pop()
            elif self.use_rect.collidepoint(point):
                self.use()
            elif self.discard_rect.collidepoint(point):
                self.discard()
            else:
                for i, rect in enumerate(self.tabs):
                    if rect.collidepoint(point):
                        self.select_tab(i)
                        return
                for i, rect in enumerate(self.cells):
                    if rect.collidepoint(point):
                        self.selection = i
                        return

    def paint_item(self, canvas, position, layers):
        for name, x, y in layers:
            self.app.paint.icon(canvas, f"bag-{name}.svg", (position[0] + x, position[1] + y))

    def render(self, canvas):
        p = self.app.paint
        session = self.session
        player = session.player
        bag = session.inventory
        groups = self.item_groups()
        items = groups[self.tab]
        p.background(canvas, "bag")
        p.icon(canvas, "bag-img1.svg", (168, 56))
        p.text(canvas, "制衡老王", (201, 48), 30, pixel=True, spacing=3)
        pygame.draw.line(canvas, RULE, (349, 68), (413, 68))
        p.text(canvas, map_name(session), (431, 50), 22, SOFT)
        p.right_text(canvas, f"{player.name}   等級 {player.level:02d}   |   HP {player.hp} / {player.max_hp}",
                     1752, 48, 24, T.GOLD, pixel=True)
        p.text(canvas, "背包", (168, 112), 56, pixel=True, spacing=8)
        subtitle = "教學 04 / 05・回復生命" if self.on_potion else "把微小的希望，帶在身上。"
        p.text(canvas, subtitle, (312, 144), 20, SOFT)
        p.right_text(canvas, f"已用容量  {len(bag)} / {INVENTORY_CAPACITY} 格", 1752, 122, 26)

        p.panel(canvas, (168, 200, 1000, 704), T.BORDER, BAG_PANEL)
        p.panel(canvas, (1192, 200, 560, 704), T.TEXT, BAG_PANEL)
        pygame.draw.rect(canvas, T.LINE, (1198, 206, 548, 692), 1)
        for i, rect in enumerate(self.tabs):
            p.button(canvas, rect, f"{CATEGORIES[i]} {len(groups[i])}", self.tab == i, size=24)
        p.text(canvas, "隨身物品", (200, 300), 18, SOFT)
        p.right_text(canvas, "依類別排列  ↓", 1136, 300, 17, SOFT)
        for i, rect in enumerate(self.cells):
            selected = i == self.selection
            p.panel(canvas, rect, T.GOLD if selected else T.LINE, T.HOVER if selected else T.BG)
            pygame.draw.rect(canvas, T.LINE, rect.inflate(-10, -10), 1)
            if selected:
                pygame.draw.rect(canvas, T.GOLD, (rect.x + 7, rect.y + 7, 5, 5))
            if i < len(items):
                item = items[i]
                data = ITEMS.get(item)
                if data and data.category == "藥水":
                    self.paint_item(canvas, (rect.x + 12, rect.y + 9), POTION_LAYERS)
                    if data.healing:
                        p.text(canvas, str(data.healing), (rect.x + 8, rect.y + 7), 16, T.GOLD, pixel=True)
                elif item == RELIC:
                    self.paint_item(canvas, (rect.x + 15, rect.y + 12), SWORD_LAYERS)
                    p.text(canvas, "任務", (rect.x + 7, rect.y + 6), 14, T.GOLD)
                elif data:
                    p.center_text(canvas, data.category, rect.centerx, rect.y + 27, 23, SOFT)
                else:
                    p.text(canvas, "?", (rect.x + 42, rect.y + 26), 32, SOFT)
                if item in session.equipment.values():
                    p.text(canvas, "已裝備", (rect.x + 8, rect.y + 7), 15, T.GOLD)
                p.right_text(canvas, str(1 if item == RELIC else bag[item]), rect.right - 8,
                             rect.bottom - 32, 23, pixel=True)
            else:
                pygame.draw.rect(canvas, T.LINE, (rect.centerx - 2, rect.centery - 2, 4, 4))
        item = items[self.selection] if self.selection < len(items) else None
        if item:
            quantity = 1 if item == RELIC else bag[item]
            p.text(canvas, f"· {item_name(item)}  × {quantity}", (200, 712), 23, T.GOLD)
        pygame.draw.line(canvas, T.LINE, (200, 774), (1136, 774))
        p.icon(canvas, "bag-imgCoins.svg", (200, 812))
        p.text(canvas, "持有金幣", (244, 792), 16, SOFT)
        gold = "∞" if self.app.dev.on("free_shopping") else f"{player.gold:,}"
        p.text(canvas, gold, (244, 818), 30, T.GOLD, pixel=True)
        p.icon(canvas, "bag-imgGem.svg", (618, 812))
        p.text(canvas, "餘燼碎片", (662, 792), 16, SOFT)
        p.text(canvas, str(bag.get("ember_shard", 0)), (662, 818), 30, pixel=True)
        p.right_text(canvas, f"尚有 {INVENTORY_CAPACITY - len(bag)} 個空格", 1136, 800, 18)
        p.right_text(canvas, "同類物品可堆疊", 1136, 830, 15, SOFT)

        p.text(canvas, "物品詳情", (1224, 234), 18, SOFT, spacing=3)
        if item in POTIONS:
            potion = POTIONS[item]
            p.right_text(canvas, "消耗品・回復", 1720, 234, 20, T.GOLD, pixel=True)
            p.panel(canvas, (1224, 286, 136, 136), T.BORDER, T.HOVER)
            self.paint_item(canvas, (1231, 293), DETAIL_LAYERS)
            p.text(canvas, potion.name, (1384, 312), 36, pixel=True)
            p.text(canvas, f"持有數量  {bag[item]}", (1384, 370), 20, T.MUTED)
            pygame.draw.line(canvas, T.LINE, (1224, 445), (1720, 445))
            p.text(canvas, f"恢復 {potion.healing} 點生命值", (1224, 475), 30, T.GOLD, pixel=True)
            p.text(canvas, "使用後消耗 1 瓶。", (1224, 526), 18, T.MUTED)
            p.wrap(canvas, potion.description, (1224, 576), 496, 23, T.MUTED)
            p.panel(canvas, (1224, 676, 496, 64), T.LINE, T.BG)
            p.text(canvas, "使用後 HP", (1240, 695), 17, SOFT)
            hp = min(player.max_hp, player.hp + potion.healing)
            p.right_text(canvas, f"{player.hp} → {hp} / {player.max_hp}", 1704, 690, 24, T.GOLD, pixel=True)
        elif item in ITEMS:
            data = ITEMS[item]
            p.right_text(canvas, data.category, 1720, 234, 20, T.GOLD)
            p.text(canvas, data.name, (1224, 312), 36, pixel=True)
            p.text(canvas, f"持有數量  {bag[item]}", (1224, 370), 20, T.MUTED)
            pygame.draw.line(canvas, T.LINE, (1224, 445), (1720, 445))
            p.wrap(canvas, data.description, (1224, 475), 496, 28, T.GOLD)
            if isinstance(data, Gear):
                equipped = session.equipment.get(data.slot)
                state = f"目前裝備  {item_name(equipped)}" if equipped else "目前空置"
                p.text(canvas, f"{EQUIPMENT_SLOTS[data.slot]}欄  ·  {state}", (1224, 627), 22, SOFT)
            elif item != RESET_BOOK and data.category != "任務":
                p.text(canvas, "請在戰鬥指令中使用。", (1224, 627), 22, SOFT)
        elif item == RELIC:
            p.right_text(canvas, "武器・任務道具", 1720, 234, 20, T.GOLD)
            p.panel(canvas, (1224, 286, 136, 136), T.GOLD, T.HOVER)
            self.paint_item(canvas, (1254, 316), SWORD_LAYERS)
            p.text(canvas, item_name(item), (1384, 312), 36, pixel=True)
            p.text(canvas, "已取得・自動生效", (1384, 370), 20, T.MUTED)
            pygame.draw.line(canvas, T.LINE, (1224, 445), (1720, 445))
            p.text(canvas, f"戰鬥攻擊力 +{RELIC_BONUS}", (1224, 475), 30, T.GOLD)
            p.wrap(canvas, "解開地牢封印後取得。弒王之刃會開啟冒險區通往皇城的光點。",
                   (1224, 542), 494, 24, T.MUTED)
            p.text(canvas, "任務道具無法丟棄，也不占背包容量。", (1224, 828), 21, T.MUTED)
        elif item:
            p.wrap(canvas, item_name(item), (1224, 312), 496, 36)
            p.text(canvas, f"持有數量  {bag[item]}", (1224, 420), 20, T.MUTED)
        else:
            p.text(canvas, "此欄位沒有物品", (1224, 300), 26, T.MUTED)
        pygame.draw.line(canvas, T.LINE, (168, 928), (1752, 928))
        hint = "↑ ↓ ← → 選擇物品    Tab 切換分類"
        action = self.use_label(item)
        if action:
            p.button(canvas, self.use_rect, action, focused=True, size=27)
            key = "Enter" if self.on_potion is None else "U"
            p.right_text(canvas, key, 1441, 788, 20, T.GOLD, pixel=True)
            hint += f"    {key} {action}"
        if (item in ITEMS and self.on_potion is None and ITEMS[item].category != "任務"
                and item not in session.equipment.values()):
            p.button(canvas, self.discard_rect, "丟棄", size=27)
            p.right_text(canvas, "Del", 1696, 788, 20, SOFT, pixel=True)
            hint += "    Del 丟棄"
        p.text(canvas, hint, (168, 955), 19, T.MUTED)
        if self.on_potion is not None:
            p.text(canvas, f"選「使用」或按 U，喝下{item_name(POTION)}。", (1224, 856), 18, T.GOLD)
            p.text(canvas, "＊ 爸爸在等你。喝完藥水就回去繼續練習。", (168, 992), 17, T.GOLD)
        p.button(canvas, self.back_rect, "返回", size=30)
        p.right_text(canvas, "Esc", 1728, 974, 20, SOFT, pixel=True)
