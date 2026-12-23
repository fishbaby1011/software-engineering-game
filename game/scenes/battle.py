import math
from dataclasses import dataclass, replace
from random import randint

import pygame

from core.scenes import Scene
from domain.items import (
    BATTLE_POTIONS, EQUIPMENT_SLOTS, FLOWER, IRON_POTION, POTION,
    equipped_in, heal_with_potion, item_name, remove_items,
)
from domain.session import MAX_GOLD, RELIC_BONUS
from domain.talents import ACTIVE_TALENTS, TALENTS, talent_rank
from scenes.common import PauseScene
from systems.attacks import ATTACKS
from systems.encounters import restart_cooldown
from ui import theme as T
from ui.journey import RULE, SELECTED, SOFT, map_name
from ui.painter import SIZE


def battle_background(paint):
    if "battle" not in paint.backgrounds:
        background = pygame.Surface(SIZE).convert()
        paint.cover(background, "dungeon-img.png", (0, 0, *SIZE))
        paint.gradient(background, background.get_rect(), T.BG, [(0, .53), (1, .53)])
        paint.gradient(background, background.get_rect(), T.BG, [(0, .133), (.43, .2), (.62, .929), (1, 1)])
        paint.backgrounds["battle"] = background
    return paint.backgrounds["battle"]


def draw_health(paint, canvas, player):
    paint.text(canvas, "HP", (1238, 810), 27)
    paint.panel(canvas, (1308, 811, 306, 31), RULE, "#392823")
    filled = math.ceil(player.hp * 10 / player.max_hp)
    for i in range(filled):
        pygame.draw.rect(canvas, T.GOLD, (1314 + i * 30, 817, 26, 20))
    paint.right_text(canvas, f"{player.hp} / {player.max_hp}", 1752, 807, 32, T.TEXT, pixel=True)


def draw_heart(canvas, position):
    x, y = map(round, position)
    color = "#df444a"
    pygame.draw.circle(canvas, color, (x - 6, y - 4), 8)
    pygame.draw.circle(canvas, color, (x + 6, y - 4), 8)
    pygame.draw.polygon(canvas, color, ((x - 14, y), (x + 14, y), (x, y + 14)))


@dataclass(frozen=True)
class Opponent:
    name: str
    title: str
    hp: int
    damage: int
    reward: int
    can_spare: bool = False
    opens_with_attack: bool = False


ROAMING_ENEMIES = {
    "ruins_scout": Opponent("遺跡長槍兵", "持長槍巡守的士兵", 20, 3, 8, True, opens_with_attack=True),
    "ruins_archer": Opponent("遺跡弓手", "擅長從遠處攻擊", 20, 3, 11, True),
    "ruins_swordsman": Opponent("遺跡劍士", "手持舊劍的巡邏士兵", 20, 3, 14, True),
    "royal_hammer": Opponent("皇城戰槌兵", "以重槌壓制對手的士兵", 20, 3, 12, True),
}
OPPONENTS = {
    "captain": Opponent("隊長", "地牢入口的守衛", 80, 5, 30, True),
    "trial_guardian": Opponent("地牢試煉守衛", "保護弒王之刃的雙生守衛", 120, 7, 38),
    "king": Opponent("老王", "不肯退讓的守門人", 150, 8, 80),
    **ROAMING_ENEMIES,
}
PORTRAITS = {
    "ruins_scout": ("spearman.png", 1),
    "ruins_archer": ("archer.png", 4),
    "ruins_swordsman": ("swordsman.png", 4),
    "royal_hammer": ("hammer.png", 4),
    "captain": ("captain.png", 1),
    "trial_guardian": ("trial_guardian.png", 4),
}
PROJECTILE_ART = {
    "spear": ("spear.png", -90, (42, 13)),
    "arrow": ("arrow.png", -90, (38, 10)),
    "sword": ("sword.png", 90, (38, 13)),
    "sword_upright": ("sword.png", 0, (13, 38)),
    "hammer": ("hammer-strike.png", 0, (39, 26)),
}


class BattleScene(Scene):
    name = "battle"
    labels = (("FIGHT", "戰鬥", "battle-swords.svg"), ("ACT", "行動", "battle-action.svg"),
              ("ITEM", "道具", "battle-bag.svg"))
    commands = tuple(pygame.Rect(168 + i * 540, 884, 508, 104) for i in range(3))
    dialogue_box = pygame.Rect(168, 552, 1584, 220)
    aim_bar = pygame.Rect(540, 656, 840, 36)
    arena = pygame.Rect(640, 567, 640, 190)
    skill_button = pygame.Rect(1092, 997, 318, 48)
    aim_duration = 1.6
    good_timing = .11
    dodge_duration = 4.2

    def __init__(self, app, enemy, on_clear=None):
        super().__init__(app)
        session = app.session
        self.enemy = enemy
        roaming = enemy in ROAMING_ENEMIES
        self.music = None if roaming else "boss"
        self.opponent = OPPONENTS[enemy]
        self.enemy_level = None
        if roaming:
            player_level = session.player.level
            self.enemy_level = randint(max(1, player_level - 1), player_level + 2)
            levels_above_base = self.enemy_level - 1
            self.opponent = replace(self.opponent, hp=self.opponent.hp + 10 * levels_above_base,
                                    damage=self.opponent.damage + 2 * levels_above_base)
        self.enemy_hp = self.opponent.hp
        self.on_clear = on_clear
        self.round = 1
        self.phase = "command"
        self.selection = 0
        self.choice = 0
        self.elapsed = 0
        self.invulnerable = 0
        self.persuasion = 0
        self.ranks = {talent: talent_rank(session, talent) for talent in TALENTS}
        self.skill_uses = {talent.id: 1 + self.ranks["mana_spring"] if talent.id == "ember_wrath" else 1
                           for talent in ACTIVE_TALENTS if self.ranks[talent.id]}
        self.power_strike = False
        self.armor_break_until = 0
        self.burn_turns = 0
        self.attack_name, self.pattern = ATTACKS[enemy][0]
        self.chase_target = None
        gear = [item for slot in EQUIPMENT_SLOTS if (item := equipped_in(session, slot))]
        self.attack_bonus = sum(item.attack for item in gear) + self.ranks["blade_polish"]
        self.defense_bonus = sum(item.defense for item in gear)
        self.timing_window = self.good_timing + sum(item.timing for item in gear) + .015 * self.ranks["precision"]
        self.heart_speed = 290 * math.prod(item.speed for item in gear) * (1 + .05 * self.ranks["light_step"])
        self.hit_radius = 22 * math.prod(item.hitbox for item in gear)
        self.invulnerability_duration = .55 + sum(item.invulnerability for item in gear)
        self.gold_percent = 100 + sum(item.gold_percent - 100 for item in gear)
        self.has_ward = any(item.ward for item in gear)
        self.ward_available = False
        self.ironwall = False
        self.heart = pygame.Vector2(self.arena.center)
        self.notice = f"{self.opponent.name}擋住了去路。"
        if enemy == "king":
            self.notice += "\n火光搖曳，他似乎還有話要說。"
        self.background = battle_background(app.paint)
        self.portrait_time = 0
        self.portraits = self.load_portraits()
        self.projectile_sprites = {}

    def load_portraits(self):
        if self.enemy == "king":
            return (self.app.paint.image("battle-king.png", "world"),)
        name, count = PORTRAITS[self.enemy]
        art = self.app.paint.image(name, "battle")
        width, height = art.get_width() // count, art.get_height()
        scale = min(520 / width, 330 / height)
        size = round(width * scale), round(height * scale)
        return tuple(pygame.transform.scale(art.subsurface((i * width, 0, width, height)), size)
                     for i in range(count))

    def enter(self):
        if self.opponent.opens_with_attack:
            self.round = 0
            self.start_dodge("長槍兵搶先出手！用方向鍵躲開長槍。")

    def start_dodge(self, message):
        self.notice = message
        self.phase = "dodge"
        self.elapsed = 0
        self.invulnerable = 0
        self.ward_available = self.has_ward
        self.heart.update(self.arena.center)
        self.chase_target = None
        attacks = ATTACKS[self.enemy]
        index = self.round - (0 if self.opponent.opens_with_attack else 1)
        if self.enemy == "king" and self.enemy_hp <= self.opponent.hp // 2:
            index += 1
        self.attack_name, self.pattern = attacks[index % len(attacks)]
        if self.enemy == "ruins_scout":
            self.app.audio.play("spear")

    def finish(self, result="defeated"):
        session = self.app.session
        player = session.player
        previous_exp = player.exp
        player.exp += self.opponent.reward
        levels = player.exp // 40 - previous_exp // 40
        player.level += levels
        player.skill_points += levels
        hp_gain = 5 * levels
        player.max_hp += hp_gain
        player.hp += hp_gain
        gold = min(MAX_GOLD - session.player.gold, self.opponent.reward * self.gold_percent // 100)
        session.player.gold += gold
        if self.enemy in ROAMING_ENEMIES:
            restart_cooldown(session)
        else:
            session.boss_results[self.enemy] = result
            session.player.skill_points += 1
        self.app.dirty = True
        self.app.stack.pop()
        if self.enemy in ROAMING_ENEMIES:
            outcome = "擊退" if result == "defeated" else "說服"
            rewards = f"經驗、金幣各 +{gold}" if gold == self.opponent.reward else f"經驗 +{self.opponent.reward}，金幣 +{gold}"
            self.app.toast(f"已{outcome}{self.opponent.name}。{rewards}。")
        if self.on_clear is not None:
            self.on_clear()

    def strike(self, timeout=False):
        player = self.app.session.player
        power = player.attack + self.attack_bonus + (RELIC_BONUS if self.app.session.flags.get("relic_obtained") else 0)
        timing = abs(self.elapsed / self.aim_duration - .5)
        critical = timing <= self.timing_window
        damage = 0 if timeout else round(power * (1.5 if critical else .65))
        if not timeout:
            if critical:
                damage += 2 * self.ranks["battle_instinct"] + self.ranks["arcane_lessons"]
            if self.power_strike or self.round <= self.armor_break_until:
                damage += 3 * self.ranks["armor_break"]
            if self.power_strike:
                self.armor_break_until = self.round + 2
            self.app.audio.play("heavy" if critical else "attack")
        self.power_strike = False
        self.enemy_hp -= damage
        if self.enemy_hp <= 0:
            self.finish()
        else:
            message = f"命中，造成 {damage} 點傷害。" if damage else "沒能抓住攻擊時機。"
            self.start_dodge(message + "  躲開反擊。")

    def select_command(self):
        self.choice = 0
        self.elapsed = 0
        self.phase = ("aim", "act", "item")[self.selection]
        self.notice = ""

    def select_option(self):
        if self.phase == "skill":
            self.use_talent()
            return
        if self.phase == "item":
            self.use_battle_item()
            return
        action = self.action_options()[self.choice]
        if action == "觀察":
            self.start_dodge(f"觀察{self.opponent.name}的動作。留意彈幕移動的方向。")
        elif action == "交涉":
            self.persuasion += 1
            if self.opponent.can_spare and self.persuasion >= 2:
                self.finish("spared")
            else:
                self.start_dodge(f"{self.opponent.name}仍守著去路。")
        elif action == "逃跑":
            if self.opponent.can_spare:
                if self.enemy in ROAMING_ENEMIES:
                    restart_cooldown(self.app.session)
                    self.app.dirty = True
                self.app.stack.pop()
                self.app.toast("已退出戰鬥。")
            else:
                self.notice = f"{self.opponent.name}封住了退路。"
        elif action == item_name(FLOWER):
            if not self.opponent.can_spare:
                self.notice = "這名敵人不接受安撫。"
            elif self.persuasion:
                self.notice = "對手已願意聽你說話，可以直接交涉。"
            else:
                remove_items(self.app.session.inventory, FLOWER, 1)
                self.persuasion += 1
                self.app.dirty = True
                self.choice = 1
                self.notice = "安撫之花讓對手放下戒心。現在可以交涉。"
        else:
            self.back_to_commands()

    def learned_talents(self):
        return tuple(talent for talent in ACTIVE_TALENTS if talent.id in self.skill_uses)

    def use_talent(self):
        skills = self.learned_talents()
        if self.choice == len(skills):
            self.back_to_commands()
            return
        skill = skills[self.choice]
        if self.skill_uses[skill.id] <= 0:
            self.notice = f"{skill.name}的使用次數已用完。"
            return
        player = self.app.session.player
        if skill.id == "resolve" and player.hp == player.max_hp:
            self.notice = "生命值已滿。"
            return
        self.skill_uses[skill.id] -= 1
        rank = self.ranks[skill.id]
        if skill.id == "armor_break":
            self.power_strike = True
            self.phase = "aim"
            self.elapsed = 0
        elif skill.id == "resolve":
            amount = min(6 * rank, player.max_hp - player.hp)
            player.hp += amount
            self.app.dirty = True
            self.app.audio.play("pickup")
            self.start_dodge(f"不屈意志回復了 {amount} 點生命值。")
        else:
            damage = 5 * rank + 2 * self.ranks["arcane_lessons"]
            self.enemy_hp -= damage
            self.app.audio.play("heavy")
            if self.enemy_hp <= 0:
                self.finish()
            else:
                self.burn_turns = 2 if self.ranks["spreading_fire"] else 0
                self.start_dodge(f"餘燼之怒造成 {damage} 點火焰傷害。")

    def use_battle_item(self):
        potions = self.item_options()
        if self.choice == len(potions):
            self.back_to_commands()
            return
        item = potions[self.choice]
        session = self.app.session
        if item == IRON_POTION:
            if self.ironwall:
                self.notice = "鐵壁藥水已在本場戰鬥生效。"
                return
            remove_items(session.inventory, item, 1)
            self.ironwall = True
            self.app.dirty = True
            self.start_dodge("使用鐵壁藥水，本場戰鬥防禦 +3。")
            return
        amount = heal_with_potion(session, item)
        if amount:
            self.app.dirty = True
            self.start_dodge(f"使用{item_name(item)}，回復 {amount} 點生命值。")
        else:
            self.notice = "生命值已滿。" if session.inventory.get(item) else f"沒有{item_name(item)}。"

    def back_to_commands(self):
        self.phase = "command"
        self.notice = f"{self.opponent.name}擋住了去路。"

    def item_options(self):
        bag = self.app.session.inventory
        return tuple(item for item in BATTLE_POTIONS if bag.get(item)) or (POTION,)

    def action_options(self):
        flower = (item_name(FLOWER),) if self.app.session.inventory.get(FLOWER) else ()
        return ("觀察", "交涉", "逃跑", *flower, "返回")

    def option_buttons(self):
        if self.phase == "act":
            count = len(self.action_options())
        elif self.phase == "skill":
            count = len(self.learned_talents()) + 1
        else:
            count = len(self.item_options()) + 1
        return tuple(pygame.Rect(211 + i * 302, 657, 274, 57) for i in range(count))

    def handle(self, event):
        inputs = self.app.input
        if inputs.pressed(event, "cancel") and self.phase in ("act", "item", "skill"):
            self.back_to_commands()
            return
        if inputs.pressed(event, "menu") or inputs.pressed(event, "cancel"):
            self.app.stack.push(PauseScene(self.app))
            return
        click = event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
        point = self.app.viewport.point(event.pos) if click else None
        confirm = inputs.pressed(event, "confirm")
        direction = int(inputs.pressed(event, "right")) - int(inputs.pressed(event, "left"))
        if self.phase == "command":
            if self.skill_uses and (inputs.pressed(event, "skill") or (click and self.skill_button.collidepoint(point))):
                self.phase, self.choice = "skill", 0
                self.notice = ""
                return
            self.selection = (self.selection + direction) % len(self.commands)
            if click:
                for index, rect in enumerate(self.commands):
                    if rect.collidepoint(point):
                        self.selection = index
                        confirm = True
                        break
            if confirm:
                self.select_command()
            elif inputs.pressed(event, "attack"):
                self.selection = 0
                self.select_command()
        elif self.phase in ("act", "item", "skill"):
            buttons = self.option_buttons()
            self.choice = (self.choice + direction) % len(buttons)
            if click:
                for index, rect in enumerate(buttons):
                    if rect.collidepoint(point):
                        self.choice = index
                        confirm = True
                        break
            if confirm:
                self.select_option()
        elif self.phase == "aim" and (confirm or inputs.pressed(event, "attack")
                                     or (click and self.dialogue_box.collidepoint(point))):
            self.strike()

    def projectiles(self):
        return (shot.position for shot in self.shots() if not shot.warning)

    def shots(self):
        target = self.heart if self.chase_target is None else self.chase_target
        return (shot for shot in self.pattern(self.arena, self.elapsed, self.round, target)
                if self.arena.collidepoint(shot.position))

    def update(self, dt):
        self.app.session.play_time += dt
        self.elapsed += dt
        self.portrait_time += dt
        if self.phase == "aim" and self.elapsed >= self.aim_duration:
            self.strike(timeout=True)
        elif self.phase == "dodge":
            self.update_dodge(dt)

    def update_dodge(self, dt):
        if self.elapsed >= self.dodge_duration:
            if self.burn_turns:
                self.burn_turns -= 1
                damage = 2 * self.ranks["spreading_fire"]
                self.enemy_hp -= damage
                if self.enemy_hp <= 0:
                    self.finish()
                    return
                self.notice = f"餘火蔓延造成 {damage} 點灼燒傷害。"
            else:
                self.notice = "反擊結束。選擇下一步行動。"
            self.phase = "command"
            self.round += 1
            return
        inputs = self.app.input
        direction = pygame.Vector2(int(inputs.held("right")) - int(inputs.held("left")),
                                   int(inputs.held("down")) - int(inputs.held("up")))
        if direction.length_squared():
            self.heart += direction.normalize() * (self.heart_speed * dt)
            inner = self.arena.inflate(-32, -32)
            self.heart.x = min(inner.right - 1, max(inner.left, self.heart.x))
            self.heart.y = min(inner.bottom - 1, max(inner.top, self.heart.y))
        if self.chase_target is None and self.elapsed >= 1.12:
            self.chase_target = self.heart.copy()
        self.invulnerable = max(0, self.invulnerable - dt)
        if not self.invulnerable and any(self.heart.distance_squared_to(point) < self.hit_radius ** 2 for point in self.projectiles()):
            if self.ward_available:
                self.ward_available = False
                self.invulnerable = self.invulnerability_duration
                self.notice = "北國信物抵銷了本回合的第一次傷害。"
                return
            player = self.app.session.player
            defense = player.defense + self.defense_bonus + (3 if self.ironwall else 0)
            if player.hp <= player.max_hp * .3:
                defense += self.ranks["survival_instinct"]
            player.hp = max(0, player.hp - max(1, self.opponent.damage - defense))
            self.app.audio.play("hurt")
            self.app.dirty = True
            self.invulnerable = self.invulnerability_duration
            if player.hp == 0:
                from scenes.death import DeathScene
                self.app.stack.replace(DeathScene(self.app))

    def draw_enemy(self, canvas):
        p = self.app.paint
        frame = 0 if self.app.reduced_motion else int(self.portrait_time / .125) % len(self.portraits)
        portrait = self.portraits[frame]
        bottom = 466 if self.enemy == "king" else 454
        canvas.blit(portrait, portrait.get_rect(midbottom=(960, bottom)))
        level = f" Lv.{self.enemy_level}" if self.enemy_level is not None else ""
        p.center_text(canvas, f"{self.opponent.name}{level}  ·  {self.opponent.title}", 960, 479, 26)
        pygame.draw.rect(canvas, "#382c28", (850, 518, 220, 7))
        pygame.draw.rect(canvas, T.ERROR, (850, 518, round(220 * self.enemy_hp / self.opponent.hp), 7))

    def draw_status(self, canvas):
        p = self.app.paint
        player = self.app.session.player
        name = p.ellipsize(player.name, 185, 29, pixel=True)
        p.text(canvas, f"{name}  ·  等級 {player.level:02d}", (168, 808), 29, pixel=True)
        if player.hp <= player.max_hp * .3:
            status, color = "生命值偏低", T.ERROR
        else:
            status, color = "狀態良好", SOFT
        p.text(canvas, status, (510, 814), 20, color)
        draw_health(p, canvas, player)

    def draw_shot(self, canvas, shot):
        x, y = map(round, shot.position)
        if shot.warning:
            pygame.draw.circle(canvas, T.GOLD, (x, y), 11, 2)
        elif shot.art in PROJECTILE_ART:
            angle = 0 if shot.art in ("hammer", "sword_upright") else round(shot.angle / 15) % 24 * 15
            key = shot.art, angle
            if key not in self.projectile_sprites:
                name, base_angle, size = PROJECTILE_ART[shot.art]
                source = self.app.paint.image(name, "battle")
                sprite = pygame.transform.scale(pygame.transform.rotate(source, base_angle), size)
                self.projectile_sprites[key] = pygame.transform.rotate(sprite, -angle)
            sprite = self.projectile_sprites[key]
            canvas.blit(sprite, sprite.get_rect(center=(x, y)))
        elif shot.art == "wave":
            color = "#f2ad61" if self.enemy == "royal_hammer" else "#c8cfeb"
            ends = pygame.Vector2(16, 0).rotate(shot.angle + 90)
            pygame.draw.line(canvas, color, shot.position - ends, shot.position + ends, 5)
            pygame.draw.circle(canvas, T.TEXT, (x, y), 3)
        elif shot.art == "cross":
            color = "#e6c680" if self.enemy == "trial_guardian" else "#f57e55"
            pygame.draw.line(canvas, color, (x - 9, y), (x + 9, y), 4)
            pygame.draw.line(canvas, color, (x, y - 9), (x, y + 9), 4)
        elif shot.art == "stone":
            points = ((x - 9, y - 5), (x + 2, y - 10), (x + 10, y - 2), (x + 6, y + 8), (x - 6, y + 7))
            pygame.draw.polygon(canvas, "#aaa093", points)
            pygame.draw.polygon(canvas, "#5f514a", points, 2)
        else:
            pygame.draw.polygon(canvas, "#ee7340", ((x, y - 11), (x + 8, y + 4), (x, y + 9), (x - 8, y + 4)))
            pygame.draw.circle(canvas, "#f9d184", (x, y + 2), 3)

    def draw_phase(self, canvas):
        p = self.app.paint
        p.panel(canvas, self.dialogue_box, T.TEXT, "#141112")
        pygame.draw.rect(canvas, RULE, self.dialogue_box.inflate(-12, -12), 1)
        if self.phase == "aim":
            aim_text = "破甲重擊　游標進入金色區域時按 Enter" if self.power_strike else "游標進入金色區域時按 Enter／攻擊鍵"
            p.center_text(canvas, aim_text, 960, 594, 28)
            p.panel(canvas, self.aim_bar, RULE, "#2b2220")
            width = round(self.aim_bar.w * 2 * self.timing_window)
            pygame.draw.rect(canvas, T.GOLD, self.aim_bar.inflate(width - self.aim_bar.w, -4))
            x = self.aim_bar.x + round(self.aim_bar.w * self.elapsed / self.aim_duration)
            pygame.draw.rect(canvas, T.TEXT, (x - 3, self.aim_bar.y - 7, 6, 50))
        elif self.phase == "dodge":
            p.wrap(canvas, self.notice, (208, 583), 372, 24)
            p.panel(canvas, self.arena, T.TEXT, T.BG)
            p.text(canvas, self.attack_name, (1340, 593), 24, T.GOLD)
            p.text(canvas, "方向鍵／移動鍵躲避", (1340, 640), 21, T.TEXT)
            p.text(canvas, f"剩餘 {max(0, self.dodge_duration - self.elapsed):.1f} 秒", (1340, 686), 23, T.MUTED)
            clip = canvas.get_clip()
            canvas.set_clip(clip.clip(self.arena.inflate(-4, -4)))
            for shot in self.shots():
                self.draw_shot(canvas, shot)
            canvas.set_clip(clip)
            if self.invulnerable == 0 or self.app.reduced_motion or int(self.invulnerable * 24) % 2 == 0:
                draw_heart(canvas, self.heart)
        elif self.phase in ("act", "item", "skill"):
            if self.phase == "act":
                labels = self.action_options()
            elif self.phase == "skill":
                labels = [f"{skill.name} × {self.skill_uses[skill.id]}" for skill in self.learned_talents()] + ["返回"]
            else:
                bag = self.app.session.inventory
                labels = [f"{item_name(item)} × {bag.get(item, 0)}" for item in self.item_options()] + ["返回"]
            p.text(canvas, self.notice or "選擇你的行動。", (211, 587), 30)
            for i, (rect, label) in enumerate(zip(self.option_buttons(), labels)):
                p.button(canvas, rect, label, i == self.choice, size=26)
        else:
            p.text(canvas, "＊", (207, 580), 42, T.GOLD)
            p.wrap(canvas, self.notice, (275, 590), 1375, 34)
            p.right_text(canvas, "選擇你的行動", 1700, 714, 22)

    def render(self, canvas):
        p = self.app.paint
        canvas.blit(self.background, (0, 0))
        p.icon(canvas, "battle-flame.svg", (168, 58))
        p.text(canvas, "制衡老王", (200, 48), 30, pixel=True)
        pygame.draw.line(canvas, RULE, (358, 71), (422, 71))
        p.text(canvas, map_name(self.app.session), (442, 53), 23, T.MUTED)
        turn = f"第 {self.round:02d} 回合" if self.round else "敵方先攻"
        p.right_text(canvas, turn, 1752, 53, 24)
        self.draw_enemy(canvas)
        self.draw_phase(canvas)
        self.draw_status(canvas)
        for i, (rect, (label, description, icon)) in enumerate(zip(self.commands, self.labels)):
            selected = i == self.selection and self.phase == "command"
            p.panel(canvas, rect, T.GOLD if selected else RULE, SELECTED if selected else "#191410")
            p.icon(canvas, icon, (rect.x + 37, rect.y + 31))
            if selected:
                x, y = rect.x + 17, rect.centery
                pygame.draw.polygon(canvas, T.GOLD, ((x, y - 7), (x + 11, y), (x, y + 7)))
            p.text(canvas, label, (rect.x + 120, rect.y + 23), 40, T.GOLD if selected else T.TEXT, pixel=True)
            p.right_text(canvas, description, rect.right - 32, rect.y + 38, 22, T.MUTED)
        p.text(canvas, "← → 選擇    Enter 確認    Esc 返回／暫停", (168, 1010), 21, T.MUTED)
        if self.skill_uses and self.phase == "command":
            key = self.app.settings.keys["skill"].upper()
            p.button(canvas, self.skill_button, f"{key} 戰鬥天賦", size=20)
        p.right_text(canvas, "敵方回合" if self.phase == "dodge" else "你的回合", 1752, 1010, 21, T.GOLD)
