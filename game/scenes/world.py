import math
import json
from dataclasses import dataclass
from random import choice

import pygame
from core.scenes import Scene
from domain.items import (
    CAPTAIN_TOKEN, COMPANION_TOKEN, FATHER_TOKEN, change_equipment, equipped_in, item_name, receive,
)
from domain.session import identifier
from domain.talents import talent_rank
from systems import story
from systems.world import properties
from systems.dialogue import Dialogue
from systems.encounters import ROAMING_ENEMY_POOLS, encounter_ready
from scenes.common import PauseScene
from scenes.inventory import InventoryScene
from ui import theme as T
from ui.journey import map_name
from ui.world_markers import draw_label, draw_marker


# Maps where the sun never rises until the traveler carries the blade out.
SUNLESS_MAPS = ("fortress_start", "ruined_city")
NIGHT = "#8286a6"


@dataclass(frozen=True)
class WalkCycle:
    idle: pygame.Surface
    frames: tuple[pygame.Surface, ...]
    frame_seconds: float
    footfalls: tuple[int, ...]

    def frame_number(self, elapsed):
        return int(elapsed / self.frame_seconds)

    def sprite_at(self, elapsed):
        return self.frames[self.frame_number(elapsed) % len(self.frames)]

    def landed(self, previous, elapsed):
        first = 0 if previous is None else self.frame_number(previous) + 1
        last = self.frame_number(elapsed)
        return any(frame % len(self.frames) in self.footfalls for frame in range(first, last + 1))


class WorldScene(Scene):
    name = "world"
    art_area = pygame.Rect(0, 0, 1920, 836)
    zoom = 3
    traveler_height = 63
    npc_height = 65
    captain_height = 105
    interaction_range = 64
    fortress_art_rect = pygame.Rect(315, 281, 480, 240)
    pause_rect = pygame.Rect(1500, 836, 150, 52)
    bag_rect = pygame.Rect(1344, 836, 150, 52)
    talent_rect = pygame.Rect(1656, 836, 200, 52)
    walk_frame_seconds = .12
    fallback_step_seconds = .3

    def __init__(self, app, world):
        super().__init__(app)
        self.world = world
        self.dialogue = None
        self.dialogue_finished = None
        self.elapsed = 0.0
        self.facing = "down"
        self.walk_elapsed = 0.0
        self.walking = False
        self.map_art = self.load_map_art(self.world.props.get("art"))
        self.map_bounds = self.map_art.get_rect()
        view_width = math.ceil(self.art_area.w / self.zoom)
        view_height = math.ceil(self.art_area.h / self.zoom)
        self.camera = pygame.Rect(0, 0, view_width, view_height)
        self.visible_map = None
        self.scaled_map = None
        self.traveler_walk = self.load_walk_frames()
        self.traveler_sprite = None if self.traveler_walk else self.load_sprite("player", self.traveler_height)
        self.npc_sprites = {
            name: self.load_sprite(name, self.npc_height) for name in
            {properties(npc).get("sprite") for npc in self.world.npcs} if identifier(name)
        }
        if any(gate.encounter == "captain" for gate in world.exits):
            self.npc_sprites["captain"] = self.load_sprite("captain", self.captain_height, "battle")
            self.companion_walk = self.load_walk_frames("companion-walk.png")
            self.pinned_companion = self.build_pinned_companion()
        # Scene-only parts of the cellar cutscene.
        self.companion_leaving = None
        self.speared = False
        self.focus = None  # Who the camera leans toward during a story dialogue.
        self.focus_amount = 0
        self.captain_entered = None
        if not self.traveler_walk and self.traveler_sprite is None:
            image = self.app.paint.image("world-traveler.svg")
            self.fallback_scale = self.traveler_height * self.zoom / 96
            self.fallback_traveler = self.scale_sprite(image, round(image.get_height() * self.fallback_scale))

    def load_map_art(self, name):
        if name is None:
            # Use the portion of the original background that contains the playable hall.
            image = self.app.paint.image("dungeon-img.png").subsurface(self.fortress_art_rect)
        else:
            if not identifier(name):
                raise ValueError("地圖圖片名稱無效。")
            path = self.app.paint.assets / "world" / f"{name}.png"
            try:
                image = pygame.image.load(str(path)).convert_alpha()
            except (OSError, pygame.error) as error:
                raise ValueError("地圖圖片無法載入。") from error
            w, h = self.world.pixel_size
            if abs(image.get_width() * h - image.get_height() * w) > w * image.get_height() * .01:
                raise ValueError("地圖圖片與碰撞圖層的比例不一致。")
        if image.get_size() != self.world.pixel_size:
            image = pygame.transform.scale(image, self.world.pixel_size)
        for overlay in self.world.overlays:
            image.blit(self.app.paint.image(f"{overlay['image']}.png", "world"), (overlay["x"], overlay["y"]))
        if self.app.session is not None and self.sunless():
            image.fill(NIGHT, special_flags=pygame.BLEND_RGB_MULT)
        return image

    def sunless(self):
        session = self.app.session
        return session.map_id in SUNLESS_MAPS and not session.flags.get("relic_obtained")

    @staticmethod
    def scale_sprite(sprite, height):
        width = round(sprite.get_width() * height / sprite.get_height())
        return pygame.transform.scale(sprite, (max(1, width), height))

    def load_sprite(self, name, height, folder="world"):
        path = self.app.paint.assets / folder / f"{name}.png"
        if not path.is_file():
            return None
        try:
            source = pygame.image.load(str(path)).convert_alpha()
        except (OSError, pygame.error) as error:
            raise ValueError(f"角色貼圖無法載入：{name}") from error
        visible = source.get_bounding_rect()
        if not visible:
            raise ValueError(f"角色貼圖沒有可見像素：{name}")
        return self.scale_sprite(source.subsurface(visible), round(height * self.zoom))

    def build_pinned_companion(self):
        """The companion held against the wall by the captain's spear."""
        cycle = self.companion_walk.get("left")
        if cycle is None:
            return None
        spear = pygame.transform.rotate(self.app.paint.image("guardian-spear.png", "battle"), 90)
        image = pygame.Surface((spear.get_width(), cycle.idle.get_height()), pygame.SRCALPHA)
        image.blit(cycle.idle, cycle.idle.get_rect(midbottom=image.get_rect().midbottom))
        image.blit(spear, spear.get_rect(center=(image.get_width() // 2 - 20, round(image.get_height() * .66))))
        return image

    def load_walk_frames(self, filename="player-walk.png"):
        assets = self.app.paint.assets / "world"
        definition = assets / "player-walk.json"
        if not definition.is_file() or not (assets / filename).is_file():
            return {}
        metadata = json.loads(definition.read_text(encoding="utf-8"))
        width, height = metadata["frameSize"]
        atlas = pygame.image.load(str(assets / filename)).convert_alpha()
        frame_height = round(self.traveler_height * self.zoom)
        frames = []
        for x in range(0, atlas.get_width(), width):
            image = atlas.subsurface((x, 0, width, height))
            frames.append(self.scale_sprite(image, frame_height))
        return {
            direction: WalkCycle(frames[track["idle"]],
                                 tuple(frames[index] for index in track["walk"]),
                                 track.get("frameSeconds", self.walk_frame_seconds),
                                 tuple(track.get("footfalls", (0, len(track["walk"]) // 2))))
            for direction, track in metadata["directions"].items()
        }

    def screen_position(self, point):
        return (self.art_area.x + round((point[0] - self.camera.x) * self.zoom),
                self.art_area.y + round((point[1] - self.camera.y) * self.zoom))

    def draw_map(self, canvas, position):
        # Actors are positioned by their feet. Follow the center of the traveler.
        x, y = position[0], position[1] - self.traveler_height / 2
        if self.focus is not None:
            # Keep both speakers above the dialogue box.
            x += ((position[0] + self.focus[0]) / 2 - x) * self.focus_amount
            y += (max(self.focus[1], position[1]) - 47 - y) * self.focus_amount
        self.camera.center = round(x), round(y)
        self.camera.clamp_ip(self.map_bounds)
        visible = self.camera.clip(self.map_bounds)
        if visible != self.visible_map:
            source = self.map_art.subsurface(visible)
            size = round(visible.w * self.zoom), round(visible.h * self.zoom)
            if self.scaled_map is None or self.scaled_map.get_size() != size:
                self.scaled_map = pygame.transform.scale(source, size)
            else:
                pygame.transform.scale(source, size, self.scaled_map)
            self.visible_map = visible
        canvas.blit(self.scaled_map, self.screen_position(visible.topleft))

    def open_talents(self):
        from scenes.talents import TalentScene
        self.app.stack.push(TalentScene(self.app))

    def collect(self, pickup):
        self.app.session.flags[pickup["flag"]] = True
        self.app.dirty = True
        self.app.audio.play("pickup")
        self.app.toast(pickup["message"])

    def start_dialogue(self, dialogue_id, finished=None):
        session = self.app.session
        # Lines about an item are only spoken while the traveler carries it.
        lines = [{**line, "speaker": line["speaker"].replace("{player}", session.player.name)}
                 for line in self.app.content.dialogue(dialogue_id)
                 if "item" not in line or line["item"] in session.inventory]
        self.dialogue = Dialogue(lines)
        self.dialogue_finished = finished
        self.walking = False
        self.walk_elapsed = 0
        self.app.input.clear()
        self.play_line_event()

    def play_line_event(self):
        event = self.dialogue.current.get("event")
        if event == "bell":
            self.app.audio.play("bell")
        elif event == "father_token":
            self.app.audio.play("pickup")
        elif event == "spear":
            self.app.audio.play("spear")
            self.app.audio.play("hurt")
            self.speared = True
        elif event == "captain":
            self.captain_entered = self.elapsed

    def advance_dialogue(self):
        line = self.dialogue.index
        if self.dialogue.confirm():
            finished, self.dialogue_finished = self.dialogue_finished, None
            self.dialogue = None
            self.app.input.clear()
            if finished is not None:
                finished()
        elif self.dialogue.index != line:
            self.play_line_event()

    def father_ready(self):
        session = self.app.session
        session.flags["father_talked"] = True
        self.app.dirty = True
        if not session.flags.get("opening_seen"):
            self.start_prologue()

    @property
    def story_step(self):
        """Only the full adventure map, with the captain at its cellar, carries the story."""
        if any(gate.encounter == "captain" for gate in self.world.exits):
            return story.current_step(self.app.session)
        return None

    def meet_companion(self, step):
        def finished():
            self.app.session.flags[step.flag] = True
            self.app.dirty = True
            if step.flag == "captain_met":
                self.fight_guard(next(gate for gate in self.world.exits if gate.encounter == "captain"))
            else:
                self.companion_leaving = step.companion, self.elapsed

        self.companion_leaving = None
        self.focus = step.companion
        self.start_dialogue(step.dialogue, finished)

    def read_note(self):
        def finished():
            self.app.session.flags["note_read"] = True
            self.app.dirty = True
            self.app.toast("字條提到十字路上的地窖。去告訴同伴。")

        self.app.audio.play("pickup")
        self.start_dialogue("note", finished)

    def fight_guard(self, gate):
        from scenes.battle import BattleScene

        def defeated():
            receive(self.app.session, CAPTAIN_TOKEN)
            self.focus = story.PINNED_POSITION
            self.start_dialogue("companion_farewell", open_cellar)

        def open_cellar():
            receive(self.app.session, COMPANION_TOKEN)
            self.app.dirty = True
            self.app.audio.play("door")
            self.app.toast(f"獲得{item_name(CAPTAIN_TOKEN)}與{item_name(COMPANION_TOKEN)}。地窖打開了。")

        self.app.stack.push(BattleScene(self.app, gate.encounter, defeated))

    def show_subtitles(self, flag, passages, tag, finish, bright=False):
        from scenes.subtitles import SubtitleScene

        def finished():
            self.app.stack.pop()
            self.app.session.flags[flag] = True
            finish()

        self.app.stack.push(SubtitleScene(self.app, passages, finished, tag, bright))

    def interact(self):
        session = self.app.session
        if self.dialogue:
            self.advance_dialogue()
            return
        if self.story_step is story.NOTE and self.near_marker(story.NOTE_POSITION):
            self.read_note()
            return
        for pickup in self.world.pickups:
            flag = pickup["flag"]
            if not session.flags.get(flag) and self.near_marker((pickup["x"], pickup["y"])):
                if self.locked_marker(pickup):
                    self.app.toast(pickup["lockedMessage"])
                    return
                if pickup.get("puzzle"):
                    from scenes.story import PuzzleScene

                    def finish_puzzle():
                        self.app.stack.pop()
                        self.collect(pickup)

                    royal = pickup["puzzle"] == "royal"

                    def open_puzzle():
                        if not royal:
                            session.flags["tablet_read"] = True
                        self.app.stack.push(PuzzleScene(self.app, finish_puzzle, royal=royal))

                    if royal or session.flags.get("tablet_read"):
                        open_puzzle()
                    else:
                        self.start_dialogue("dungeon_tablet", open_puzzle)
                else:
                    self.collect(pickup)
                return
        for encounter in self.world.encounters:
            if (self.active_encounter(encounter)
                    and self.near_marker((encounter["x"], encounter["y"]))):
                if self.locked_marker(encounter):
                    self.app.toast(encounter["lockedMessage"])
                    return
                from scenes.battle import BattleScene
                from scenes.story import VictoryScene
                from scenes.subtitles import EndingScene

                def show_ending():
                    self.app.stack.replace(EndingScene(
                        self.app, lambda: self.app.stack.replace(VictoryScene(self.app))))

                def fight_king():
                    session.flags["king_met"] = True
                    self.app.stack.push(BattleScene(self.app, "king", show_ending))

                if encounter["enemy"] != "king":
                    self.app.stack.push(BattleScene(self.app, encounter["enemy"]))
                elif session.flags.get("king_met"):
                    fight_king()
                else:
                    self.start_dialogue("king_intro", fight_king)
                return
        for gate in self.world.exits:
            if self.guard_present(gate) and (self.near_marker(gate.rect.center)
                                               or self.near_marker(gate.guard_position or gate.rect.center)):
                self.begin_travel(gate)
                return
        for shop in self.world.shops:
            if self.near_marker((shop["x"], shop["y"])):
                from scenes.shop import ShopScene

                try:
                    title, goods = self.app.content.shop(shop["shopId"])
                except ValueError as error:
                    self.app.toast(str(error), error=True)
                    return
                self.app.stack.push(ShopScene(self.app, title, goods))
                return
        npc = self.world.nearby(session.position)
        if npc:
            dialogue_id = properties(npc).get("dialogueId")
            if not dialogue_id:
                return
            if (dialogue_id == "father_intro" and session.flags.get("father_talked")
                    and not session.flags.get("opening_seen")):
                self.start_prologue()
                return
            self.start_dialogue(dialogue_id, self.father_ready if dialogue_id == "father_intro" else None)

    def handle(self, event):
        inputs = self.app.input
        if inputs.pressed(event, "confirm") or self.shortcut(event, pygame.K_e):
            self.interact()
        elif inputs.pressed(event, "cancel") or inputs.pressed(event, "menu"):
            self.app.stack.push(PauseScene(self.app))
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            point = self.app.viewport.point(event.pos)
            if self.pause_rect.collidepoint(point):
                self.app.stack.push(PauseScene(self.app))
            elif self.bag_rect.collidepoint(point) and not self.dialogue:
                self.app.stack.push(InventoryScene(self.app))
            elif self.talent_rect.collidepoint(point) and not self.dialogue:
                self.open_talents()
            elif self.dialogue:
                self.interact()
        elif not self.dialogue:
            if self.shortcut(event, pygame.K_i):
                self.app.stack.push(InventoryScene(self.app))
            elif self.shortcut(event, pygame.K_t):
                self.open_talents()

    def available_shortcut(self, key):
        return pygame.key.name(key) not in self.app.settings.keys.values()

    def near_marker(self, point):
        return math.dist(self.app.session.position, point) <= self.interaction_range

    def locked_marker(self, marker):
        session = self.app.session
        flag = marker.get("requiresFlag")
        boss = marker.get("requiresBoss")
        return (flag is not None and not session.flags.get(flag)
                or boss is not None and boss not in session.boss_results)

    def active_encounter(self, encounter):
        session = self.app.session
        return (encounter["enemy"] not in session.boss_results
                and not session.flags.get(encounter.get("untilFlag")))

    def gate_guard_active(self, gate):
        session = self.app.session
        return (gate.encounter is not None and gate.encounter not in session.boss_results
                and not session.flags.get("relic_obtained"))

    def guard_present(self, gate):
        """The captain only stands at the cellar once he has followed the companions there."""
        return self.gate_guard_active(gate) and self.story_step is None

    def interaction_key(self):
        return "E / Enter" if self.available_shortcut(pygame.K_e) else "Enter"

    def shortcut(self, event, key):
        return (event.type == pygame.KEYDOWN and not getattr(event, "repeat", False)
                and event.key == key and self.available_shortcut(key))

    def start_prologue(self):
        from scenes.opening import OpeningScene
        from scenes.tutorial import TutorialScene

        session = self.app.session

        def arrive():
            if self.travel_to("ruined_city", "from_fortress"):
                session.flags["story_started"] = True

        def finish_opening():
            self.app.stack.pop()
            self.show_subtitles("opening_seen", story.YEARS_LATER, "冒險區域", arrive)

        def begin_opening():
            if FATHER_TOKEN not in session.inventory:
                receive(session, FATHER_TOKEN)
                if session.equipment.get("token") is None and FATHER_TOKEN in session.inventory:
                    change_equipment(session, "token", FATHER_TOKEN)
                    session.player.hp = session.player.max_hp
            self.app.stack.push(OpeningScene(self.app, self.traveler_walk, finish_opening))

        def finish_tutorial():
            self.app.stack.pop()
            self.start_dialogue("father_farewell", begin_opening)

        self.app.stack.push(TutorialScene(self.app, finish_tutorial))

    def travel_to(self, map_id, spawn):
        try:
            self.app.enter_map(map_id, spawn)
        except (ValueError, KeyError, TypeError) as error:
            self.app.toast(f"無法前往下一區：{error}", error=True)
            return False
        return True

    def begin_travel(self, gate):
        def enter_destination():
            if self.travel_to(gate.target_map, gate.target_spawn) and not gate.light:
                self.app.audio.play("door")

        session = self.app.session
        if self.gate_guard_active(gate):
            self.fight_guard(gate)
        elif (session.map_id == "trial_dungeon" and session.flags.get("relic_obtained")
              and not session.flags.get("sun_seen")):
            self.show_subtitles("sun_seen", story.SUNRISE, "日出", enter_destination, bright=True)
        elif gate.target_map == "royal_city" and not session.flags.get("palace_seen"):
            self.show_subtitles("palace_seen", story.PALACE, "皇城區域", enter_destination, bright=True)
        else:
            enter_destination()

    def update(self, dt):
        session = self.app.session
        if session.player.hp <= 0:
            from scenes.death import DeathScene
            self.app.stack.replace(DeathScene(self.app))
            return
        session.play_time += dt
        self.elapsed += dt
        leaning = self.dialogue is not None and self.focus is not None
        step = 1 if self.app.reduced_motion else dt / .45
        self.focus_amount = max(0, min(1, self.focus_amount + (step if leaning else -step)))
        if not self.focus_amount and not leaning:
            self.focus = None
        if self.dialogue:
            before = int(self.dialogue.revealed)
            self.dialogue.update(dt)
            revealed = int(self.dialogue.revealed)
            if (revealed - 1) // 3 > (before - 1) // 3:
                self.app.audio.play("typing")
            return
        step = self.story_step
        if step is not None and step.dialogue and math.dist(session.position, step.companion) <= step.reach:
            self.meet_companion(step)
            return
        inputs = self.app.input
        x = int(inputs.held("right")) - int(inputs.held("left"))
        y = 0 if x else int(inputs.held("down")) - int(inputs.held("up"))
        previous_walk = self.walk_elapsed if self.walking else None
        if x or y:
            facing = ("right" if x > 0 else "left") if x else ("down" if y > 0 else "up")
            if facing != self.facing:
                self.facing = facing
                previous_walk = None
        speed = 220 * (1 + .05 * talent_rank(session, "light_step")) * (1.5 if inputs.held("sprint") else 1)
        hat = equipped_in(session, "hat")
        if hat is not None:
            speed *= hat.speed
        before = session.position
        after = self.world.move(before, x * speed * dt, y * speed * dt)
        if step is not None and story.leaves_step(step, before, after):
            after = before
            if self.app.toast_message != step.warning or self.app.toast_time < 1:
                self.app.toast(step.warning)
        distance = math.dist(before, after)
        self.walking = after != before
        self.walk_elapsed = (previous_walk or 0) + dt * speed / 220 if self.walking else 0
        if self.walking:
            session.position = after
            self.app.dirty = True
            gate = self.world.exit_at(after)
            if gate and gate != self.world.exit_at(before):
                if gate.requires_flag and not session.flags.get(gate.requires_flag):
                    self.app.toast(gate.locked_message)
                    return
                self.begin_travel(gate)
                return
            self.play_footstep(previous_walk)
        if not self.app.dev.on("no_encounters") and encounter_ready(session, dt, distance):
            from scenes.battle import BattleScene
            self.app.stack.push(BattleScene(self.app, choice(ROAMING_ENEMY_POOLS[session.map_id])))

    def play_footstep(self, previous_walk):
        cycle = self.traveler_walk.get(self.facing)
        if cycle is None:
            interval = self.fallback_step_seconds
            landed = int((previous_walk or 0) / interval) < int(self.walk_elapsed / interval)
        else:
            landed = cycle.landed(previous_walk, self.walk_elapsed)
        if landed:
            self.app.audio.play("grass" if self.app.session.map_id == "fortress_start" else "step")

    def draw_traveler(self, canvas, position, name):
        p = self.app.paint
        x, y = self.screen_position(position)
        pygame.draw.ellipse(canvas, "#191617", (x - 20, y - 7, 40, 14))
        sprite = self.traveler_sprite
        if self.traveler_walk:
            cycle = self.traveler_walk[self.facing]
            sprite = cycle.sprite_at(self.walk_elapsed) if self.walking and not self.app.reduced_motion else cycle.idle
        if sprite is not None:
            canvas.blit(sprite, sprite.get_rect(midbottom=(x, y + 2)))
            p.center_text(canvas, name, x, y + 8, 20, pixel=True)
            return
        # Figma 125:65,240,242. The four-second loop has eight identical half-second cycles.
        phase = self.elapsed % .5 / .25
        if phase > 1:
            phase = 2 - phase
        # CSS ease-in-out(0.42, 0, 0.58, 1) for the two-pixel offsets.
        low, high = 0.0, 1.0
        for _ in range(10):
            t = (low + high) / 2
            bezier_x = 3 * (1 - t)**2 * t * .42 + 3 * (1 - t) * t*t * .58 + t**3
            if bezier_x < phase:
                low = t
            else:
                high = t
        scale = self.fallback_scale
        bob = 0 if self.app.reduced_motion else round(2 * scale * t*t * (3 - 2 * t))
        sprite = self.fallback_traveler
        height = round(self.traveler_height * self.zoom)
        canvas.blit(sprite, sprite.get_rect(midtop=(x, y - height - bob)))
        other_bob = 0 if self.app.reduced_motion else round(2 * scale) - bob
        leg_width = round(12 * scale)
        for left, offset in ((x - leg_width, bob), (x + round(4 * scale), other_bob)):
            pygame.draw.rect(canvas, "#3b3028", (left, y - round(24 * scale) + offset, leg_width, round(20 * scale)))
            pygame.draw.rect(canvas, "#76634b", (left, y - leg_width, leg_width, round(4 * scale)))
        p.center_text(canvas, name, x, y + 8, 20, pixel=True)

    def draw_npc(self, canvas, npc):
        p = self.app.paint
        x, y = self.screen_position((npc["x"], npc["y"]))
        name = properties(npc).get("sprite")
        shadow = pygame.Rect(0, 0, 80, 22) if name == "captain" else pygame.Rect(0, 0, 44, 14)
        shadow.center = x, y
        pygame.draw.ellipse(canvas, "#191617", shadow)
        sprite = npc.get("image") or self.npc_sprites.get(name)
        if sprite is not None:
            canvas.blit(sprite, sprite.get_rect(midbottom=(x, y + 2)))
        else:
            height = round(self.npc_height * self.zoom)
            pygame.draw.rect(canvas, "#776954", (x - height // 4, y - 2 * height // 3, height // 2, 2 * height // 3))
            pygame.draw.rect(canvas, "#c2a17c", (x - height // 6, y - height, height // 3, height // 3))
        if npc["name"]:
            p.center_text(canvas, npc["name"], x, y + 10, 18, T.MUTED)

    def draw_status(self, canvas, player):
        p = self.app.paint
        pygame.draw.rect(canvas, "#141114", (0, 888, 1920, 192))
        pygame.draw.line(canvas, "#85704a", (0, 888), (1920, 888), 2)
        name = p.ellipsize(player.name, 204, 36, pixel=True)
        p.text(canvas, name, (64, 923), 36, pixel=True)
        p.text(canvas, f"等級 {player.level:02d}", (64, 979), 22, T.MUTED)
        for x in (292, 930, 1350):
            pygame.draw.line(canvas, "#584632", (x, 920), (x, 1040))
        p.text(canvas, "生命值  HP", (338, 917), 20, T.MUTED)
        p.text(canvas, f"{player.hp} / {player.max_hp}", (686, 911), 32, pixel=True)
        ratio = player.hp / player.max_hp
        for index in range(10):
            pygame.draw.rect(canvas, T.GOLD if index < math.ceil(ratio * 10) else "#352b28",
                             (338 + index * 51, 969, 44, 24))
        p.text(canvas, "狀態良好" if ratio > .3 else "生命值偏低", (338, 1016), 18,
               "#a7b78c" if ratio > .3 else T.ERROR)
        p.text(canvas, "金幣  GOLD", (988, 917), 20, T.MUTED)
        gold = "∞" if self.app.dev.on("free_shopping") else f"{player.gold:,}"
        p.text(canvas, gold, (988, 957), 52, T.GOLD, pixel=True)
        p.text(canvas, "經驗  EXP", (1410, 917), 20, T.MUTED)
        p.text(canvas, f"{player.exp:06d}", (1410, 957), 52, pixel=True)

    def draw_route_markers(self, canvas, traveler=None):
        session = self.app.session
        pulse = 0 if self.app.reduced_motion else (1 - math.cos(self.elapsed * math.tau / 2.4)) / 2
        bright = self.app.reduced_motion or int(self.elapsed / .4) % 2 == 1
        labels = []

        def mark(point, kind, name, action, sprite_height=0):
            x, y = self.screen_position(point)
            if self.art_area.collidepoint(x, y):
                bottom = draw_marker(self.app.paint, canvas, (x, y), kind, pulse, bright, traveler,
                                     occupied=bool(sprite_height))
                if sprite_height:
                    bottom = min(bottom, y - sprite_height - 12)
                labels.append(((x, bottom), kind, name, action if self.near_marker(point) else ""))

        for gate in self.world.exits:
            if self.gate_guard_active(gate):
                if not self.guard_present(gate):
                    continue
                mark(gate.guard_position or gate.rect.center, "encounter", "地牢守衛・隊長",
                     f"{self.interaction_key()} 挑戰", round(self.captain_height * self.zoom))
                continue
            locked = gate.requires_flag and not session.flags.get(gate.requires_flag)
            if (locked and gate.light) or not gate.label:
                continue
            kind = "locked" if locked else "portal" if gate.light else "exit"
            mark(gate.rect.center, kind, gate.label, "尚未開放" if locked else "走入光圈")
        if self.story_step is story.NOTE:
            mark(story.NOTE_POSITION, "pickup", "字條", f"{self.interaction_key()} 閱讀")
        for pickup in self.world.pickups:
            if not session.flags.get(pickup["flag"]):
                action = "解謎" if pickup.get("puzzle") else "拾取"
                hint = "先完成守衛試煉" if self.locked_marker(pickup) else f"{self.interaction_key()} {action}"
                mark((pickup["x"], pickup["y"]), "pickup", pickup["name"], hint)
        for encounter in self.world.encounters:
            if self.active_encounter(encounter):
                hint = "先解開王城封印" if self.locked_marker(encounter) else f"{self.interaction_key()} 挑戰"
                mark((encounter["x"], encounter["y"]), "encounter", encounter["name"], hint)
        for shop in self.world.shops:
            mark((shop["x"], shop["y"]), "shop", shop["name"], f"{self.interaction_key()} 交易")
        return labels

    def story_actors(self):
        """The companion and captain in their current part of the story."""
        if not any(gate.encounter == "captain" for gate in self.world.exits):
            return
        session = self.app.session
        step = self.story_step
        if self.speared or (step is None and session.flags.get("captain_met")
                            and not session.flags.get("relic_obtained")):
            x, y = story.PINNED_POSITION
            yield {"name": "同伴", "x": x, "y": y, "image": self.pinned_companion}
        elif step is not None and step.companion and self.companion_walk:
            facing = "right" if session.position[0] > step.companion[0] else "left"
            x, y = step.companion
            yield {"name": "同伴", "x": x, "y": y, "image": self.companion_walk[facing].idle}
        if self.companion_leaving is not None and self.companion_walk:
            (x, y), started = self.companion_leaving
            seconds = self.elapsed - started
            if seconds < 2.2 and not self.app.reduced_motion:
                yield {"name": "同伴", "x": x + 330 * seconds, "y": y,
                       "image": self.companion_walk["right"].sprite_at(seconds * 1.6)}
        for gate in self.world.exits:
            entering = self.captain_entered is not None and step is not None
            if gate.encounter == "captain" and (self.guard_present(gate) or entering):
                x, y = gate.guard_position or gate.rect.center
                if entering and not self.app.reduced_motion:
                    y += round(100 * max(0, 1 - (self.elapsed - self.captain_entered) / .9))
                yield {"name": "", "x": x, "y": y, "properties": [{"name": "sprite", "value": "captain"}]}

    def render(self, canvas):
        p = self.app.paint
        session = self.app.session
        canvas.fill(T.BG)
        clip = canvas.get_clip()
        canvas.set_clip(self.art_area.clip(clip))
        self.draw_map(canvas, session.position)
        traveler_x, traveler_y = self.screen_position(session.position)
        traveler = pygame.Rect(traveler_x - 72, traveler_y - self.traveler_height * self.zoom, 144,
                               self.traveler_height * self.zoom + 30)
        labels = self.draw_route_markers(canvas, traveler)
        # Draw actors farther up the map first so characters nearer the camera overlap them.
        actors = [*self.world.npcs, None, *self.story_actors()]
        for npc in sorted(actors, key=lambda actor: actor["y"] if actor is not None else session.position[1]):
            if npc is None:
                self.draw_traveler(canvas, session.position, session.player.name)
            else:
                self.draw_npc(canvas, npc)
        for point, kind, name, hint in labels:
            label_area = self.art_area
            if point[0] < 560 and point[1] < 240:
                label_area = self.art_area.copy()
                label_area.top = 168
                label_area.bottom = self.art_area.bottom
            draw_label(p, canvas, label_area, point, kind, name, hint, traveler)
        canvas.set_clip(clip)
        pygame.draw.rect(canvas, "#141114", (64, 48, 418, 116))
        pygame.draw.rect(canvas, T.GOLD, (64, 48, 3, 116))
        initial = session.map_id == "fortress_start"
        region = self.world.props.get("region", "B1  /  石砌遺跡" if initial else "區域探索")
        title = self.world.props.get("title", "餘燼迴廊" if initial else map_name(session))
        p.text(canvas, region, (90, 65), 24, T.GOLD, weight="medium")
        p.text(canvas, title, (90, 99), 36, pixel=True)
        pygame.draw.rect(canvas, "#141114", (64, 726, 420, 110))
        p.text(canvas, "目前目標", (90, 743), 18, T.GOLD)
        if initial and not session.flags.get("opening_seen"):
            objective = "與父親交談，開始新手實戰"
        else:
            objective = self.world.props.get("objective", "沿南側走道前往冒險區域")
            if session.flags.get("relic_obtained"):
                objective = self.world.props.get("objectiveAfterRelic", objective)
            if session.flags.get(self.world.props.get("objectiveFlag")):
                objective = self.world.props["resolvedObjective"]
            step = self.story_step
            if step is not None:
                objective = step.objective
            elif any(self.guard_present(gate) for gate in self.world.exits):
                objective = "擊敗地窖前的隊長"
            if any(encounter.get("enemy") == "trial_guardian" and self.active_encounter(encounter)
                   for encounter in self.world.encounters):
                objective = "沿通道挑戰地牢守護者"
        p.text(canvas, objective, (90, 776), 26)
        pygame.draw.rect(canvas, "#141114", (0, self.art_area.bottom, self.art_area.w, self.pause_rect.h))
        keys = self.app.settings.keys
        movement = " ".join(keys[action].upper() for action in ("up", "left", "down", "right"))
        p.text(canvas, f"{movement} / 方向鍵　移動", (64, 848), 20, T.MUTED)
        p.text(canvas, f"{self.interaction_key()} 互動", (1090, 848), 20, T.MUTED)
        for rect, label in (
                (self.bag_rect, "I 背包" if self.available_shortcut(pygame.K_i) else "背包"),
                (self.pause_rect, "Esc 暫停"),
                (self.talent_rect, "T 天賦" if self.available_shortcut(pygame.K_t) else "天賦")):
            p.text(canvas, label, (rect.x, 848), 20, T.MUTED)
        self.draw_status(canvas, session.player)
        if self.dialogue:
            p.panel(canvas, (168, 610, 1584, 222), T.TEXT)
            p.text(canvas, self.dialogue.current["speaker"], (210, 626), 32, T.GOLD)
            p.wrap(canvas, self.dialogue.visible_text, (210, 688), 1470, 32)
            p.right_text(canvas, "Enter 下一句" if self.dialogue.is_revealed else "Enter 顯示全文",
                         1698, 784, 22, T.GOLD)
