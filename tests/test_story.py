import pygame
import pytest

from core.app import App
from domain.items import CAPTAIN_TOKEN, FATHER_TOKEN, change_equipment, receive
from domain.session import GameSession
from scenes.battle import BattleScene
from scenes.story import PuzzleScene
from systems import story


@pytest.fixture
def app(monkeypatch, tmp_path):
    monkeypatch.setenv("KR_SAVE_DIR", str(tmp_path))
    monkeypatch.setattr("systems.encounters.random", lambda: 1.0)
    app = App()
    app.new_game()
    yield app
    pygame.quit()


def press(app, key=pygame.K_RETURN):
    app.handle_events([pygame.event.Event(pygame.KEYDOWN, key=key), pygame.event.Event(pygame.KEYUP, key=key)])


def walk(app, key, seconds):
    app.input.held_keys.add(key)
    for _ in range(round(seconds / .02)):
        app.update(.02)
    app.input.held_keys.discard(key)


def talk_through(app):
    scene = app.stack.top
    assert scene.dialogue
    speakers = []
    while app.stack.top is scene and scene.dialogue:
        speakers.append(scene.dialogue.current["speaker"])
        app.render()
        press(app)
    return speakers


def start_adventure(app, *flags):
    app.session.flags.update({"father_talked": True, "opening_seen": True, "story_started": True},
                             **{flag: True for flag in flags})
    app.enter_map("ruined_city", "from_fortress")
    return app.stack.top


def test_father_gives_his_token_before_the_escape(app):
    world = app.stack.top
    world.start_prologue()
    press(app, pygame.K_ESCAPE)
    assert world.dialogue
    talk_through(app)
    player = app.session.player
    assert app.stack.top.name == "opening"
    assert app.session.equipment["token"] == FATHER_TOKEN and (player.hp, player.max_hp) == (25, 25)
    app.saves.save(1, app.session)
    restored, _ = app.saves.load(1)
    assert restored.player.max_hp == 25 and restored.equipment["token"] == FATHER_TOKEN


def test_adventure_steps_run_in_order_up_to_the_captain(app):
    world = start_adventure(app)
    app.update(.02)
    assert set(talk_through(app)) == {"同伴"} and app.session.flags["companion_met"]
    app.render()

    # The right-hand road stays closed until the note is read.
    app.session.position = [772, 694]
    walk(app, "d", .3)
    assert app.session.position[0] <= story.NOTE.high and app.toast_message == story.NOTE.warning
    app.session.position = [470, 1110]
    press(app, pygame.K_e)
    assert set(talk_through(app)) == {"字條"}

    app.session.position = [1080, 694]
    app.update(.02)
    assert set(talk_through(app)) == {"同伴"}
    app.session.position = [1066, 694]
    walk(app, "a", .3)
    assert app.session.position[0] >= story.CELLAR.low and app.toast_message == story.CELLAR.warning

    app.session.position = [2230, 744]
    app.update(.02)
    assert {"同伴", "隊長"} <= set(talk_through(app))
    assert app.stack.top.name == "battle" and app.stack.top.enemy == "captain"
    assert app.session.flags["captain_met"]

    # Leaving the fight keeps him at the cellar, ready for another try.
    app.stack.top.leave()
    assert app.stack.top is world and world.story_step is None
    app.render()
    app.session.position = [2400, 744]
    press(app, pygame.K_e)
    battle = app.stack.top
    assert battle.enemy == "captain"
    battle.win_now()
    press(app)
    assert app.stack.top is world and set(talk_through(app)) == {"同伴"}
    assert app.session.inventory[CAPTAIN_TOKEN] == app.session.inventory["companion_token"] == 1
    assert app.session.boss_results["captain"] == "defeated" and app.session.map_id == "ruined_city"


@pytest.mark.parametrize("flags", [(), ("companion_met",), ("companion_met", "note_read"),
                                   ("companion_met", "note_read", "companion_warned"), story.STEP_FLAGS])
def test_every_step_survives_a_reload(app, flags):
    start_adventure(app, *flags)
    step = story.current_step(app.session)
    app.saves.save(1, app.session)
    restored, _ = app.saves.load(1)
    app.load_session(restored)
    assert story.current_step(app.session) is step
    app.render()


@pytest.mark.parametrize("carried", [True, False])
def test_captain_only_recognizes_a_token_the_traveler_carries(app, carried):
    if carried:
        receive(app.session, FATHER_TOKEN)
    world = start_adventure(app, *story.STEP_FLAGS[:3])
    app.session.position = [2230, 744]
    app.update(.02)
    assert any("20 年前" in line["text"] for line in world.dialogue.lines) is carried
    talk_through(app)
    assert app.stack.top.name == "battle"


def test_older_saves_join_at_the_cellar_without_blocked_roads(app):
    session = app.session
    session.flags.update(father_talked=True, opening_seen=True)
    app.enter_map("ruined_city", "from_fortress")
    app.update(.02)
    assert not app.stack.top.dialogue
    assert story.current_step(session) is story.OLD_SAVE_CELLAR
    assert not story.leaves_step(story.OLD_SAVE_CELLAR, (1070, 700), (1050, 700))
    for done in ({"boss_results": {"captain": "spared"}}, {"flags": {"relic_obtained": True}}):
        assert story.current_step(GameSession(**done)) is None


def test_fort_and_city_stay_dark_until_the_blade_is_found(app):
    dark = start_adventure(app, *story.STEP_FLAGS).map_art.get_at((1185, 700))
    app.session.flags["relic_obtained"] = True
    app.enter_map("ruined_city", "from_fortress")
    assert sum(app.stack.top.map_art.get_at((1185, 700))[:3]) > sum(dark[:3])


def test_captain_cannot_be_spared_but_can_be_left(app):
    battle = BattleScene(app, "captain")
    app.stack.push(battle)
    assert "逃跑" in battle.action_options()
    for _ in range(3):
        battle.phase = "act"
        battle.choice = battle.action_options().index("交涉")
        press(app)
        assert battle.phase != "win"
    battle.phase = "act"
    battle.choice = battle.action_options().index("逃跑")
    press(app)
    assert app.stack.top.name == "world" and "captain" not in app.session.boss_results


def test_swapping_tokens_cannot_heal(app):
    session = app.session
    receive(session, FATHER_TOKEN)
    receive(session, CAPTAIN_TOKEN)
    session.player.hp = 10
    for _ in range(3):
        change_equipment(session, "token", FATHER_TOKEN)
        assert session.player.max_hp == 25
        change_equipment(session, "token", CAPTAIN_TOKEN)
        assert session.player.max_hp == 20
    assert session.player.hp <= 10


def test_king_speaks_before_his_second_form(app):
    battle = BattleScene(app, "king")
    app.stack.push(battle)
    battle.start_dodge()
    battle.hurt_enemy(64)
    battle.end_dodge()
    pages = []
    while battle.phase == "shift":
        app.render()
        pages.append(battle.lines)
        app.update(1)
        press(app)
    assert len(pages) == 3 and battle.phase == "command" and battle.stage == 2


def test_king_dialogue_is_not_repeated_on_a_second_try(app):
    app.session.flags.update(relic_obtained=True, royal_seal_opened=True)
    app.enter_map("royal_city", "entry")
    app.session.position = [1130, 560]
    press(app, pygame.K_e)
    talk_through(app)
    assert app.stack.top.name == "battle"
    app.stack.pop()
    press(app, pygame.K_e)
    assert app.stack.top.name == "battle"


def test_dungeon_totems_are_shuffled_and_always_solvable(app):
    layouts = set()
    for _ in range(20):
        solved = []
        puzzle = PuzzleScene(app, lambda: solved.append(True))
        app.stack.push(puzzle)
        layouts.add(puzzle.symbols)
        assert all(puzzle.symbols.count(symbol) == 4 for symbol in "◆▲●■")
        layout = puzzle.symbols
        puzzle.select()
        press(app, pygame.K_r)
        assert puzzle.symbols == layout and not puzzle.selected
        for index in [i for i, symbol in enumerate(layout) if symbol == layout[5]]:
            puzzle.cursor = index
            puzzle.select()
        assert solved
        app.stack.pop()
    assert len(layouts) > 1
    assert PuzzleScene(app, lambda: None, royal=True).symbols == PuzzleScene.symbols
