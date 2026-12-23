from pathlib import Path
import math
import pygame
import pytest
from core.app import App
from domain.session import GameSession
from scenes.battle import BattleScene
from scenes.settings import NAME_INDEX, SAVE_INDEX, SettingsScene
from scenes.saves import SaveSlotsScene
from scenes.common import PauseScene
from systems.dialogue import Dialogue


def key(app, code):
    app.handle_events([pygame.event.Event(pygame.KEYDOWN, key=code)])
    app.handle_events([pygame.event.Event(pygame.KEYUP, key=code)])


def make_app(monkeypatch, tmp_path):
    monkeypatch.setenv("KR_SAVE_DIR", str(tmp_path))
    return App()


def test_dialogue_reveals_before_advancing():
    dialogue = Dialogue([{"speaker": "父親", "text": "第一句"}, {"speaker": "旅人", "text": "第二句"}])
    assert not dialogue.confirm()
    assert dialogue.visible_text == "第一句"
    assert dialogue.index == 0
    assert not dialogue.confirm()
    assert dialogue.index == 1 and dialogue.visible_text == ""
    dialogue.update(5)
    assert dialogue.confirm()


def test_audio_uses_scene_music_and_previews_volume_drafts(monkeypatch, tmp_path):
    app = make_app(monkeypatch, tmp_path)
    assert app.audio.track == "menu" and pygame.mixer.music.get_busy()
    volume = pygame.mixer.music.get_volume()
    assert math.isclose(volume, .42, abs_tol=.01)

    settings = SettingsScene(app)
    app.stack.push(settings)
    settings.set_volume(0, 0)
    assert pygame.mixer.music.get_volume() == 0
    app.stack.pop()
    assert pygame.mixer.music.get_volume() == volume

    app.new_game()
    assert app.audio.track is None and not pygame.mixer.music.get_busy()
    app.stack.push(BattleScene(app, "captain"))
    assert app.audio.track == "boss" and pygame.mixer.music.get_busy()
    app.stack.push(PauseScene(app))
    assert app.audio.track == "boss"
    app.stack.pop()
    app.stack.pop()
    assert app.audio.track is None and not pygame.mixer.music.get_busy()


def test_footsteps_share_a_channel_during_rapid_movement(monkeypatch, tmp_path):
    app = make_app(monkeypatch, tmp_path)
    audio = app.audio
    channel = audio.footstep_channel
    channel.stop()
    audio.play("step")
    first_step = audio.sounds["step"]
    audio.play("step")
    audio.play("grass")
    assert channel.get_sound() is first_step
    assert first_step.get_num_channels() == 1
    assert "grass" not in audio.sounds

    channel.stop()
    audio.play("grass")
    assert channel.get_sound() is audio.sounds["grass"]
    channel.stop()


def test_settings_volume_controls_do_not_play_samples(monkeypatch, tmp_path):
    app = make_app(monkeypatch, tmp_path)
    requested = []
    monkeypatch.setattr(app.audio, "play", requested.append)
    monkeypatch.setattr(app.viewport, "point", lambda pos: pos)
    settings = SettingsScene(app)
    app.stack.push(settings)

    for _ in range(3):
        key(app, pygame.K_LEFT)
    assert settings.draft.volumes["master"] == 55
    assert not requested

    point = settings.sliders[0].center
    app.handle_events([
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=point, button=1),
        pygame.event.Event(pygame.MOUSEBUTTONUP, pos=point, button=1),
    ])
    assert not requested
    key(app, pygame.K_RETURN)
    assert not requested
    assert settings.draft.volumes["master"] == 50


def test_world_dialogue_pause_and_reload(monkeypatch, tmp_path):
    monkeypatch.setattr("systems.encounters.random", lambda: 1.0)
    app = make_app(monkeypatch, tmp_path)
    key(app, pygame.K_RETURN)
    assert app.stack.top.name == "prologue"
    key(app, pygame.K_ESCAPE)
    assert app.stack.top.name == "world"
    world = app.stack.top
    key(app, pygame.K_RETURN)
    assert world.dialogue
    before = list(app.session.position)
    app.input.held_keys.add("d")
    app.update(.5)
    assert app.session.position == before
    assert app.audio.sounds.get("typing") is not None
    key(app, pygame.K_ESCAPE)
    assert app.stack.top.name == "pause"
    elapsed, reveal = app.session.play_time, world.dialogue.revealed
    app.update(10)
    assert app.session.play_time == elapsed and world.dialogue.revealed == reveal
    slots = SaveSlotsScene(app, "save")
    app.stack.push(slots)
    assert not slots.can_save
    app.stack.pop()
    key(app, pygame.K_ESCAPE)
    for _ in range(6):
        key(app, pygame.K_RETURN)
    assert world.dialogue is None
    assert app.session.flags["father_talked"] is True
    assert app.stack.top.name == "tutorial"
    key(app, pygame.K_ESCAPE)
    assert app.stack.top is world and world.dialogue
    while app.stack.top is world:
        key(app, pygame.K_RETURN)
    assert app.stack.top.name == "opening"
    key(app, pygame.K_ESCAPE)
    assert app.stack.top.name == "subtitles"
    key(app, pygame.K_ESCAPE)
    assert app.stack.top.name == "world" and app.session.map_id == "ruined_city"
    app.update(.02)
    assert app.stack.top.dialogue
    while app.stack.top.dialogue:
        key(app, pygame.K_RETURN)
    before = list(app.session.position)
    app.input.held_keys.add("d")
    app.update(.2)
    app.input.clear()
    assert app.session.position[0] > before[0]
    app.saves.save(1, app.session)
    saved_position = list(app.session.position)
    app2 = make_app(monkeypatch, tmp_path)
    app2.load_session(app2.saves.load(1)[0])
    assert app2.session.position == saved_position
    assert app2.session.flags["father_talked"] is True


def test_load_invalid_map_does_not_replace_current_session(monkeypatch, tmp_path):
    app = make_app(monkeypatch, tmp_path)
    app.new_game()
    before = app.session
    invalid = GameSession(map_id="missing_map")
    try:
        app.load_session(invalid)
    except ValueError:
        pass
    else:
        raise AssertionError("Missing map accepted")
    assert app.session is before and app.stack.top.name == "world"


def test_player_rename_validates_and_round_trips_through_save_menu(monkeypatch, tmp_path):
    app = make_app(monkeypatch, tmp_path)
    app.new_game()
    app.dirty = False
    key(app, pygame.K_ESCAPE)
    key(app, pygame.K_DOWN)
    key(app, pygame.K_RETURN)
    settings = app.stack.top
    for _ in range(NAME_INDEX):
        key(app, pygame.K_DOWN)
    key(app, pygame.K_RETURN)
    assert app.stack.top.name == "rename"
    key(app, pygame.K_BACKSPACE)
    key(app, pygame.K_RETURN)
    assert app.stack.top.error == "請輸入玩家名稱。"
    app.handle_events([pygame.event.Event(pygame.TEXTINPUT, text="字" * 25)])
    key(app, pygame.K_RETURN)
    assert app.stack.top.error == "玩家名稱最多 24 個字元。"
    key(app, pygame.K_ESCAPE)
    assert app.session.player.name == "旅人" and not app.dirty

    key(app, pygame.K_RETURN)
    app.handle_events([pygame.event.Event(pygame.TEXTEDITING, text="夜", start=0, length=1)])
    key(app, pygame.K_RETURN)
    assert app.stack.top.name == "rename"
    app.handle_events([pygame.event.Event(pygame.TEXTINPUT, text=" 夜行者 A9 ")])
    app.render()
    key(app, pygame.K_RETURN)
    assert app.stack.top is settings and settings.name_draft == "夜行者 A9"
    assert app.session.player.name == "旅人" and not app.dirty
    key(app, pygame.K_ESCAPE)
    assert app.stack.top.name == "confirm"
    key(app, pygame.K_ESCAPE)
    settings.selection = SAVE_INDEX
    key(app, pygame.K_RETURN)
    assert app.session.player.name == "夜行者 A9" and app.dirty
    assert app.settings.default_player_name == "旅人"
    key(app, pygame.K_ESCAPE)
    assert app.stack.top.name == "pause"
    key(app, pygame.K_DOWN)
    key(app, pygame.K_RETURN)
    assert app.stack.top.name == "saves"
    key(app, pygame.K_RETURN)
    restored, _ = app.saves.load(1)
    app.load_session(restored)
    assert app.session.player.name == "夜行者 A9"


def test_new_game_name_setting_preserves_older_saves(monkeypatch, tmp_path):
    app = make_app(monkeypatch, tmp_path)
    app.saves.save(1, GameSession())
    key(app, pygame.K_DOWN)
    key(app, pygame.K_RETURN)
    scene = app.stack.top
    scene.selection = NAME_INDEX
    key(app, pygame.K_RETURN)
    app.handle_events([pygame.event.Event(pygame.TEXTINPUT, text="銀月旅人")])
    key(app, pygame.K_RETURN)
    scene.selection = SAVE_INDEX
    key(app, pygame.K_RETURN)
    fresh = make_app(monkeypatch, tmp_path)
    fresh.new_game()
    assert fresh.session.player.name == "銀月旅人"
    previous, _ = fresh.saves.load(1)
    fresh.load_session(previous)
    assert fresh.session.player.name == "旅人"


def test_settings_cancel_restore_and_saved_changes_persist(monkeypatch, tmp_path):
    app = make_app(monkeypatch, tmp_path)
    scene = SettingsScene(app)
    app.stack.push(scene)
    scene.set_volume(0, 20)
    key(app, pygame.K_ESCAPE)
    assert app.stack.top.name == "confirm"
    key(app, pygame.K_RIGHT)
    key(app, pygame.K_RETURN)
    assert app.stack.top.name == "menu"
    assert app.settings.volumes["master"] == 70
    scene = SettingsScene(app)
    app.stack.push(scene)
    scene.set_volume(0, 25)
    scene.draft.rebind("skill", "l")
    scene.apply()
    key(app, pygame.K_ESCAPE)
    fresh = make_app(monkeypatch, tmp_path)
    assert fresh.settings.volumes["master"] == 25
    assert fresh.settings.keys["skill"] == "l"


def test_boundaries_and_focus_loss_stop_world(monkeypatch, tmp_path):
    app = make_app(monkeypatch, tmp_path)
    app.new_game()
    world = app.stack.top
    assert not world.world.walkable([0, 0])
    father = world.world.npcs[0]
    assert not world.world.walkable([father["x"], father["y"]])
    app.session.position = [60, 480]
    app.input.held_keys.add("a")
    app.update(.5)
    assert app.session.position == [60, 480]
    app.handle_events([pygame.event.Event(pygame.WINDOWFOCUSLOST)])
    assert isinstance(app.stack.top, PauseScene)
    assert not app.input.held_keys
    position = list(app.session.position)
    app.update(10)
    assert app.session.position == position


@pytest.mark.parametrize("reduced", [True, False])
def test_prologue_plays_through_and_starts_one_new_game(monkeypatch, tmp_path, reduced):
    app = make_app(monkeypatch, tmp_path)
    app.reduced_motion = reduced
    key(app, pygame.K_RETURN)
    prologue = app.stack.top
    assert prologue.name == "prologue" and app.session is None
    seen, seconds = set(), 0
    while app.stack.top is prologue:
        seen.add(prologue.index)
        app.render()
        app.update(.25)
        seconds += .25
    assert seen == {0, 1, 2} and seconds == sum(duration for duration, _ in prologue.passages)
    assert [scene.name for scene in app.stack.scenes] == ["world"]
    assert app.session.map_id == "fortress_start" and not app.session.flags


def test_prologue_can_be_advanced_or_skipped(monkeypatch, tmp_path):
    app = make_app(monkeypatch, tmp_path)
    monkeypatch.setattr(app.viewport, "point", lambda pos: pos)

    def click(pos):
        app.handle_events([pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1)])
    key(app, pygame.K_RETURN)
    prologue = app.stack.top
    key(app, pygame.K_RETURN)
    assert prologue.index == 1 and prologue.elapsed == 0
    click((900, 500))
    assert prologue.index == 2
    key(app, pygame.K_RETURN)
    assert app.stack.top.name == "world"
    app.dirty = False
    app.return_to_menu()
    key(app, pygame.K_RETURN)
    click(app.stack.top.skip_rect.center)
    assert app.stack.top.name == "world"
