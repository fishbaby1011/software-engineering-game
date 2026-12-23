from dataclasses import dataclass
from domain.talents import talent_rank


POTION = "glimmer_potion"
MEDIUM_POTION = "medium_healing_potion"
HIGH_POTION = "high_healing_potion"
IRON_POTION = "ironwall_potion"
FLOWER = "soothing_flower"
RESET_BOOK = "book_of_forgetting"
RELIC = "regicide_blade"
FATHER_TOKEN = "father_token"
CAPTAIN_TOKEN = "captain_token"
COMPANION_TOKEN = "companion_token"
INVENTORY_CAPACITY = 24
MAX_STACK = 999
EQUIPMENT_SLOTS = {
    "weapon": "武器", "hat": "頭部", "cape": "披風", "charm": "護符", "ring": "戒指", "token": "信物",
}


@dataclass(frozen=True)
class Item:
    name: str
    category: str
    description: str
    healing: int = 0


@dataclass(frozen=True)
class Gear(Item):
    slot: str = "weapon"
    attack: int = 0
    defense: int = 0
    timing: float = 0
    speed: float = 1
    hitbox: float = 1
    invulnerability: float = 0
    gold_percent: int = 100
    ward: bool = False
    max_hp: int = 0
    damage: float = 1


ITEMS = {
    POTION: Item("低級回復藥水", "藥水", "回復 10 點生命值。", healing=10),
    MEDIUM_POTION: Item("中級回復藥水", "藥水", "回復 30 點生命值。", healing=30),
    HIGH_POTION: Item("高級回復藥水", "藥水", "回復 60 點生命值。", healing=60),
    IRON_POTION: Item("鐵壁藥水", "藥水", "本場戰鬥防禦 +3，每場可使用一次。"),
    "rusty_sword": Gear("生鏽短劍", "武器", "攻擊 +3。", attack=3),
    "knight_sword": Gear("騎士長劍", "武器", "攻擊 +6。", attack=6),
    "hunter_bow": Gear("獵人短弓", "武器", "攻擊 +5，計時打擊的判定區加寬。", attack=5, timing=.04),
    "double_axe": Gear("雙刃戰斧", "武器", "攻擊 +10，計時打擊的判定區縮窄。", attack=10, timing=-.035),
    "leather_cap": Gear("皮革帽", "裝備", "傷害減免 +1。", slot="hat", defense=1),
    "iron_helmet": Gear("鐵頭盔", "裝備", "傷害減免 +3，移動速度 -5%。", slot="hat", defense=3, speed=.95),
    "feather_cape": Gear("輕羽披風", "裝備", "戰鬥中，受擊判定半徑縮小 10%。", slot="cape", hitbox=.9),
    "guardian_charm": Gear("守護護符", "裝備", "受擊後的無敵時間延長 0.5 秒。", slot="charm", invulnerability=.5),
    "lucky_ring": Gear("幸運戒指", "裝備", "戰鬥結算金幣 +20%。", slot="ring", gold_percent=120),
    "northern_token": Gear("北國信物", "裝備", "每回合抵銷第一下傷害。", slot="token", ward=True),
    FLOWER: Item("安撫之花", "特殊", "在 ACT 使用可增加敵人好感，並可在同一回合繼續交涉。"),
    RESET_BOOK: Item("遺忘之書", "特殊", "在背包使用可退回已投入的全部天賦點，並重新配點。"),
    FATHER_TOKEN: Gear("父親信物", "裝備", "月亮形狀的飾品。裝備時生命上限 +5。", slot="token", max_hp=5),
    CAPTAIN_TOKEN: Gear("隊長信物", "裝備", "狼頭形狀的飾品。造成的攻擊傷害 +10%。", slot="token", damage=1.1),
    COMPANION_TOKEN: Item("同伴的信物", "任務", "同伴臨終前交給你的信物。帶著所有人的期望走下去。"),
}
POTIONS = {key: item for key, item in ITEMS.items() if item.healing}
BATTLE_POTIONS = (*POTIONS, IRON_POTION)
SHOP_CATEGORIES = ("藥水", "武器", "裝備", "特殊")


def item_name(item):
    if item in ITEMS:
        return ITEMS[item].name
    return "弒王之刃" if item == RELIC else item


def change_equipment(session, slot, item):
    """Put on an item, or None to take off, keeping the life limit in step."""
    player = session.player
    before, after = (ITEMS.get(key) for key in (session.equipment.get(slot), item))
    session.equipment[slot] = item
    player.max_hp = max(1, player.max_hp + getattr(after, "max_hp", 0) - getattr(before, "max_hp", 0))
    player.hp = min(player.hp, player.max_hp)


def receive(session, item):
    """Add one story item unless the player already has it."""
    if item not in session.inventory and len(session.inventory) < INVENTORY_CAPACITY:
        session.inventory[item] = 1


def remove_items(inventory, item, quantity):
    remaining = inventory[item] - quantity
    if remaining:
        inventory[item] = remaining
    else:
        del inventory[item]


def heal_with_potion(session, item=POTION):
    player = session.player
    amount = min(POTIONS[item].healing + 3 * talent_rank(session, "vitality"), player.max_hp - player.hp)
    if amount > 0 and session.inventory.get(item):
        remove_items(session.inventory, item, 1)
        player.hp += amount
        return amount
    return 0


def equipped_in(session, slot):
    item = session.equipment.get(slot)
    gear = ITEMS.get(item)
    if isinstance(gear, Gear) and gear.slot == slot and session.inventory.get(item):
        return gear
    return None
