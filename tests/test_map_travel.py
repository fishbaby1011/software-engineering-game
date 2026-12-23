from pathlib import Path

import pygame
import pytest

from core.app import App
from domain.items import FLOWER, IRON_POTION, MEDIUM_POTION, RESET_BOOK
from domain.shop import Offer, trade
from scenes.battle import BattleScene
from scenes.inventory import InventoryScene
from systems.attacks import (
    ATTACKS, KING_SECOND_STAGE, ArrowHoming, ArrowRing, ArrowSpread, CaptainLunge, CaptainShield, GuardianCross,
    GuardianSpiral, GuardianWeb, KingHook, KingRockfall, KingSweep, KingThrust, KingWaves, KingWiden, SpearCombo,
    SpearRain, SpearThrust, SwordCross, SwordSpin, SwordSweep,
)


def map_data(spawns=(), exits=(), art=None):
    return {
        "width": 32, "height": 16, "tilewidth": 48, "tileheight": 48,
        "properties": [{"name": "art", "value": art}] if art else [],
        "layers": [
            {"name": "Collision", "data": [0] * (32 * 16)},
            {"name": "Spawns", "objects": [
                {"name": name, "x": x, "y": y} for name, x, y in spawns
            ]},
            {"name": "Exits", "objects": list(exits)},
        ],
    }


def gate(x, y, target_map, target_spawn, flag=None):
    props = {"targetMap": target_map, "targetSpawn": target_spawn}
    if flag:
        props["requiresFlag"] = flag
    return {
        "name": "出口", "x": x, "y": y, "width": 32, "height": 32,
        "properties": [{"name": name, "value": value} for name, value in props.items()],
    }


@pytest.fixture
def app(monkeypatch, tmp_path):
    monkeypatch.setenv("KR_SAVE_DIR", str(tmp_path))
    monkeypatch.setattr("systems.encounters.random", lambda: 1.0)
    app = App()
    yield app
    pygame.quit()


def step(app, key, dt=.2):
    app.input.held_keys.add(key)
    app.update(dt)
    app.input.held_keys.discard(key)


def walk_to(app, points):
    for goal in points:
        for axis, (backward, forward) in enumerate((("a", "d"), ("w", "s"))):
            distance = goal[axis] - app.session.position[axis]
            if abs(distance) < .01:
                continue
            direction = forward if distance > 0 else backward
            remaining = abs(distance)
            while remaining > .01:
                segment = min(remaining, 10)
                step(app, direction, segment / 220)
                remaining -= segment
        assert app.session.position == pytest.approx(goal)


def press(app, key=pygame.K_RETURN):
    app.handle_events([pygame.event.Event(pygame.KEYDOWN, key=key),
                       pygame.event.Event(pygame.KEYUP, key=key)])


def survive_attack(app):
    battle = app.stack.top
    assert battle.phase == "dodge"
    battle.invulnerable = battle.dodge_duration + 1
    app.update(battle.dodge_duration)


def perfect_strike(app):
    app.update(.55)
    press(app)
    assert app.stack.top.phase == "result"
    app.update(.85)


def talk_through(app):
    """Read the current dialogue to its end."""
    scene = app.stack.top
    assert scene.dialogue
    while app.stack.top is scene and scene.dialogue:
        press(app)


def win_battle(app, strikes):
    battle = app.stack.top
    if battle.phase == "intro":
        press(app)
    for _ in range(strikes):
        while battle.phase in ("dodge", "shift"):
            press(app) if battle.phase == "shift" else survive_attack(app)
        assert battle.phase == "command"
        press(app)
        assert battle.phase == "aim"
        perfect_strike(app)
    assert battle.phase == "win"
    app.render()
    press(app)


def visible_markers(app):
    scene = app.stack.top
    canvas = app.viewport.canvas
    scene.draw_map(canvas, app.session.position)
    return [(kind, name, hint) for _, kind, name, hint in scene.draw_route_markers(canvas)]


def test_four_regions_round_trip_and_save(app, monkeypatch):
    maps = {
        "fortress_start": map_data(
            spawns=[("from_city", 720, 480)],
            exits=[gate(748, 464, "ruined_city", "from_fortress", "father_talked")]),
        "ruined_city": map_data(
            spawns=[("from_fortress", 300, 300), ("from_dungeon", 300, 300),
                    ("from_palace", 300, 300)],
            exits=[gate(246, 284, "fortress_start", "from_city"),
                   gate(328, 284, "trial_dungeon", "entry"),
                   gate(284, 328, "royal_city", "entry")]),
        "trial_dungeon": map_data(
            spawns=[("entry", 500, 300)],
            exits=[gate(446, 284, "ruined_city", "from_dungeon")]),
        "royal_city": map_data(
            spawns=[("entry", 500, 300)],
            exits=[gate(446, 284, "ruined_city", "from_palace")]),
    }
    monkeypatch.setattr(app.content, "load_map", maps.__getitem__)
    app.new_game()
    session = app.session
    step(app, "d")
    assert session.map_id == "fortress_start"
    step(app, "a")
    session.flags["father_talked"] = True

    for key, expected_map, expected_position in [
        ("d", "ruined_city", [300, 300]),
        ("d", "trial_dungeon", [500, 300]),
        ("a", "ruined_city", [300, 300]),
        ("s", "royal_city", [500, 300]),
        ("a", "ruined_city", [300, 300]),
        ("a", "fortress_start", [720, 480]),
    ]:
        step(app, key)
        if app.stack.top.name == "subtitles":  # shown once, before the first visit to the royal city
            assert expected_map == "royal_city"
            press(app, pygame.K_ESCAPE)
        assert app.session is session
        assert session.map_id == expected_map and session.position == expected_position
        assert not app.input.held_keys
        app.saves.save(1, session)
        restored, _ = app.saves.load(1)
        assert restored.map_id == expected_map and restored.position == expected_position
    assert session.flags["father_talked"]


def test_invalid_arrival_keeps_current_map(app, monkeypatch):
    app.new_game()
    scene, session = app.stack.top, app.session
    initial_position = list(session.position)
    inside_exit = map_data(
        spawns=[("entry", 300, 300)], exits=[gate(284, 284, "fortress_start", "return")])
    monkeypatch.setattr(app.content, "load_map", lambda _: inside_exit)
    with pytest.raises(ValueError, match="落點"):
        app.enter_map("ruined_city", "entry")
    assert app.stack.top is scene
    assert app.session is session
    assert session.map_id == "fortress_start" and session.position == initial_position


def test_adventure_entry_is_one_way_and_reloads(app):
    app.new_game()
    session = app.session
    scene = app.stack.top
    assert (session.player.hp, session.player.max_hp, session.player.attack) == (20, 20, 7)
    scene.draw_map(app.viewport.canvas, session.position)
    father = scene.world.npcs[0]
    _, father_y = scene.screen_position((father["x"], father["y"]))
    assert father_y >= scene.npc_sprites["father"].get_height()

    # The south gate has no marker or transition during the prologue.
    initial_position = list(session.position)
    session.position = [704, 640]
    assert not visible_markers(app)
    step(app, "s")
    assert session.map_id == "fortress_start"
    assert app.toast_time == 0
    session.position = initial_position
    app.stack.top.interact()
    for _ in range(6):
        app.stack.top.interact()
    assert session.flags["father_talked"]

    tutorial = app.stack.top
    assert tutorial.name == "tutorial" and tutorial.phase == "intro"
    before_practice = session.to_dict()
    app.render()
    press(app)
    assert tutorial.phase == "dodge"
    press(app)
    assert tutorial.phase == "dodge"
    step(app, "w", dt=.3)
    app.update(tutorial.dodge_seconds)
    assert tutorial.phase == "fight"
    press(app)
    press(app)
    assert tutorial.phase == "aim"
    app.update(.3)
    press(app)
    assert tutorial.phase == "fight"
    press(app)
    app.update(.55)
    press(app)
    assert tutorial.phase == "item" and tutorial.practice.player.hp == 12
    press(app)
    assert app.stack.top.name == "inventory"
    press(app, pygame.K_DELETE)
    assert app.stack.top.name == "inventory"
    press(app, pygame.K_ESCAPE)
    assert app.stack.top is tutorial and tutorial.phase == "item"
    press(app)
    app.render()
    press(app, pygame.K_u)
    assert app.stack.top is tutorial and tutorial.phase == "finish"
    assert tutorial.practice.player.hp == 20 and not tutorial.practice.inventory
    app.render()
    press(app)
    assert tutorial.phase == "complete" and session.to_dict() == before_practice
    app.render()
    press(app)
    assert app.stack.top.name == "world" and app.stack.top.dialogue
    talk_through(app)
    assert app.stack.top.name == "opening"
    app.render()
    opening = app.stack.top
    for _ in range(3):
        app.update(opening.duration / 3 - .01)
        assert app.stack.top is opening
        app.render()
    app.update(.03)
    subtitles = app.stack.top
    assert subtitles.name == "subtitles" and "opening_seen" not in session.flags
    app.render()
    app.update(subtitles.passages[0][0])
    assert session.flags["opening_seen"]
    assert session.map_id == "ruined_city" and session.position == [432, 464]
    app.saves.save(1, session)
    restored, _ = app.saves.load(1)
    app.load_session(restored)
    assert app.session.map_id == "ruined_city" and app.session.position == [432, 464]
    scene = app.stack.top
    scene.draw_map(app.viewport.canvas, app.session.position)
    assert scene.camera.size == (640, 279)
    for direction, cycle in scene.traveler_walk.items():
        assert all(frame.get_size() == (119, 189) for frame in (cycle.idle, *cycle.frames))
        if direction in ("left", "right"):
            assert len(cycle.frames) == 6 and cycle.frames[0] is cycle.idle
            assert cycle.frame_seconds == .2
    for position in ((1384, 1056), (472, 944), (1984, 904), (2144, 536), (2480, 688)):
        assert scene.world.walkable(position)  # shop front, stairs, and end flag
    for position in ((1408, 896), (2136, 336), (1176, 176), (0, 0)):
        assert not scene.world.walkable(position)  # stall, rocks, wall, and map edge
    app.update(0)
    talk_through(app)
    app.session.position = [432, 464]
    assert all(gate.target_map != "fortress_start" for gate in scene.world.exits)
    step(app, "a")
    step(app, "w")
    assert app.session.map_id == "ruined_city" and app.session.position == [388, 420]
    assert app.session.flags["father_talked"]


@pytest.mark.parametrize(("key", "facing", "sprint", "ticks", "contacts"), [
    ("d", "right", False, 90, [1, 4]),
    ("a", "left", True, 60, [1, 4]),
    ("w", "up", False, 50, [0, 2, 0]),
    ("s", "down", True, 34, [0, 2, 0]),
])
def test_footsteps_follow_the_walk_frames(app, monkeypatch, key, facing, sprint, ticks, contacts):
    app.new_game()
    app.session.position = [620, 480]
    scene = app.stack.top
    cycle = scene.traveler_walk[facing]
    footsteps = []

    def record_step(sound):
        assert sound == "grass"
        assert scene.facing == facing and scene.walking
        footsteps.append(cycle.frame_number(scene.walk_elapsed) % len(cycle.frames))

    monkeypatch.setattr(app.audio, "play", record_step)
    if sprint:
        app.input.held_keys.add("left shift")
    for _ in range(ticks):
        step(app, key, dt=.01)
    app.input.clear()
    app.update(.5)
    assert footsteps == contacts
    assert not scene.walking and scene.walk_elapsed == 0


def test_market_trades_confirm_once_and_purchases_work_in_battle(app, monkeypatch):
    app.new_game()
    app.enter_map("ruined_city", "from_fortress")
    session = app.session
    session.player.gold = 40
    session.position = [1408, 1098]
    press(app, pygame.K_e)
    assert app.stack.top.name == "world"
    step(app, "w", dt=.1)
    press(app, pygame.K_e)
    shop = app.stack.top
    assert shop.name == "shop"
    app.render()

    press(app, pygame.K_DOWN)
    press(app, pygame.K_RIGHT)
    press(app)
    assert app.stack.top.name == "confirm"
    assert session.player.gold == 40 and MEDIUM_POTION not in session.inventory
    press(app)
    assert app.stack.top is shop
    press(app)
    press(app, pygame.K_RIGHT)
    press(app)
    assert session.inventory[MEDIUM_POTION] == 2 and session.player.gold == 4

    press(app, pygame.K_TAB)
    press(app, pygame.K_DOWN)
    row = list(shop.visible_offers())[1][1]
    monkeypatch.setattr(app.viewport, "point", lambda pos: pos)
    pointer = pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=row.center, button=1)
    app.handle_events([pointer])
    assert app.stack.top is shop
    app.handle_events([pointer])
    assert app.stack.top.name == "confirm"
    press(app, pygame.K_RIGHT)
    press(app)
    assert session.inventory[MEDIUM_POTION] == 1 and session.player.gold == 13
    press(app, pygame.K_ESCAPE)
    app.saves.save(1, session)
    restored, _ = app.saves.load(1)
    assert restored.inventory[MEDIUM_POTION] == 1 and restored.player.gold == 13

    session.player.hp = 5
    battle = BattleScene(app, "royal_hammer")
    app.stack.push(battle)
    press(app, pygame.K_LEFT)
    press(app)
    press(app, pygame.K_RIGHT)
    press(app)
    assert battle.phase == "dodge"
    assert session.player.hp == 20 and MEDIUM_POTION not in session.inventory


def test_purchased_equipment_and_combat_effects(app, monkeypatch):
    app.new_game()
    session = app.session
    session.inventory.update(dict.fromkeys(("hunter_bow", "double_axe", "iron_helmet", "feather_cape",
                                            "guardian_charm", "lucky_ring", "northern_token", IRON_POTION), 1))
    bag = InventoryScene(app)
    app.stack.push(bag)
    for item in ("hunter_bow", "iron_helmet", "feather_cape", "guardian_charm", "lucky_ring", "northern_token"):
        bag.selection = bag.items.index(item)
        bag.use()
    with pytest.raises(ValueError, match="卸下"):
        trade(session, Offer("hunter_bow", 60, 30), 1, buying=False)
    app.stack.pop()
    x = session.position[0]
    step(app, "d", .1)
    assert session.position[0] == pytest.approx(x + 20.9)

    battle = BattleScene(app, "king")
    app.stack.push(battle)
    assert battle.timing_window == pytest.approx(.15)
    assert battle.strong_zone == pytest.approx(.13)
    assert battle.hit_radius == pytest.approx(19.8)
    battle.phase = "aim"
    battle.elapsed = 1.1 * .6
    battle.strike()
    assert battle.result[0] == "強力命中"
    assert battle.opponent.hp - battle.enemy_hp == 11
    battle.phase = "item"
    battle.choice = battle.item_options().index(IRON_POTION)
    battle.use_battle_item()
    assert battle.ironwall and IRON_POTION not in session.inventory
    assert battle.heart_speed == pytest.approx(395 * .95)
    monkeypatch.setattr(battle.attack, "hit", lambda shrink: shrink == pytest.approx(2.2))
    battle.update_dodge(.01)
    assert session.player.hp == 20 and not battle.ward_available
    assert battle.invulnerable == pytest.approx(1.52)
    battle.update_dodge(1.53)
    assert session.player.hp == 19
    battle.start_dodge("")
    assert battle.ward_available
    app.stack.pop()

    bag.selection = bag.items.index("double_axe")
    bag.use()
    battle = BattleScene(app, "ruins_archer")
    assert battle.timing_window == pytest.approx(.075)
    assert battle.attack_bonus == 10
    app.stack.push(battle)
    battle.finish()
    assert session.player.gold == 13
    app.saves.save(1, session)
    saved, _ = app.saves.load(1)
    assert saved.equipment == session.equipment


def test_flower_and_reset_book_work_from_their_menus(app):
    app.new_game()
    session = app.session
    session.inventory.update({FLOWER: 1, RESET_BOOK: 1})
    battle = BattleScene(app, "ruins_archer")
    app.stack.push(battle)
    battle.phase = "act"
    battle.choice = battle.action_options().index("安撫之花")
    press(app)
    assert battle.phase == "act" and battle.persuasion == 1 and FLOWER not in session.inventory
    press(app)
    assert battle.phase == "win" and session.player.gold == 11
    app.render()
    press(app)
    assert app.stack.top.name == "world"
    session.skills.extend(("arcane_lessons", "arcane_lessons", "light_step"))
    session.player.skill_points = 2
    bag = InventoryScene(app)
    app.stack.push(bag)
    bag.selection = bag.items.index(RESET_BOOK)
    press(app)
    assert app.stack.top.name == "confirm" and len(session.skills) == 3
    press(app, pygame.K_RIGHT)
    press(app)
    assert session.skills == [] and session.player.skill_points == 5 and RESET_BOOK not in session.inventory
    assert BattleScene(app, "king").speed_factor == 1


def test_active_talents_take_effect_from_the_combat_menu(app):
    app.new_game()
    session = app.session
    session.skills = ["armor_break", "blade_polish", "precision", "resolve", "vitality",
                      "ember_wrath", "spreading_fire", "mana_spring", "arcane_lessons"]
    session.player.hp = 10
    battle = BattleScene(app, "king")
    app.stack.push(battle)
    press(app)
    survive_attack(app)
    press(app, pygame.K_k)
    assert battle.phase == "skill"
    app.render()
    press(app, pygame.K_RIGHT)
    press(app)
    assert session.player.hp == 16 and battle.skill_uses["resolve"] == 0
    survive_attack(app)
    press(app, pygame.K_k)
    press(app)
    assert battle.phase == "aim" and battle.power_strike
    perfect_strike(app)
    assert battle.opponent.hp - battle.enemy_hp == 16 and battle.armor_break_until == 4
    survive_attack(app)
    press(app, pygame.K_k)
    press(app, pygame.K_RIGHT)
    press(app, pygame.K_RIGHT)
    press(app)
    assert battle.opponent.hp - battle.enemy_hp == 23 and battle.skill_uses["ember_wrath"] == 1
    survive_attack(app)
    assert battle.opponent.hp - battle.enemy_hp == 25


def test_each_enemy_move_is_drawn_and_gives_time_to_react(app):
    app.new_game()
    for enemy, moves in (*ATTACKS.items(), ("king", KING_SECOND_STAGE)):
        battle = BattleScene(app, enemy)
        app.stack.push(battle)
        for move in moves:
            battle.start_dodge("測試", move=move)
            attack = battle.attack
            width, height = attack.size
            hit_times = []
            while attack.time < attack.duration - .1:
                attack.advance(.05, (0, 0))
                assert 0 < attack.heart.x < width and 0 < attack.heart.y < height
                if hit := attack.hit():
                    hit_times.append(attack.time)
                    attack.absorb(hit)
                if round(attack.time * 20) % 8 == 0:
                    battle.draw_attack(app.viewport.canvas)
            assert not hit_times or min(hit_times) >= .7, move.name
        app.stack.pop()


@pytest.mark.parametrize(("move", "first_hit"), (
    # Measured from the team's Figma prototypes with an idle heart.
    (SpearThrust, .75), (SpearCombo, .75), (SpearRain, 1.48), (ArrowRing, 1.98), (ArrowSpread, 2.02),
    (ArrowHoming, 1.95), (SwordSweep, 2.0), (SwordCross, 1.73), (SwordSpin, .95), (CaptainShield, 2.32),
    (CaptainLunge, 1.92), (GuardianCross, 2.32), (GuardianWeb, 3.47), (GuardianSpiral, 2.98), (KingSweep, 1.78),
    (KingRockfall, 2.42), (KingThrust, 1.43), (KingWaves, 1.77), (KingHook, 2.42), (KingWiden, 2.42),
))
def test_moves_keep_the_prototype_timing(move, first_hit):
    attack = move()
    while not attack.hit():
        attack.advance(1 / 60)
        assert attack.time < attack.duration
    assert attack.time == pytest.approx(first_hit, abs=.04)


def test_enemy_opening_follows_the_prototypes(app):
    app.new_game()
    for enemy, phase in (("ruins_scout", "dodge"), ("ruins_archer", "intro"), ("trial_guardian", "intro"),
                         ("king", "intro"), ("ruins_swordsman", "command"), ("royal_hammer", "command"),
                         ("captain", "command")):
        battle = BattleScene(app, enemy)
        app.stack.push(battle)
        assert (battle.phase, battle.round) == (phase, 1)
        app.render()
        app.stack.pop()


def test_fight_accepts_mouse_and_space_but_ignores_a_double_tap(app, monkeypatch):
    app.new_game()
    monkeypatch.setattr(app.viewport, "point", lambda pos: pos)
    click = pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=BattleScene.commands[0].center, button=1)
    for finish in (click, pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE)):
        battle = BattleScene(app, "captain")
        app.stack.push(battle)
        app.handle_events([click, click])
        assert battle.phase == "aim"
        app.update(.55)
        app.handle_events([finish])
        assert battle.phase == "result" and battle.result[:2] == ("完美命中", 10)
        app.render()
        app.stack.pop()


def test_missing_the_power_bar_deals_no_damage_and_passes_the_turn(app):
    app.new_game()
    battle = BattleScene(app, "captain")
    app.stack.push(battle)
    press(app)
    app.update(4.4)
    assert battle.result[:2] == ("時機已過", 0) and battle.enemy_hp == 80
    app.update(.85)
    assert battle.phase == "dodge"


def test_boss_menus_only_offer_usable_actions(app):
    app.new_game()
    app.session.inventory.clear()
    battle = BattleScene(app, "trial_guardian")
    app.stack.push(battle)
    press(app)
    survive_attack(app)
    assert "逃跑" not in battle.action_options()
    press(app, pygame.K_RIGHT)
    press(app)
    press(app)
    assert battle.phase == "act" and "裂網" in battle.notice
    press(app, pygame.K_ESCAPE)
    press(app, pygame.K_RIGHT)
    press(app)
    assert battle.option_labels() == ("返回",) and "沒有" in battle.notice
    app.render()
    press(app)
    assert battle.phase == "command"


def test_king_changes_form_and_moves_at_low_health(app):
    app.new_game()
    battle = BattleScene(app, "king")
    app.stack.push(battle)
    press(app)
    assert type(battle.attack) is ATTACKS["king"][0]
    survive_attack(app)
    battle.hurt_enemy(63)
    assert battle.stage == 1
    battle.hurt_enemy(1)
    assert battle.stage == 2 and battle.enemy_hp == 86
    for move in (*KING_SECOND_STAGE, KING_SECOND_STAGE[0]):
        battle.start_dodge()
        while battle.phase == "shift":
            app.render()
            press(app)
        assert type(battle.attack) is move
        app.render()


def test_heart_follows_a_dragged_pointer_until_a_key_is_used(app, monkeypatch):
    app.new_game()
    monkeypatch.setattr(app.viewport, "point", lambda pos: pos)
    battle = BattleScene(app, "ruins_archer")
    app.stack.push(battle)
    press(app)
    battle.invulnerable = 99
    corner = battle.arena().move(100, 80).topleft
    app.handle_events([pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=battle.arena().center, button=1),
                       pygame.event.Event(pygame.MOUSEMOTION, pos=corner, rel=(0, 0), buttons=(1, 0, 0))])
    app.update(2)
    assert tuple(battle.attack.heart) == pytest.approx((100, 80))
    step(app, "d", .1)
    assert battle.goal is None and tuple(battle.attack.heart) == pytest.approx((139.5, 80))
    app.handle_events([pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=battle.pause_button.center, button=1)])
    assert app.stack.top.name == "pause"


def test_confirmed_end_discards_the_world_scene(app):
    app.new_game()
    press(app, pygame.K_ESCAPE)
    press(app, pygame.K_UP)
    press(app)
    assert app.stack.top.name == "confirm"
    press(app, pygame.K_ESCAPE)
    assert app.stack.top.name == "pause"
    press(app)
    press(app, pygame.K_RIGHT)
    press(app)
    assert [scene.name for scene in app.stack.scenes] == ["game_over"]
    press(app, pygame.K_ESCAPE)
    assert app.stack.top.name == "confirm"
    press(app, pygame.K_RIGHT)
    press(app)
    assert app.stack.top.name == "menu" and app.session is None


def test_roaming_encounters_respect_area_overlays_and_saved_cooldown(app, monkeypatch):
    enemies = iter(("ruins_scout", "royal_hammer", "ruins_archer", "ruins_swordsman"))
    rolls = iter((.40, .39, .01, .01, .01))

    def choose_enemy(pool):
        enemy = next(enemies)
        assert len(pool) == 3 and enemy in pool
        assert ("ruins_scout" if app.session.map_id == "royal_city" else "royal_hammer") not in pool
        return enemy

    monkeypatch.setattr("scenes.world.choice", choose_enemy)
    monkeypatch.setattr("scenes.battle.randint", lambda low, high: low)
    monkeypatch.setattr("systems.encounters.random", lambda: next(rolls))

    app.new_game()
    session = app.session
    session.player.attack = 20
    step(app, "d", dt=.1)
    assert app.stack.top.name == "world" and session.encounter_step_progress == 0
    app.enter_map("trial_dungeon", "entry")
    step(app, "w", dt=.1)
    assert app.stack.top.name == "world" and session.encounter_step_progress == 0
    app.enter_map("ruined_city", "from_fortress")
    session.position = [2136, 397]
    step(app, "w")
    assert session.position == [2136, 397] and session.encounter_step_progress == 0
    session.position = [432, 464]
    for key, name in ((pygame.K_i, "inventory"), (pygame.K_t, "talents")):
        press(app, key)
        step(app, "d", dt=20)
        assert app.stack.top.name == name and session.encounter_step_progress == 0
        press(app, pygame.K_ESCAPE)
    app.update(20)
    assert app.stack.top.name == "world" and session.encounter_step_progress == 0

    step(app, "d", dt=.1)
    assert session.encounter_step_progress == 22 and app.stack.top.name == "world"
    step(app, "a", dt=.05)
    assert session.encounter_step_progress == 1 and app.stack.top.name == "world"
    step(app, "d", dt=.15)
    battle = app.stack.top
    assert battle.enemy == "ruins_scout"
    assert battle.phase == "dodge" and battle.round == 1
    assert (battle.enemy_level, battle.enemy_hp, battle.opponent.damage) == (1, 20, 3)
    hp_before = session.player.hp
    for _ in range(24):
        app.update(.05)
    assert battle.phase == "dodge" and session.player.hp < hp_before
    app.render()
    survive_attack(app)
    assert battle.phase == "command" and battle.round == 1
    win_battle(app, 1)
    assert session.encounter_cooldown == 8 and session.encounter_step_progress == 0
    assert not session.boss_results and session.player.exp == session.player.gold == 8
    assert session.player.skill_points == 0
    press(app, pygame.K_i)
    app.update(20)
    assert session.encounter_cooldown == 8
    press(app, pygame.K_ESCAPE)
    app.update(7.75)
    assert session.encounter_cooldown == .25
    app.saves.save(1, session)
    session, _ = app.saves.load(1)
    app.load_session(session)
    app.enter_map("royal_city", "entry")
    step(app, "w", dt=.125)
    assert session.encounter_cooldown == .125 and app.stack.top.name == "world"

    for enemy in ("royal_hammer", "ruins_archer", "ruins_swordsman"):
        app.update(session.encounter_cooldown)
        for i in range(2):
            step(app, "s" if i % 2 == 0 else "w", dt=.1)
        assert app.stack.top.enemy == enemy
        app.render()
        win_battle(app, 1)
        assert app.stack.top.name == "world" and session.encounter_cooldown == 8


def test_roaming_enemy_level_ranges_and_fixed_boss_stats(app, monkeypatch):
    app.new_game()
    rolls = iter(((1, 3, 1), (1, 3, 3), (3, 6, 3), (3, 6, 6)))

    def roll_level(low, high):
        expected_low, expected_high, level = next(rolls)
        assert (low, high) == (expected_low, expected_high)
        return level

    monkeypatch.setattr("scenes.battle.randint", roll_level)
    for player_level, enemy, level, hp, attack in (
        (1, "ruins_archer", 1, 20, 3),
        (1, "ruins_scout", 3, 40, 7),
        (4, "ruins_swordsman", 3, 40, 7),
        (4, "royal_hammer", 6, 70, 13),
    ):
        app.session.player.level = player_level
        battle = BattleScene(app, enemy)
        assert (battle.enemy_level, battle.enemy_hp, battle.opponent.damage) == (level, hp, attack)

    for enemy, hp, attack in (("captain", 80, 5), ("trial_guardian", 120, 7), ("king", 150, 8)):
        battle = BattleScene(app, enemy)
        assert (battle.enemy_level, battle.enemy_hp, battle.opponent.damage) == (None, hp, attack)


def test_old_saved_player_gains_five_hp_on_next_level(app, monkeypatch):
    monkeypatch.setattr("scenes.battle.randint", lambda low, high: low)
    app.new_game()
    player = app.session.player
    player.hp, player.max_hp, player.attack, player.exp = 28, 40, 8, 39
    app.saves.save(1, app.session)
    saved, _ = app.saves.load(1)
    app.load_session(saved)
    assert (saved.player.hp, saved.player.max_hp, saved.player.attack) == (28, 40, 8)
    app.stack.push(BattleScene(app, "ruins_archer"))
    win_battle(app, 2)
    assert (saved.player.level, saved.player.hp, saved.player.max_hp, saved.player.attack) == (2, 33, 45, 8)
    app.saves.save(1, saved)
    reloaded, _ = app.saves.load(1)
    assert (reloaded.player.level, reloaded.player.hp, reloaded.player.max_hp) == (2, 33, 45)


def test_dungeon_relic_opens_the_royal_city_route_after_reload(app):
    app.new_game()
    app.enter_map("ruined_city", "from_fortress")
    session = app.session
    city = app.stack.top
    rock = (2136, 336)
    blocked_art = city.map_art.get_at(rock)
    assert not city.world.walkable(rock)
    session.position = [2136, 397]
    assert not any(kind == "portal" for kind, _, _ in visible_markers(app))
    step(app, "w")
    assert session.position == [2136, 397]

    session.position = [2480, 735]
    assert not any(kind == "encounter" for kind, _, _ in visible_markers(app))
    session.flags["captain_met"] = True
    assert ("encounter", "地牢守衛・隊長", "E / Enter 挑戰") in visible_markers(app)
    assert city.npc_sprites["captain"] is not None
    step(app, "w")
    assert app.stack.top.name == "battle" and app.stack.top.enemy == "captain"
    app.render()
    win_battle(app, 8)
    assert session.boss_results["captain"] == "defeated"
    talk_through(app)
    assert session.map_id == "ruined_city" and session.inventory["captain_token"] == 1
    session.position = [2480, 735]
    step(app, "w")
    assert session.map_id == "trial_dungeon" and session.position == [1104, 1508]
    for _ in range(15):
        step(app, "w")
    assert session.position == [1104, 848]
    press(app, pygame.K_e)
    assert app.stack.top.name == "world" and "試煉" in app.toast_message
    for _ in range(6):
        step(app, "s")
    press(app, pygame.K_e)
    assert app.stack.top.name == "battle" and app.stack.top.enemy == "trial_guardian"
    app.render()
    win_battle(app, 12)
    assert session.boss_results["trial_guardian"] == "defeated"
    assert session.map_id == "trial_dungeon"
    for _ in range(6):
        step(app, "w")
    assert ("pickup", "弒王之刃", "E / Enter 解謎") in visible_markers(app)
    press(app, pygame.K_e)
    talk_through(app)
    assert app.stack.top.name == "puzzle"
    app.render()
    press(app, pygame.K_ESCAPE)
    assert app.stack.top.name == "world" and "relic_obtained" not in session.flags
    press(app, pygame.K_e)
    app.stack.top.symbols = type(app.stack.top).symbols  # a known layout for the key presses below
    press(app)
    for _ in range(3):
        press(app, pygame.K_RIGHT)
        press(app)
        assert app.stack.top.selected == {0}
        assert "不同" in app.stack.top.notice
    press(app, pygame.K_r)
    assert not app.stack.top.selected
    press(app, pygame.K_RIGHT)  # Wrap back to the upper-left cell.
    press(app)
    for _ in range(3):
        press(app, pygame.K_RIGHT)
        press(app, pygame.K_DOWN)
        press(app)
    assert session.flags["relic_obtained"]
    assert "封印解除" in app.toast_message
    assert not any(kind == "pickup" for kind, _, _ in visible_markers(app))

    app.saves.save(1, session)
    restored, _ = app.saves.load(1)
    app.load_session(restored)
    press(app, pygame.K_i)
    bag = app.stack.top
    bag.select_tab(4)
    assert bag.name == "inventory" and len(bag.items) == 2
    for _ in bag.items:
        app.render()
        press(app, pygame.K_DELETE)
        assert bag is app.stack.top and len(bag.items) == 2
        press(app, pygame.K_DOWN)
    press(app, pygame.K_ESCAPE)
    for _ in range(16):
        step(app, "s")
    assert app.stack.top.name == "subtitles"
    app.render()
    press(app, pygame.K_ESCAPE)
    assert restored.map_id == "ruined_city" and restored.position == [2480, 754]
    assert restored.boss_results["captain"] == "defeated"
    city = app.stack.top
    assert city.world.walkable(rock)
    assert city.map_art.get_at(rock) != blocked_art

    restored.position = [2136, 397]
    assert ("portal", "前往皇城", "走入光圈") in visible_markers(app)
    step(app, "w")
    assert app.stack.top.name == "subtitles"
    press(app, pygame.K_ESCAPE)
    assert restored.map_id == "royal_city" and restored.position == [1730, 1030]
    assert app.stack.top.map_art.get_size() == (2240, 1536)
    step(app, "w")
    assert restored.map_id == "royal_city" and restored.position == [1730, 986]
    for _ in range(3):
        step(app, "s", .16)
    assert restored.map_id == "ruined_city" and restored.position == [2160, 418]


def test_king_victory_is_terminal_and_old_completed_saves_show_the_ending(app):
    app.new_game()
    session = app.session
    session.flags["relic_obtained"] = True
    app.enter_map("royal_city", "entry")
    walk_to(app, [(1660, 1030), (1660, 950), (1420, 950), (1420, 780), (1130, 780), (1130, 560)])
    press(app, pygame.K_e)
    assert app.stack.top.name == "world" and "封印" in app.toast_message
    walk_to(app, [(1130, 780)])
    press(app, pygame.K_e)
    assert app.stack.top.name == "puzzle" and app.stack.top.royal
    app.render()
    press(app)
    assert "順序錯了" in app.stack.top.notice
    for key in (pygame.K_DOWN, pygame.K_RETURN, pygame.K_UP, pygame.K_RIGHT, pygame.K_RETURN,
                pygame.K_DOWN, pygame.K_RETURN, pygame.K_LEFT, pygame.K_UP, pygame.K_RETURN):
        press(app, key)
    assert session.flags["royal_seal_opened"]
    walk_to(app, [(1130, 560)])
    press(app, pygame.K_e)
    talk_through(app)
    assert app.stack.top.name == "battle" and app.stack.top.enemy == "king"
    app.render()
    win_battle(app, 4)
    assert [scene.name for scene in app.stack.scenes] == ["ending"]
    for _ in range(3):
        app.render()
        app.update(3.7)
    assert app.stack.top.name == "victory"
    assert session.boss_results["king"] == "defeated"
    assert (session.player.exp, session.player.gold, session.player.skill_points) == (80, 80, 3)
    assert (session.player.level, session.player.hp, session.player.max_hp, session.player.attack) == (3, 30, 30, 7)
    app.render()
    assert [scene.name for scene in app.stack.scenes] == ["victory"]
    step(app, "w")
    assert session.position == pytest.approx([1130, 560])
    press(app, pygame.K_DOWN)
    press(app)
    assert app.stack.top.name == "credits"
    press(app, pygame.K_ESCAPE)
    assert app.stack.top.name == "victory"
    press(app, pygame.K_ESCAPE)
    assert app.stack.top.name == "confirm"
    press(app, pygame.K_ESCAPE)
    assert app.stack.top.name == "victory"
    old_save = session.to_dict()
    old_save["world"] = {"mapId": "royal_city", "position": [523, 353]}
    restored = type(session).from_dict(old_save)
    app.load_session(restored)
    assert app.stack.top.name == "victory" and restored.boss_results["king"] == "defeated"
    press(app)
    assert app.stack.top.name == "menu" and app.session is None


def test_royal_city_old_entrance_save_has_an_open_route_into_town(app):
    app.new_game()
    session = app.session
    session.map_id = "royal_city"
    session.position = [524, 681]
    session.flags["relic_obtained"] = True
    app.saves.save(1, session)
    restored, _ = app.saves.load(1)
    app.load_session(restored)

    assert restored.position == [1730, 1030] and restored.map_layout_version == 1
    walk_to(app, [(1660, 1030), (1660, 950)])
    assert restored.map_id == "royal_city"
    app.saves.save(1, restored)
    current_save, _ = app.saves.load(1)
    app.load_session(current_save)
    assert current_save.position == pytest.approx([1660, 950])


@pytest.mark.parametrize("old_position", ([1280, 1392], [944, 280]))
def test_adventure_load_moves_old_blocked_position_to_entrance(app, old_position):
    app.new_game()
    app.enter_map("ruined_city", "from_fortress")
    session = app.session
    session.position = old_position
    session.player.gold = 25
    session.flags["father_talked"] = True
    assert not app.stack.top.world.walkable(session.position)
    app.saves.save(1, session)

    restored, _ = app.saves.load(1)
    app.load_session(restored)
    assert app.session.position == [432, 464]
    assert app.session.map_id == "ruined_city"
    assert app.session.player.gold == 25
    assert app.session.flags["father_talked"]


def test_map_art_and_two_sprites_load_in_scene(app, monkeypatch, tmp_path):
    world_assets = tmp_path / "world"
    world_assets.mkdir()
    art = pygame.Surface((192, 96))
    art.fill("#563929")
    art.fill("#b7a884", (96, 0, 96, 96))
    pygame.image.save(art, world_assets / "test_map.png")
    for filename in ("player.png", "father.png"):
        sprite = pygame.Surface((16, 32), pygame.SRCALPHA)
        pygame.draw.rect(sprite, "white", (4, 6, 8, 20))
        pygame.image.save(sprite, world_assets / filename)
    data = map_data(art="test_map")
    data["layers"].append({"name": "NPCs", "objects": [
        {"name": "父親", "x": 768, "y": 384, "properties": [{"name": "sprite", "value": "father"}]},
    ]})
    monkeypatch.setattr(app.content, "load_map", lambda _: data)
    monkeypatch.setattr(app.paint, "assets", Path(tmp_path))
    app.new_game()
    scene = app.stack.top
    assert scene.map_art.get_size() == scene.world.pixel_size
    assert scene.traveler_sprite.get_height() == 189
    assert scene.npc_sprites["father"].get_height() == 195

    canvas = app.viewport.canvas
    npc = (768, 384)
    traveler_center_y = 480 - scene.traveler_height / 2
    scene.draw_map(canvas, (720, 480))
    assert scene.screen_position((720, traveler_center_y)) == scene.art_area.center
    assert canvas.get_at(scene.art_area.center) == pygame.Color("#563929")
    npc_before = scene.screen_position(npc)
    scene.draw_map(canvas, (900, 480))
    assert scene.screen_position((900, traveler_center_y)) == scene.art_area.center
    assert canvas.get_at(scene.art_area.center) == pygame.Color("#b7a884")
    assert scene.screen_position(npc) == (npc_before[0] - 540, npc_before[1])

    scene.draw_map(canvas, (20, 20))
    assert scene.camera.topleft == (0, 0)
    scene.draw_map(canvas, (1520, 720))
    assert scene.camera.bottomright == scene.world.pixel_size
