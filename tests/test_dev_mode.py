from types import SimpleNamespace

import pygame
import pytest

from core.app import App
from domain.items import ITEMS, POTION
from domain.session import GameSession
from domain.shop import Offer
from domain.talents import TALENTS
from scenes.battle import BattleScene
from scenes.dev import BADGE, SKIP, WIN, DevScene
from scenes.shop import ShopScene
from scenes.talents import TalentScene
from systems import dev


def start(monkeypatch, tmp_path, enabled=True):
    monkeypatch.setenv("KR_SAVE_DIR", str(tmp_path))
    monkeypatch.setenv("KR_DEV", "1" if enabled else "0")
    app = App()
    app.new_game()
    return app


@pytest.fixture
def app(monkeypatch, tmp_path):
    yield start(monkeypatch, tmp_path)
    pygame.quit()


@pytest.fixture
def player_app(monkeypatch, tmp_path):
    yield start(monkeypatch, tmp_path, enabled=False)
    pygame.quit()


def press(app, key):
    app.handle_events([pygame.event.Event(pygame.KEYDOWN, key=key), pygame.event.Event(pygame.KEYUP, key=key)])


def click(app, rect):
    bounds = app.viewport.bounds
    bounds = bounds() if callable(bounds) else bounds
    position = (round(bounds.x + rect.centerx * bounds.w / 1920), round(bounds.y + rect.centery * bounds.h / 1080))
    app.handle_events([pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=position)])


def use(app, label, index=0):
    panel = app.stack.top
    [button for button in panel.buttons() if button.label == label][index].action()


def hurt(battle):
    battle.start_dodge()
    battle.attack.hit = lambda shrink: "test"
    battle.attack.absorb = lambda token: None
    battle.invulnerable = 0
    battle.check_hit()


def test_only_the_exact_address_flag_enables_developer_mode():
    def browser(search):
        return SimpleNamespace(parent=SimpleNamespace(location=SimpleNamespace(search=search)))
    assert dev.requested(browser("?dev=1")) and dev.requested(browser("?a=2&dev=1"))
    for search in ("", "?dev=0", "?dev", "?dev=11", "?nodev=1"):
        assert not dev.requested(browser(search))


def test_normal_players_have_no_shortcuts_cheats_or_test_slots(player_app):
    app = player_app
    assert not any(app.dev.on(name) for name in dev.SWITCHES)
    assert app.saves is app.official_saves
    press(app, pygame.K_F2)
    click(app, BADGE)
    assert app.stack.top.name == "world"
    battle = BattleScene(app, "captain")
    app.stack.push(battle)
    for key in (pygame.K_F4, pygame.K_F8):
        press(app, key)
    for rect in (SKIP, WIN):
        click(app, rect)
    assert app.stack.top is battle and battle.phase == "command"
    hurt(battle)
    assert app.session.player.hp < app.session.player.max_hp


@pytest.mark.parametrize("on", [True, False])
def test_invincible_shows_the_hit_and_refills_even_a_fatal_one(app, on):
    app.dev.switches["invincible"] = on
    battle = BattleScene(app, "king")
    app.stack.push(battle)
    app.session.player.hp = 1
    hurt(battle)
    assert battle.took_damage and battle.last_hit[2].startswith("−")
    assert app.session.player.hp == (app.session.player.max_hp if on else 0)


@pytest.mark.parametrize("enemy", ["ruins_scout", "ruins_archer", "royal_hammer", "captain", "trial_guardian", "king"])
@pytest.mark.parametrize("by_mouse", [True, False])
def test_any_fight_can_be_skipped_without_rewards(app, enemy, by_mouse):
    before = app.session.player.exp, app.session.player.gold
    app.stack.push(BattleScene(app, enemy))
    click(app, SKIP) if by_mouse else press(app, pygame.K_F4)
    assert app.stack.top.name == "world" and not app.session.boss_results
    assert (app.session.player.exp, app.session.player.gold) == before
    assert (app.session.encounter_cooldown > 0) == (enemy in ("ruins_scout", "ruins_archer", "royal_hammer"))


@pytest.mark.parametrize("by_mouse", [True, False])
def test_instant_win_pays_once_and_continues_the_story(app, by_mouse):
    cleared = []
    app.stack.push(BattleScene(app, "captain", lambda: cleared.append(True)))
    for _ in range(2):
        click(app, WIN) if by_mouse else press(app, pygame.K_F8)
    assert app.stack.top.phase == "win" and app.session.player.exp == 30
    app.render()
    press(app, pygame.K_F4)
    assert cleared == [True] and app.session.boss_results == {"captain": "defeated"}


@pytest.mark.parametrize("boss", dev.BOSS_STARTS)
def test_boss_jump_is_playable_and_repeatable(app, boss):
    for _ in range(2):
        press(app, pygame.K_F2)
        app.stack.top.open_tab(1)
        use(app, dev.BOSS_STARTS[boss].name)
        world = app.stack.top
        assert world.name == "world" and world.world.walkable(app.session.position)
        assert world.world.exit_at(app.session.position) is None
        app.render()
        press(app, pygame.K_e)
        assert app.stack.top.name == "battle" and app.stack.top.enemy == boss
        press(app, pygame.K_F8)
        press(app, pygame.K_RETURN)
        assert app.session.boss_results[boss] == "defeated"
        if boss == "king":
            assert app.stack.top.name == "ending"
            app.enter_map("royal_city", "entry")


@pytest.mark.parametrize("map_id", dev.MAP_STARTS)
def test_map_jump_leaves_a_fight(app, map_id):
    app.stack.push(BattleScene(app, "ruins_archer"))
    press(app, pygame.K_F2)
    app.stack.top.travel(dev.go_to_map, map_id)
    assert [scene.name for scene in app.stack.scenes] == ["world"] and app.session.map_id == map_id


def test_encounters_can_be_switched_off(app, monkeypatch):
    monkeypatch.setattr("systems.encounters.random", lambda: 0.0)
    dev.go_to_map(app, "ruined_city")
    assert app.stack.top.story_step.dialogue == "companion_search"
    app.session.flags["captain_met"] = True

    def walk():
        app.input.held_keys.add("d")
        for _ in range(12):
            app.stack.top.update(.05)
        app.input.held_keys.discard("d")
    app.dev.toggle("no_encounters")
    walk()
    assert app.stack.top.name == "world"
    app.dev.toggle("no_encounters")
    walk()
    assert app.stack.top.name == "battle"


def test_free_shopping_and_talents_spend_nothing(app):
    shop = ShopScene(app, "商店", (Offer("double_axe", 500, 10),))
    app.stack.push(shop)
    shop.change_quantity(4)
    app.render()
    shop.request_trade()
    app.stack.top.selection = 1
    app.stack.top.choose()
    assert app.session.inventory["double_axe"] == 5 and app.session.player.gold == 0
    app.stack.pop()

    talents = TalentScene(app)
    app.stack.push(talents)
    app.render()
    talents.upgrade()  # the top node normally needs both middle nodes
    assert app.session.skills == ["armor_break"] and app.session.player.skill_points == 0
    app.dev.toggle("free_talents")
    talents.upgrade()
    assert app.session.skills == ["armor_break"]


def test_panel_edits_always_make_a_loadable_save(app):
    press(app, pygame.K_F2)
    panel = app.stack.top
    for tab in range(len(panel.tabs)):
        panel.open_tab(tab)
        app.render()
        for index in range(len(panel.buttons())):
            panel.selection = index
            app.render()
    player = app.session.player
    for delta, repeats in ((10, 1100), (-10, 1100)):
        for stat in dev.STATS:
            for _ in range(repeats):
                panel.adjust(stat, delta)
        assert GameSession.from_dict(app.session.to_dict()).player == player
        assert 1 <= player.hp <= player.max_hp
    for item in ITEMS:
        for _ in range(101):
            panel.give(item, 10)
    panel.fill_talents()
    assert all(app.session.inventory[item] == 999 for item in ITEMS)
    assert len(app.session.skills) == sum(talent.limit for talent in TALENTS.values())
    assert GameSession.from_dict(app.session.to_dict()).skills == app.session.skills


def test_changing_level_matches_natural_growth(app):
    player = app.session.player
    for _ in range(4):
        dev.change_stat(player, "level", 1)
    assert (player.level, player.max_hp, player.hp, player.exp) == (5, 40, 40, 160)
    dev.change_stat(player, "level", -10)
    assert (player.level, player.max_hp, player.hp, player.exp) == (1, 20, 20, 0)


def test_test_saves_never_touch_official_ones(app, tmp_path):
    official = GameSession()
    official.player.name = "正式"
    official.position = [704, 496]
    app.official_saves.save(1, official)
    before = (tmp_path / "kr.save.1.json").read_bytes()
    press(app, pygame.K_F2)
    app.stack.top.open_tab(4)
    app.render()
    use(app, "複製進來")
    app.stack.top.selection = 1
    app.stack.top.choose()
    assert app.stack.top.name == "world" and app.session.player.name == "正式"
    app.session.inventory[POTION] = 99
    app.saves.save(1, app.session)
    assert (tmp_path / "kr.save.1.json").read_bytes() == before
    assert app.saves.load(1)[0].inventory[POTION] == 99
    assert app.official_saves.load(1)[0].inventory[POTION] == 3


def test_every_panel_button_is_reachable_by_keyboard(app):
    app.official_saves.save(1, GameSession())
    press(app, pygame.K_F2)
    panel = app.stack.top
    for tab in range(len(panel.tabs)):
        panel.open_tab(tab)
        seen, queue = {panel.selection}, [panel.selection]
        while queue:
            origin = queue.pop()
            for step in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                panel.selection = origin
                panel.move(*step)
                if panel.selection not in seen:
                    seen.add(panel.selection)
                    queue.append(panel.selection)
        assert seen == set(range(len(panel.buttons()))), panel.tabs[tab]
    press(app, pygame.K_F2)
    assert app.stack.top.name == "world"


def test_panel_stays_closed_where_it_would_interrupt(app):
    from scenes.settings import SettingsScene
    app.stack.push(SettingsScene(app))
    press(app, pygame.K_F2)
    click(app, BADGE)
    assert not any(isinstance(scene, DevScene) for scene in app.stack.scenes)
