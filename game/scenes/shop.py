import pygame

from core.scenes import Scene
from domain.items import INVENTORY_CAPACITY, ITEMS, MAX_STACK, SHOP_CATEGORIES, item_name
from domain.shop import trade, trade_issue
from scenes.common import ConfirmScene
from scenes.story import story_header
from ui import theme as T
from ui.journey import RULE, SELECTED, SOFT, footer


class ShopScene(Scene):
    name = "shop"
    tabs = (pygame.Rect(200, 310, 224, 58), pygame.Rect(438, 310, 224, 58))
    categories = ("全部", *SHOP_CATEGORIES)
    category_tabs = tuple(pygame.Rect(200 + index * 174, 379, 163, 42) for index in range(5))
    item_list = pygame.Rect(200, 463, 866, 312)
    row_height = 78
    minus = pygame.Rect(1160, 620, 76, 64)
    plus = pygame.Rect(1386, 620, 76, 64)
    confirm = pygame.Rect(1160, 768, 552, 68)
    leave = pygame.Rect(1512, 986, 240, 62)

    def __init__(self, app, title, goods):
        super().__init__(app)
        self.session = app.session
        self.title = title
        self.goods = goods
        self.buying = True
        self.category = "全部"
        self.selection = 0
        self.quantity = 1
        self.notice = ""
        self.last_click = None
        portrait = app.paint.image("merchant.png", "world")
        self.portrait = pygame.transform.scale_by(portrait, 2)

    @property
    def free(self):
        return self.app.dev.on("free_shopping")

    @property
    def offers(self):
        return tuple(offer for offer in self.goods
                     if (self.buying or self.session.inventory.get(offer.item))
                     and (self.category == "全部" or ITEMS[offer.item].category == self.category))

    @property
    def selected(self):
        offers = self.offers
        return offers[self.selection] if self.selection < len(offers) else None

    def set_mode(self, buying):
        if self.buying != buying:
            self.buying = buying
            self.select(0)

    def select(self, index):
        self.selection = index % max(1, len(self.offers))
        self.quantity = 1
        self.notice = ""
        self.last_click = None

    def change_quantity(self, delta):
        offer = self.selected
        if offer is not None:
            owned = self.session.inventory.get(offer.item, 0)
            limit = owned
            if self.buying:
                limit = MAX_STACK - owned
                if not self.free:
                    limit = min(limit, self.session.player.gold // offer.buy)
            self.quantity = max(1, min(limit, self.quantity + delta))
            self.notice = ""

    def request_trade(self):
        offer = self.selected
        if offer is None:
            return
        quantity, buying = self.quantity, self.buying
        issue = trade_issue(self.session, offer, quantity, buying, self.free)
        if issue:
            self.notice = issue
            return
        action = "購買" if buying else "出售"
        total = quantity * (offer.buy if buying else offer.sell)
        name = item_name(offer.item)

        def complete():
            try:
                trade(self.session, offer, quantity, buying, self.free)
            except ValueError as error:
                self.notice = str(error)
                return
            self.app.dirty = True
            self.app.audio.play("pickup" if buying else "ui")
            self.select(min(self.selection, max(0, len(self.offers) - 1)))
            self.notice = f"已{action} {name} × {quantity}。"

        coins = "支付" if buying else "獲得"
        self.last_click = None
        self.app.stack.push(ConfirmScene(self.app, f"確認{action}？",
                                         f"{name} × {quantity}，{coins} {total:,} 枚金幣。", complete))

    def visible_offers(self):
        offers = self.offers
        count = self.item_list.h // self.row_height
        start = max(0, self.selection - count + 1)
        for idx in range(start, min(len(offers), start + count)):
            row = self.item_list.move(0, (idx - start) * self.row_height)
            row.height = self.row_height - 10
            yield idx, row, offers[idx]

    def click(self, event):
        point = self.app.viewport.point(event.pos)
        if self.leave.collidepoint(point):
            self.app.stack.pop()
        elif self.minus.collidepoint(point):
            self.change_quantity(-1)
        elif self.plus.collidepoint(point):
            self.change_quantity(1)
        elif self.confirm.collidepoint(point):
            self.request_trade()
        else:
            for buying, rect in zip((True, False), self.tabs):
                if rect.collidepoint(point):
                    self.set_mode(buying)
                    return
            for category, rect in zip(self.categories, self.category_tabs):
                if rect.collidepoint(point):
                    self.category = category
                    self.select(0)
                    return
            for idx, rect, _ in self.visible_offers():
                if rect.collidepoint(point):
                    now = pygame.time.get_ticks()
                    if self.last_click and self.last_click[0] == idx and now - self.last_click[1] <= 350:
                        self.request_trade()
                    else:
                        if idx != self.selection:
                            self.select(idx)
                        self.last_click = idx, now
                    return

    def handle(self, event):
        inputs = self.app.input
        if inputs.pressed(event, "cancel"):
            self.app.stack.pop()
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_TAB and not getattr(event, "repeat", False):
            self.set_mode(not self.buying)
        elif inputs.pressed(event, "up") or inputs.pressed(event, "down"):
            self.select(self.selection + (1 if inputs.pressed(event, "down") else -1))
        elif event.type == pygame.MOUSEWHEEL:
            self.select(self.selection - event.y)
        elif inputs.pressed(event, "left") or inputs.pressed(event, "right"):
            self.change_quantity(1 if inputs.pressed(event, "right") else -1)
        elif inputs.pressed(event, "confirm"):
            self.request_trade()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.click(event)

    def render(self, canvas):
        p = self.app.paint
        gold = "∞" if self.free else f"{self.session.player.gold:,}"
        story_header(p, canvas, self.title, "商店  SHOP", "選擇商品、數量，再確認買賣。")
        p.right_text(canvas, f"持有金幣  {gold}", 1752, 218, 28, T.GOLD)
        p.panel(canvas, (168, 282, 930, 590), RULE)
        p.panel(canvas, (1124, 282, 628, 590), RULE)
        p.button(canvas, self.tabs[0], "買入", focused=self.buying, size=27)
        p.button(canvas, self.tabs[1], "賣出", focused=not self.buying, size=27)
        for category, rect in zip(self.categories, self.category_tabs):
            p.panel(canvas, rect, T.GOLD if category == self.category else RULE, SELECTED if category == self.category else T.BG)
            p.center_text(canvas, category, rect.centerx, rect.y + 8, 22)
        p.text(canvas, "名稱", (226, 438), 18, SOFT)
        p.right_text(canvas, "持有", 834, 438, 18, SOFT)
        p.right_text(canvas, "單價", 1038, 438, 18, SOFT)
        for idx, rect, offer in self.visible_offers():
            selected = idx == self.selection
            p.panel(canvas, rect, T.GOLD if selected else RULE, SELECTED if selected else T.BG)
            p.text(canvas, item_name(offer.item), (rect.x + 26, rect.y + 16), 29,
                   T.GOLD if selected else T.TEXT)
            p.right_text(canvas, str(self.session.inventory.get(offer.item, 0)), 834, rect.y + 17, 26, SOFT)
            p.right_text(canvas, f"{offer.buy if self.buying else offer.sell:,} 金幣", 1038, rect.y + 17, 26)
        p.text(canvas, f"背包  {len(self.session.inventory)} / {INVENTORY_CAPACITY} 格", (226, 808), 21, SOFT)
        if self.offers:
            p.right_text(canvas, f"{self.selection + 1} / {len(self.offers)}", 1038, 808, 21, SOFT)
        canvas.blit(self.portrait, self.portrait.get_rect(topright=(1712, 316)))
        issue = self.draw_offer(canvas)
        if self.notice or issue:
            p.text(canvas, self.notice or issue, (172, 891), 25, T.GOLD if self.notice and not issue else T.MUTED)
        footer(p, canvas, "↑ ↓ 選商品    ← → 調數量    Tab 切換買賣    Enter／雙擊 確認", "")
        p.button(canvas, self.leave, "返回冒險", size=24)
        p.right_text(canvas, "Esc", 1728, 1005, 20, SOFT)

    def draw_offer(self, canvas):
        p = self.app.paint
        offer = self.selected
        if offer is None:
            p.text(canvas, "這個分類沒有商品。" if self.buying else "背包裡沒有符合分類的道具。",
                   (1160, 352), 25, SOFT)
            return ""

        data = ITEMS[offer.item]
        p.text(canvas, data.name, (1160, 338), 37, T.TEXT)
        p.text(canvas, data.category, (1160, 405), 23, T.GOLD)
        p.wrap(canvas, data.description, (1160, 453), 390, 24, SOFT)
        pygame.draw.line(canvas, RULE, (1160, 567), (1712, 567))
        p.text(canvas, "交易數量", (1160, 583), 20, SOFT)
        for button, text in ((self.minus, "−"), (self.plus, "+")):
            p.panel(canvas, button, RULE, T.HOVER)
            p.center_text(canvas, text, button.centerx, button.y + 12, 30)
        p.center_text(canvas, str(self.quantity), 1311, 636, 32, pixel=True)
        total = self.quantity * (offer.buy if self.buying else offer.sell)
        p.text(canvas, "合計", (1160, 701), 23, SOFT)
        p.right_text(canvas, f"{total:,} 金幣", 1712, 698, 32, T.GOLD)
        issue = trade_issue(self.session, offer, self.quantity, self.buying, self.free)
        p.button(canvas, self.confirm, "確認購買" if self.buying else "確認出售",
                 focused=not issue, enabled=not issue, size=27)
        return issue
