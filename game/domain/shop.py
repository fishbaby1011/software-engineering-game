from dataclasses import dataclass

from domain.items import INVENTORY_CAPACITY, ITEMS, MAX_STACK, remove_items
from domain.session import MAX_GOLD, integer


@dataclass(frozen=True)
class Offer:
    item: str
    buy: int
    sell: int

    def __post_init__(self):
        if self.item not in ITEMS or not integer(self.buy, 1, MAX_GOLD) or not integer(self.sell, 1, self.buy - 1):
            raise ValueError("商店商品或價格無效。")


def trade_issue(session, offer, quantity, buying, free=False):
    if not integer(quantity, 1, MAX_STACK):
        return "交易數量無效。"
    inventory = session.inventory
    owned = inventory.get(offer.item, 0)
    if buying:
        shortfall = offer.buy * quantity - session.player.gold
        if shortfall > 0 and not free:
            return f"金幣不足，還差 {shortfall:,} 枚。"
        if not owned and len(inventory) >= INVENTORY_CAPACITY:
            return "背包已滿，需要空出一格。"
        if owned + quantity > MAX_STACK:
            return f"同一種道具最多可持有 {MAX_STACK} 件。"
    else:
        if offer.item in session.equipment.values():
            return "請先卸下裝備，再出售。"
        if owned < quantity:
            return "背包裡的數量不足。"
        if session.player.gold + offer.sell * quantity > MAX_GOLD:
            return "持有金幣已達上限。"
    return ""


def trade(session, offer, quantity, buying, free=False):
    issue = trade_issue(session, offer, quantity, buying, free)
    if issue:
        raise ValueError(issue)
    if buying:
        session.inventory[offer.item] = session.inventory.get(offer.item, 0) + quantity
        if not free:
            session.player.gold -= offer.buy * quantity
    else:
        remove_items(session.inventory, offer.item, quantity)
        session.player.gold += offer.sell * quantity
