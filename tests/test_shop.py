from collections import Counter
from pathlib import Path

import pytest

from domain.items import (
    CAPTAIN_TOKEN, COMPANION_TOKEN, FATHER_TOKEN, HIGH_POTION, INVENTORY_CAPACITY, ITEMS, MAX_STACK, MEDIUM_POTION,
    POTION, RELIC, heal_with_potion,
)
from domain.session import MAX_GOLD, GameSession
from domain.shop import Offer, trade
from services.content import ContentRepository


STORY_ITEMS = {FATHER_TOKEN, CAPTAIN_TOKEN, COMPANION_TOKEN}


def test_requested_catalog_and_legacy_save():
    content = ContentRepository(Path(__file__).resolve().parents[1] / "game" / "data")
    _, goods = content.shop("ruined_market")
    assert {offer.item for offer in goods} == ITEMS.keys() - STORY_ITEMS
    assert Counter(ITEMS[offer.item].category for offer in goods) == {"藥水": 4, "武器": 4, "裝備": 6, "特殊": 2}
    old_save = GameSession().to_dict()
    old_save["equipment"] = {"weapon": None, "hat": None}
    loaded = GameSession.from_dict(old_save)
    assert loaded.inventory == {POTION: 3}
    assert loaded.equipment["ring"] is None and loaded.equipment["token"] is None


@pytest.mark.parametrize(("potion", "amount"), [(POTION, 10), (MEDIUM_POTION, 30), (HIGH_POTION, 60)])
def test_recovery_potions_heal_and_respect_maximum(potion, amount):
    session = GameSession(inventory={potion: 2})
    session.player.hp = 1
    session.player.max_hp = 80
    assert heal_with_potion(session, potion) == amount
    assert session.player.hp == 1 + amount and session.inventory[potion] == 1
    session.player.hp = 79
    assert heal_with_potion(session, potion) == 1 and potion not in session.inventory


def test_trade_rejects_insufficient_funds_and_full_inventory_without_changes():
    session = GameSession()
    basic = Offer(POTION, 8, 4)
    medium = Offer(MEDIUM_POTION, 18, 9)
    with pytest.raises(ValueError, match="金幣不足"):
        trade(session, basic, 1, buying=True)
    assert session.player.gold == 0 and session.inventory == {POTION: 3}

    session.player.gold = 100
    session.inventory.update({f"item_{i}": 1 for i in range(INVENTORY_CAPACITY - 1)})
    before = session.to_dict()
    with pytest.raises(ValueError, match="背包已滿"):
        trade(session, medium, 1, buying=True)
    assert session.to_dict() == before
    trade(session, basic, 2, buying=True)
    assert session.player.gold == 84 and session.inventory[POTION] == 5


def test_trade_rejects_stack_overflow_invalid_quantities_and_quest_goods():
    session = GameSession()
    session.player.gold = MAX_GOLD
    session.inventory[POTION] = MAX_STACK
    basic = Offer(POTION, 8, 4)
    before = session.to_dict()
    with pytest.raises(ValueError, match="最多可持有"):
        trade(session, basic, 1, buying=True)
    with pytest.raises(ValueError, match="上限"):
        trade(session, basic, 1, buying=False)
    with pytest.raises(ValueError, match="數量無效"):
        trade(session, basic, -1, buying=False)
    with pytest.raises(ValueError):
        Offer(RELIC, 100, 50)
    assert session.to_dict() == before
