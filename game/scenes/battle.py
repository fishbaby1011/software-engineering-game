import math
from dataclasses import dataclass, replace
from random import choice, randint

import pygame

from core.scenes import Scene
from domain.items import (
    BATTLE_POTIONS, EQUIPMENT_SLOTS, FLOWER, IRON_POTION,
    equipped_in, heal_with_potion, item_name, remove_items,
)
from domain.session import MAX_GOLD, RELIC_BONUS
from domain.talents import ACTIVE_TALENTS, TALENTS, talent_rank
from scenes.common import PauseScene
from systems.attacks import ATTACKS, KING_SECOND_STAGE, RANDOM_MOVES, CaptainAttack, KingShadows
from systems.encounters import restart_cooldown
from ui import theme as T
from ui.hazards import HazardArt, draw_heart, king_portrait, tint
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


def draw_health(paint, canvas, player, y=807):
    value = paint.text_image(f"{player.hp} / {player.max_hp}", 32, T.TEXT, True)
    canvas.blit(value, (1752 - value.get_width(), y))
    bar = pygame.Rect(0, y + 4, 306, 31)
    bar.right = min(1614, 1752 - value.get_width() - 24)
    paint.text(canvas, "HP", (bar.x - 70, y + 3), 27)
    paint.panel(canvas, bar, RULE, "#392823")
    color = "#ef857d" if player.hp <= player.max_hp * .3 else T.GOLD
    for i in range(10):
        filled = min(1, max(0, player.hp * 10 / player.max_hp - i))
        if filled:
            pygame.draw.rect(canvas, color, (bar.x + 6 + i * 30, bar.y + 6, max(1, round(26 * filled)), 20))


SWEEP_SECONDS = 1.1
AIM_SECONDS = SWEEP_SECONDS * 4
STRONG_ZONE, GRAZE_ZONE = .09, .33


def power_position(elapsed):
    """The needle runs from side to side; .5 is the centre of the bar."""
    return 1 - abs(1 - elapsed / SWEEP_SECONDS % 2)


def draw_power_bar(canvas, rect, position, strong=STRONG_ZONE):
    rect = pygame.Rect(rect)
    pygame.draw.rect(canvas, "#292019", rect)
    for half, color in ((GRAZE_ZONE, "#543c25"), (strong, "#9f7237"), (strong / 3, T.GOLD)):
        width = round(rect.w * half * 2)
        pygame.draw.rect(canvas, color, (rect.centerx - width // 2, rect.y + 5, width, rect.h - 10))
    pygame.draw.line(canvas, T.BG, (rect.centerx, rect.y + 5), (rect.centerx, rect.bottom - 6))
    pygame.draw.rect(canvas, RULE, rect, 1)
    x = rect.x + round(rect.w * position)
    pygame.draw.rect(canvas, T.BG, (x - 4, rect.y - 5, 8, rect.h + 10))
    pygame.draw.rect(canvas, "#fff1d4", (x - 3, rect.y - 4, 6, rect.h + 8))


@dataclass(frozen=True)
class Opponent:
    name: str
    title: str
    hp: int
    damage: int
    reward: int
    can_spare: bool = False
    opening: str = "command"  # "command": player first, "attack": ambush, "intro": enemy first after START
    can_flee: bool = False  # Enemies that can be spared can always be left.


ROAMING_ENEMIES = {
    "ruins_scout": Opponent("遺跡長槍兵", "持長槍巡守的士兵", 20, 3, 8, True, "attack"),
    "ruins_archer": Opponent("遺跡弓手", "擅長從遠處攻擊", 20, 3, 11, True, "intro"),
    "ruins_swordsman": Opponent("遺跡劍士", "手持舊劍的巡邏士兵", 20, 3, 14, True),
    "royal_hammer": Opponent("皇城戰槌兵", "以重槌壓制對手的士兵", 20, 3, 12, True),
}
OPPONENTS = {
    "captain": Opponent("隊長", "不肯退讓的守門人", 80, 5, 30, can_flee=True),
    "trial_guardian": Opponent("地牢守護者", "保護弒王之刃的雙生守衛", 120, 7, 38, opening="intro"),
    "king": Opponent("老王", "不肯退讓的守門人", 150, 8, 80, opening="intro"),
    **ROAMING_ENEMIES,
}
# The second stage keeps the prototype's 24 : 32 split of the king's health.
KING_SECOND_STAGE_HP = 86
KING_SHIFT = (
    ("「父王！我將為了你獻上自己。」", "「回來！」"),
    ("「懲戒神都之敵，", "　神都將再次偉大！」"),
    ("百年來的恩怨，", "將在此時、此地畫上句號。"),
)


@dataclass(frozen=True)
class Script:
    label: str
    opening: tuple
    recovering: str
    counter: str
    observe: tuple
    victory: tuple


SCRIPTS = {
    "ruins_scout": Script(
        "長矛", ("遺跡長槍兵擋住了去路。", "現在，輪到你採取行動。"), "重新蓄勢中",
        "長槍兵正在收回長矛，現在是反擊的機會。",
        ("長槍兵會依序使出鎖定突刺、突刺與橫掃、落矛波。", "留意瞄準線，提前找出攻擊間的空隙。"),
        ("你抓住破綻，揮出決定性的一擊。", "長槍兵放下長矛，讓開了道路。")),
    "royal_hammer": Script(
        "敵人二", ("皇城戰槌兵擋住了去路。", "現在，輪到你採取行動。"), "重新舉槌中",
        "戰槌兵正重新舉槌，現在是反擊的機會。",
        ("戰槌兵會落槌、放出震波，也會改變出手的快慢。", "槌頭停住時，真正的攻擊可能還沒到。"),
        ("戰槌兵放下了手中的武器。", "守衛退開，前方的路已經打開。")),
    "ruins_archer": Script(
        "敵人三", ("遺跡弓手攔住了去路。", "每回合即時抽出一種箭招。移動愛心閃避，撐到倒數結束再反擊。"), "重新搭箭中",
        "弓手正忙著搭箭，現在是反擊的機會。",
        ("弓手有四種箭招：箭雨、圓環、擴散、動態追蹤。", "每回合隨機抽一招，撐到倒數結束即可反擊。"),
        ("攻擊命中，遺跡弓手的身影逐漸淡去。", "箭矢落地，前方的通道已經清空。")),
    "ruins_swordsman": Script(
        "敵人四", ("遺跡劍士攔住了去路。", "劍士拔劍出鞘，四角也開始聚起劍氣。"), "收劍回防中",
        "劍士收劍回防，現在是反擊的機會。",
        ("遺跡劍士正在觀察你的動作。", "每回合抽一招，四角也會連發三波劍氣。"),
        ("攻擊命中，遺跡劍士的身影逐漸淡去。", "劍氣消散了，前方的通道已經清空。")),
    "captain": Script(
        "BOSS 01", ("隊長擋住了去路。", "他舉起盾牌，一步步朝你逼近。"), "",
        "準備好後，選擇 FIGHT 反擊。",
        ("隊長會依序使出盾壓・五連刺、夾擊・六列飛刀、四角・鎖定突刺。", "觀察紅色預警，找出攻擊之間的空隙。"),
        ("你躲過了所有階段的攻勢。", "隊長倒下了，地窖的入口就在前方。")),
    "trial_guardian": Script(
        "BOSS 02", ("地牢守護者攔住了去路。", "留意十字架和長槍的預告，閃過攻擊後再抓準時機反擊。"), "露出破綻",
        "地牢守護者露出了破綻，現在是反擊的機會。",
        ("地牢守護者依序使用墜十字、裂網雙擊、旋十字彈幕。", "藍色虛線是長槍的預告；裂網要等第二擊才會造成傷害。"),
        ("你擊敗了地牢守護者。", "十字架停止轉動，地牢重歸寂靜。")),
    "king": Script(
        "BOSS", ("老王攔住了去路。", "先躲過折返的斧頭與中央旋劍，再抓住時機反擊。"), "露出破綻",
        "老王露出了破綻，現在是反擊的機會。",
        ("老王依序使用{moves}。", "別停在角落。留意斧頭與橫移斧風，抓準時機從缺口閃過。"),
        ("你擊敗了老王。", "斧聲停了，王座沉默下來。")),
}
# Art file and number of animation frames laid out in a row.
PORTRAITS = {
    "ruins_scout": ("spearman", 1),
    "ruins_swordsman": ("swordsman-ready", 1),
    "royal_hammer": ("hammer", 4),
    "captain": ("captain-knight", 1),
    "trial_guardian": ("trial_guardian", 4),
}


class BattleScene(Scene):
    name = "battle"
    labels = (("FIGHT", "戰鬥", "battle-swords.svg"), ("ACT", "行動", "battle-action.svg"),
              ("ITEM", "道具", "battle-bag.svg"))
    commands = tuple(pygame.Rect(168 + i * 540, 884, 508, 104) for i in range(3))
    dialogue_box = pygame.Rect(168, 552, 1584, 220)
    start_button = pygame.Rect(704, 884, 512, 104)
    power_box = pygame.Rect(520, 404, 880, 226)
    power_bar = pygame.Rect(572, 494, 776, 40)
    strike_button = pygame.Rect(1128, 556, 220, 50)
    pause_button = pygame.Rect(1580, 994, 180, 48)
    skill_button = pygame.Rect(1092, 997, 318, 48)
    good_timing = .11
    result_seconds = .85
    # Ignore the key press that opened the power bar when it is tapped twice.
    aim_guard = .25

    def __init__(self, app, enemy, on_clear=None):
        super().__init__(app)
        session = app.session
        self.enemy = enemy
        self.roaming = enemy in ROAMING_ENEMIES
        self.music = None if self.roaming else "boss"
        self.opponent = OPPONENTS[enemy]
        self.script = SCRIPTS[enemy]
        self.enemy_level = None
        if self.roaming:
            player_level = session.player.level
            self.enemy_level = randint(max(1, player_level - 1), player_level + 2)
            levels_above_base = self.enemy_level - 1
            self.opponent = replace(self.opponent, hp=self.opponent.hp + 10 * levels_above_base,
                                    damage=self.opponent.damage + 2 * levels_above_base)
        self.enemy_hp = self.opponent.hp
        self.on_clear = on_clear
        self.round = 1
        self.stage = 1
        self.shift_page = None  # King only: the closing lines of his first form still to show.
        self.after_shift = None
        self.move_index = 0
        self.attack = None
        self.phase = "intro" if self.opponent.opening == "intro" else "command"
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
        gear = [item for slot in EQUIPMENT_SLOTS if (item := equipped_in(session, slot))]
        self.damage_factor = math.prod(item.damage for item in gear)
        self.attack_bonus = sum(item.attack for item in gear) + self.ranks["blade_polish"]
        self.defense_bonus = sum(item.defense for item in gear)
        self.timing_window = self.good_timing + sum(item.timing for item in gear) + .015 * self.ranks["precision"]
        self.speed_factor = math.prod(item.speed for item in gear) * (1 + .05 * self.ranks["light_step"])
        self.hit_radius = 22 * math.prod(item.hitbox for item in gear)
        self.invulnerability_bonus = sum(item.invulnerability for item in gear)
        self.gold_percent = 100 + sum(item.gold_percent - 100 for item in gear)
        self.has_ward = any(item.ward for item in gear)
        self.ward_available = False
        self.ironwall = False
        self.goal = None
        self.dragging = False
        self.took_damage = False
        self.last_hit = None
        self.result = None
        self.outcome = None
        self.reward_text = ""
        self.notice = ""
        self.lines = self.script.opening
        self.background = battle_background(app.paint)
        self.art = HazardArt(app.paint, app.reduced_motion)
        self.field = None
        self.portrait_time = 0
        self.portraits = {}

    @property
    def strong_zone(self):
        """Half-width of the high-damage zone, including gear and talents."""
        return STRONG_ZONE + self.timing_window - self.good_timing

    @property
    def heart_speed(self):
        return self.attack.speed * self.speed_factor

    @property
    def dodge_duration(self):
        return self.attack.duration

    @property
    def strikes_first(self):
        return self.opponent.opening != "command"

    def enter(self):
        if self.opponent.opening == "attack":
            self.start_dodge("長槍兵搶先出手！")

    def moves(self):
        return KING_SECOND_STAGE if self.stage == 2 else ATTACKS[self.enemy]

    def start_dodge(self, message="", move=None):
        """Begin an enemy turn. When the enemy opens, each of its attacks starts a new round."""
        if self.shift_page is not None:
            self.begin_shift(lambda: self.start_dodge(message, move))
            return
        if self.strikes_first and self.attack is not None:
            self.round += 1
        moves = self.moves()
        if move is None:
            move = choice(moves) if self.enemy in RANDOM_MOVES else moves[self.move_index % len(moves)]
        self.move_index += 1
        self.attack = move(self.round)
        self.notice = message
        self.phase = "dodge"
        self.elapsed = 0
        self.invulnerable = 0
        self.ward_available = self.has_ward
        self.took_damage = False
        self.last_hit = None
        self.goal = None
        self.dragging = False
        if self.enemy == "ruins_scout":
            self.app.audio.play("spear")

    def hurt_enemy(self, damage):
        self.enemy_hp = max(0, self.enemy_hp - damage)
        if self.enemy == "king" and self.stage == 1 and self.enemy_hp <= KING_SECOND_STAGE_HP:
            self.stage = 2
            self.move_index = 0
            self.shift_page = 0 if self.enemy_hp else None

    def begin_shift(self, resume):
        """Let the king speak before his second form takes over."""
        self.phase = "shift"
        self.elapsed = 0
        self.lines = KING_SHIFT[0]
        self.after_shift = resume

    def next_shift_page(self):
        self.elapsed = 0
        self.shift_page += 1
        if self.shift_page < len(KING_SHIFT):
            self.lines = KING_SHIFT[self.shift_page]
            if self.shift_page == 1:
                self.app.audio.play("heavy")
        else:
            self.shift_page = None
            self.after_shift()

    def finish(self, result="defeated"):
        """Settle the rewards and show the closing dialogue."""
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
        points = levels
        if self.roaming:
            restart_cooldown(session)
        else:
            session.boss_results[self.enemy] = result
            session.player.skill_points += 1
            points += 1
        self.app.dirty = True
        rewards = [f"經驗 +{self.opponent.reward}", f"金幣 +{gold}"]
        if levels:
            rewards.append(f"升至等級 {player.level:02d}，HP 上限 +{hp_gain}")
        if points:
            rewards.append(f"天賦點 +{points}")
        self.reward_text = "　".join(rewards)
        self.outcome = result
        self.lines = (self.script.victory if result == "defeated"
                      else (f"{self.opponent.name}聽進了你的話。", "對手放下武器，讓開了去路。"))
        self.phase = "win"
        self.elapsed = 0

    def close(self):
        self.app.stack.pop()
        if self.on_clear is not None:
            self.on_clear()

    def leave(self):
        """Return to the map without a result."""
        if self.roaming:
            restart_cooldown(self.app.session)
            self.app.dirty = True
        self.app.stack.pop()
        self.app.toast("已退出戰鬥。")

    def skip(self):
        """Developer key: leave any fight. A settled fight closes normally."""
        if self.phase == "win":
            self.close()
        else:
            self.leave()

    def win_now(self):
        """Developer key: settle the fight as a victory."""
        if self.phase != "win":
            self.enemy_hp = 0
            self.finish()

    def strike(self, timeout=False):
        player = self.app.session.player
        power = player.attack + self.attack_bonus + (RELIC_BONUS if self.app.session.flags.get("relic_obtained") else 0)
        offset = 1 if timeout else abs(power_position(self.elapsed) - .5)
        # The prototype's 8 : 5 : 2 : 0 ladder, scaled so a perfect hit keeps its approved 1.5 times damage.
        if offset <= self.strong_zone / 3:
            label, ratio = "完美命中", 1.5
        elif offset <= self.strong_zone:
            label, ratio = "強力命中", 1.5 * 5 / 8
        elif offset <= GRAZE_ZONE:
            label, ratio = "擦中", 1.5 * 2 / 8
        else:
            label, ratio = "時機已過" if timeout else "攻擊落空", 0
        damage = round(power * ratio * self.damage_factor)
        critical = offset <= self.strong_zone
        if critical:
            damage += 2 * self.ranks["battle_instinct"] + self.ranks["arcane_lessons"]
        if damage:
            if self.power_strike or self.round <= self.armor_break_until:
                damage += 3 * self.ranks["armor_break"]
            if self.power_strike:
                self.armor_break_until = self.round + 2
        if not timeout:
            self.app.audio.play("heavy" if critical else "attack")
        self.power_strike = False
        self.hurt_enemy(damage)
        self.result = label, damage, 0 if timeout else power_position(self.elapsed)
        self.phase = "result"
        self.elapsed = 0

    def select_command(self):
        self.choice = 0
        self.elapsed = 0
        self.phase = ("aim", "act", "item")[self.selection]
        self.notice = "沒有可用的藥水。" if self.phase == "item" and not self.item_options() else ""

    def select_option(self):
        if self.phase == "skill":
            self.use_talent()
            return
        if self.phase == "item":
            self.use_battle_item()
            return
        action = self.action_options()[self.choice]
        if action == "觀察":
            moves = "、".join(move.name for move in self.moves())
            self.notice = "\n".join(self.script.observe).format(moves=moves)
        elif action == "交涉":
            self.persuasion += 1
            if self.opponent.can_spare and self.persuasion >= 2:
                self.finish("spared")
            else:
                self.start_dodge(f"{self.opponent.name}仍守著去路。")
        elif action == "逃跑":
            self.leave()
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
            self.hurt_enemy(damage)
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

    def item_options(self):
        bag = self.app.session.inventory
        return tuple(item for item in BATTLE_POTIONS if bag.get(item))

    def action_options(self):
        escape = ("逃跑",) if self.opponent.can_spare or self.opponent.can_flee else ()
        flower = (item_name(FLOWER),) if self.app.session.inventory.get(FLOWER) else ()
        return ("觀察", "交涉", *escape, *flower, "返回")

    def option_labels(self):
        if self.phase == "act":
            return self.action_options()
        if self.phase == "skill":
            return (*(f"{skill.name} × {self.skill_uses[skill.id]}" for skill in self.learned_talents()), "返回")
        bag = self.app.session.inventory
        return (*(f"{item_name(item)} × {bag[item]}" for item in self.item_options()), "返回")

    def option_buttons(self):
        return tuple(pygame.Rect(211 + i * 302, 673, 274, 57) for i in range(len(self.option_labels())))

    def arena(self):
        """The dodge arena on the canvas."""
        width, height = (round(side * self.attack.scale) for side in self.attack.size)
        return pygame.Rect(960 - width // 2, 440 + (434 - height) // 2, width, height)

    def handle(self, event):
        inputs = self.app.input
        if inputs.pressed(event, "cancel") and self.phase in ("act", "item", "skill"):
            self.back_to_commands()
            return
        click = event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
        point = self.app.viewport.point(event.pos) if click else None
        confirm = inputs.pressed(event, "confirm")
        if self.phase == "win":
            if confirm or click or inputs.pressed(event, "cancel") or inputs.pressed(event, "attack"):
                self.close()
            return
        if inputs.pressed(event, "menu") or inputs.pressed(event, "cancel"):
            self.app.stack.push(PauseScene(self.app))
            return
        if self.phase == "shift":
            if confirm or click or inputs.pressed(event, "attack"):
                self.next_shift_page()
            return
        direction = int(inputs.pressed(event, "right")) - int(inputs.pressed(event, "left"))
        if self.phase == "intro":
            if confirm or inputs.pressed(event, "attack") or (click and self.start_button.collidepoint(point)):
                self.start_dodge()
        elif self.phase == "command":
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
        elif self.phase == "aim":
            space = (event.type == pygame.KEYDOWN and event.key == pygame.K_SPACE
                     and not getattr(event, "repeat", False))
            if self.elapsed >= self.aim_guard and (confirm or space or click or inputs.pressed(event, "attack")):
                self.strike()
        elif self.phase == "dodge":
            self.handle_pointer(event, point)

    def handle_pointer(self, event, point):
        if point is not None:
            if self.pause_button.collidepoint(point):
                self.app.stack.push(PauseScene(self.app))
                return
            self.dragging = self.arena().collidepoint(point)
        elif event.type == pygame.MOUSEMOTION and self.dragging:
            if not event.buttons[0]:
                self.dragging = False
                return
            point = self.app.viewport.point(event.pos)
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self.dragging = False
        if self.dragging and point is not None:
            self.goal = (pygame.Vector2(point) - self.arena().topleft) / self.attack.scale

    def update(self, dt):
        self.app.session.play_time += dt
        self.elapsed += dt
        self.portrait_time += dt
        if self.phase == "aim" and self.elapsed >= AIM_SECONDS:
            self.strike(timeout=True)
        elif self.phase == "result" and self.elapsed >= self.result_seconds:
            if self.enemy_hp:
                self.start_dodge()
            else:
                self.finish()
        elif self.phase == "dodge":
            self.update_dodge(dt)

    def update_dodge(self, dt):
        inputs = self.app.input
        direction = (int(inputs.held("right")) - int(inputs.held("left")),
                     int(inputs.held("down")) - int(inputs.held("up")))
        if any(direction):
            self.goal = None
        # Short steps keep fast weapons from skipping past the heart after a slow frame.
        while dt > 1e-9:
            step = min(dt, 1 / 30)
            dt -= step
            self.attack.advance(step, direction, self.speed_factor, self.goal)
            self.invulnerable = max(0, self.invulnerable - step)
            if not self.invulnerable:
                self.check_hit()
            if self.app.session.player.hp == 0:
                from scenes.death import DeathScene
                self.app.stack.replace(DeathScene(self.app))
                return
            if self.attack.time >= self.attack.duration - 1e-6:
                self.end_dodge()
                return

    def check_hit(self):
        token = self.attack.hit(22 - self.hit_radius)
        if not token:
            return
        self.attack.absorb(token)
        self.invulnerable = self.attack.safe_time + self.invulnerability_bonus
        if self.ward_available:
            self.ward_available = False
            self.last_hit = self.attack.heart.copy(), self.attack.time, "抵銷"
            return
        player = self.app.session.player
        defense = player.defense + self.defense_bonus + (3 if self.ironwall else 0)
        if player.hp <= player.max_hp * .3:
            defense += self.ranks["survival_instinct"]
        damage = max(1, self.opponent.damage - defense)
        player.hp = max(0, player.hp - damage)
        self.took_damage = True
        self.last_hit = self.attack.heart.copy(), self.attack.time, f"−{damage}"
        self.app.audio.play("hurt")
        self.app.dirty = True
        if self.app.dev.on("invincible"):
            player.hp = player.max_hp

    def end_dodge(self):
        name = self.attack.name
        opening = f"你撐過了「{name}」的攻擊。" if self.took_damage else f"你完美閃過了「{name}」。"
        self.lines = opening, self.script.counter
        if self.burn_turns:
            self.burn_turns -= 1
            damage = 2 * self.ranks["spreading_fire"]
            self.hurt_enemy(damage)
            if not self.enemy_hp:
                self.finish()
                return
            self.lines = opening, f"餘火蔓延造成 {damage} 點灼燒傷害。"
        if not self.strikes_first:
            self.round += 1
        lines = self.lines
        if self.shift_page is not None:
            self.begin_shift(lambda: self.await_command(lines))
        else:
            self.await_command(lines)

    def await_command(self, lines):
        self.lines = lines
        self.phase = "command"
        self.selection = 0
        self.elapsed = 0

    # Drawing --------------------------------------------------------------

    @property
    def compact(self):
        return self.phase in ("dodge", "aim", "result")

    def portrait(self):
        """Return the enemy picture for the current phase, scaled once and then cached."""
        height = 205 if self.compact else 328
        if self.enemy == "king":
            summoned = self.phase == "dodge" and isinstance(self.attack, KingShadows)
            stage = 1 if self.shift_page == 0 else self.stage
            key = stage, height, summoned
            if key not in self.portraits:
                self.portraits[key] = king_portrait(self.app.paint, stage, height, summoned)
            return self.portraits[key]
        if self.enemy == "ruins_archer":
            pose = "ready" if self.phase == "intro" else self.attack.portrait if self.phase == "dodge" else "idle"
            name, count = f"archer-{pose}", 1
        else:
            name, count = PORTRAITS[self.enemy]
        frame = 0 if self.app.reduced_motion else int(self.portrait_time / .125) % count
        key = name, frame, height
        if key not in self.portraits:
            art = self.app.paint.image(f"{name}.png", "battle")
            width = art.get_width() // count
            art = art.subsurface((frame * width, 0, width, art.get_height()))
            scale = min(520 / width, height / art.get_height())
            resize = pygame.transform.scale if scale >= 1 else pygame.transform.smoothscale
            self.portraits[key] = resize(art, (round(width * scale), round(art.get_height() * scale)))
        return self.portraits[key]

    def enemy_status(self):
        if self.enemy == "captain":
            return self.opponent.title
        if self.phase == "win":
            return "已擊敗" if self.outcome == "defeated" else "已退讓"
        if self.phase == "dodge":
            return "攻擊中"
        if self.phase == "shift":
            return "獻上自己" if self.shift_page == 0 else "先王降臨"
        if self.compact:
            return "你的攻擊"
        return self.script.recovering if self.attack is not None else "警戒中"

    def draw_enemy(self, canvas):
        p = self.app.paint
        portrait = self.portrait()
        if self.outcome == "defeated":
            portrait = portrait.copy()
            portrait.set_alpha(69)
        canvas.blit(portrait, portrait.get_rect(midbottom=(960, 300 if self.compact else 430)))
        level = f" Lv.{self.enemy_level}" if self.enemy_level is not None else ""
        health = f"{self.script.label}{level} / HP {self.enemy_hp} / {self.opponent.hp}"
        # The team asked for the spearman's name line to go while he attacks.
        named = not (self.enemy == "ruins_scout" and self.phase == "dodge")
        if self.phase == "dodge":
            name_y, health_y = 310, 354 if named else 326
        elif self.compact:
            name_y, health_y = 344, 312
        else:
            name_y, health_y = 482, 446
        p.center_text(canvas, health, 960, health_y, 21, T.GOLD, spacing=2)
        if named:
            name = p.text_image(self.opponent.name, 32, T.TEXT, True, 5)
            status = p.text_image(self.enemy_status(), 20, SOFT, spacing=2)
            width = name.get_width() + 18 + status.get_width()
            x = 960 - width // 2
            canvas.blit(name, (x, name_y))
            canvas.blit(status, (x + name.get_width() + 18, name_y + 8))
            for start in (x - 74, x + width + 18):
                pygame.draw.line(canvas, RULE, (start, name_y + 20), (start + 56, name_y + 20))

    def draw_status(self, canvas, y=807):
        p = self.app.paint
        player = self.app.session.player
        name = p.ellipsize(player.name, 185, 29, pixel=True)
        p.text(canvas, f"{name}  ·  等級 {player.level:02d}", (168, y + 1), 29, pixel=True)
        if player.hp <= player.max_hp * .3:
            status, color = "生命告急", T.ERROR
        else:
            status, color = "狀態良好", SOFT
        p.text(canvas, status, (510, y + 7), 20, color)
        draw_health(p, canvas, player, y)

    def draw_attack(self, canvas):
        p = self.app.paint
        attack, arena = self.attack, self.arena()
        captain = isinstance(attack, CaptainAttack)
        heading_y = arena.top - 39
        if captain:
            panel = pygame.Rect(280, 392, 1360, 508)
            p.panel(canvas, panel, T.TEXT, "#141112")
            pygame.draw.rect(canvas, RULE, panel.inflate(-12, -12), 1)
            heading_y = 408
            p.text(canvas, attack.name, (arena.x, heading_y), 26, T.GOLD, pixel=True)
            p.right_text(canvas, f"{attack.count} / {attack.total}", arena.right, heading_y + 3, 21)
            p.text(canvas, attack.cue, (arena.x, 862), 20, SOFT)
        else:
            title = p.text(canvas, f"本回合：{attack.name}", (arena.x - 5, heading_y), 22, T.GOLD, weight="medium")
            cue = attack.cue + ("　橫移斧風：穿過缺口" if getattr(attack, "has_sweeps", False) else "")
            p.text(canvas, cue, (title.right + 16, heading_y + 3), 19, SOFT)
        if self.field is None or self.field.get_size() != arena.size:
            self.field = pygame.Surface(arena.size).convert()
        field = self.field
        self.art.draw(attack, field)
        since_hit = attack.time - self.last_hit[1] if self.last_hit else 9
        color = tint("#ff5a5f", .55) if self.invulnerable else "#ff5a5f"
        draw_heart(field, attack.heart * attack.scale, 1.25 if attack.scale > 1 else 1, color)
        if self.last_hit:
            spot = self.last_hit[0] * attack.scale
            self.art.impact(field, spot, since_hit, "#ffb09a", .8)
            if since_hit < .8:
                rise = 0 if self.app.reduced_motion else since_hit * 34
                y = max(4, spot.y - 58 - rise)
                p.center_text(field, self.last_hit[2], min(arena.w - 40, max(40, spot.x)), y, 28, "#ffb09a", True)
        remaining = max(0, attack.duration - attack.time)
        clock = p.text_image(f"{remaining:.1f}s", 20, T.TEXT)
        spot = clock.get_rect(topright=(arena.w - 10, 8))
        field.fill("#110f12", spot.inflate(12, 4))
        field.blit(clock, spot)
        self.draw_ready(field)
        canvas.blit(field, arena)
        frame = arena.inflate(10, 10)
        pygame.draw.rect(canvas, "#ff8a80" if since_hit < .2 else T.TEXT, frame, 2)
        pygame.draw.rect(canvas, RULE, arena.inflate(2, 2), 1)
        pygame.draw.rect(canvas, T.GOLD, (arena.x, arena.bottom + 1, round(arena.w * remaining / attack.duration), 2))

    def draw_ready(self, field):
        """Announce the move, and anything the player's last action did, over the arena."""
        p = self.app.paint
        lines = []
        if self.attack.time < self.attack.prep:
            lines.append(("準備閃避", 26, True, T.GOLD))
        if self.notice and self.attack.time < 1.4:
            lines.append((self.notice, 21, False, T.TEXT))
        y = round(field.get_height() * .3)
        for value, size, pixel, color in lines:
            label = p.text_image(value, size, color, pixel, 4 if pixel else 0)
            rect = label.get_rect(midtop=(field.get_width() // 2, y))
            field.fill("#141112", rect.inflate(24, 8))
            field.blit(label, rect)
            y = rect.bottom + 12

    def draw_power(self, canvas):
        p = self.app.paint
        box = self.power_box
        p.panel(canvas, box, T.TEXT, "#141112")
        x = self.power_bar.x
        p.text(canvas, "破甲重擊" if self.power_strike else "力量條", (x, box.y + 18), 26, T.GOLD, pixel=True, spacing=3)
        p.text(canvas, "指針經過中央金色區時出手。越接近正中央，傷害越高。", (x, box.y + 53), 19, SOFT)
        position = self.result[2] if self.phase == "result" else power_position(self.elapsed)
        draw_power_bar(canvas, self.power_bar, position, self.strong_zone)
        text = "抓準時機出手" if self.phase == "aim" else f"{self.result[0]} · {self.result[1]} 傷害"
        p.text(canvas, text, (x, self.strike_button.y + 9), 23, T.GOLD)
        button = self.strike_button
        p.panel(canvas, button, T.GOLD, SELECTED)
        p.text(canvas, "出手", (button.x + 18, button.y + 10), 21, T.GOLD)
        p.right_text(canvas, "Enter / 空白鍵", button.right - 16, button.y + 14, 17, SOFT)

    def draw_dialogue(self, canvas):
        p = self.app.paint
        box = self.dialogue_box
        p.panel(canvas, box, T.TEXT, "#141112")
        pygame.draw.rect(canvas, RULE, box.inflate(-12, -12), 1)
        if self.phase in ("act", "item", "skill"):
            p.wrap(canvas, self.notice or "選擇你的行動。", (211, 574), 1490, 27)
            for i, (rect, label) in enumerate(zip(self.option_buttons(), self.option_labels())):
                p.button(canvas, rect, label, i == self.choice, size=26)
            return
        p.text(canvas, "＊", (207, 576), 42, T.GOLD)
        for i, line in enumerate(self.lines):
            p.text(canvas, line, (275, 580 + i * 58), 34, pixel=True, spacing=1)
        if self.phase == "win":
            p.text(canvas, self.reward_text, (275, 706), 24, T.GOLD)
            return
        if self.phase == "shift":
            return
        tag = ("方向鍵 / WASD / 觸控拖曳" if self.phase == "intro"
               else "把握反擊時機" if self.attack is not None else "選擇你的行動")
        p.right_text(canvas, tag, 1706, 718, 20, SOFT)

    def draw_commands(self, canvas):
        p = self.app.paint
        if self.phase in ("intro", "win", "shift"):
            rect = self.start_button
            p.panel(canvas, rect, T.GOLD, SELECTED)
            pygame.draw.rect(canvas, T.GOLD, rect.inflate(-10, -10), 1)
            x, y = rect.x + 24, rect.centery
            pygame.draw.polygon(canvas, T.GOLD, ((x, y - 9), (x + 14, y), (x, y + 9)))
            label, description = ("START", "開始戰鬥") if self.phase == "intro" else ("NEXT", "繼續前進")
            p.text(canvas, label, (rect.x + 56, rect.y + 24), 48, T.GOLD, pixel=True)
            p.right_text(canvas, description, rect.right - 28, rect.y + 38, 22, T.GOLD)
            return
        for i, (rect, (label, description, icon)) in enumerate(zip(self.commands, self.labels)):
            selected = i == self.selection
            p.panel(canvas, rect, T.GOLD if selected else RULE, SELECTED if selected else "#191410")
            p.icon(canvas, icon, (rect.x + 37, rect.y + 31))
            if selected:
                x, y = rect.x + 17, rect.centery
                pygame.draw.polygon(canvas, T.GOLD, ((x, y - 7), (x + 11, y), (x, y + 7)))
            p.text(canvas, label, (rect.x + 120, rect.y + 23), 40, T.GOLD if selected else T.TEXT, pixel=True)
            if i == 0 and self.attack is not None:
                description = "反擊"
            p.right_text(canvas, description, rect.right - 32, rect.y + 38, 22, T.MUTED)
        if self.skill_uses and self.phase == "command":
            key = self.app.settings.keys["skill"].upper()
            p.button(canvas, self.skill_button, f"{key} 戰鬥天賦", size=20)

    def render(self, canvas):
        p = self.app.paint
        canvas.blit(self.background, (0, 0))
        p.icon(canvas, "battle-flame.svg", (168, 58))
        p.text(canvas, "制衡老王", (200, 48), 30, pixel=True)
        pygame.draw.line(canvas, RULE, (358, 71), (422, 71))
        p.text(canvas, map_name(self.app.session), (442, 53), 23, T.MUTED)
        p.right_text(canvas, "戰鬥結束" if self.phase == "win" else f"第 {self.round:02d} 回合", 1752, 53, 24)
        self.draw_enemy(canvas)
        if self.phase == "dodge":
            self.draw_attack(canvas)
            pygame.draw.line(canvas, RULE, (168, 912), (1752, 912))
            self.draw_status(canvas, 938)
            p.text(canvas, "方向鍵 / WASD / 觸控拖曳", (168, 1006), 20, T.MUTED)
            p.right_text(canvas, "暫停戰鬥  Esc", 1752, 1006, 20, T.GOLD)
        elif self.compact:
            self.draw_power(canvas)
            pygame.draw.line(canvas, RULE, (168, 662), (1752, 662))
            self.draw_status(canvas, 698)
            p.right_text(canvas, "Esc 暫停", 1752, 764, 20, T.MUTED)
        else:
            self.draw_dialogue(canvas)
            self.draw_status(canvas)
            self.draw_commands(canvas)
            hint, turn = {
                "intro": ("Enter 開始戰鬥    Esc 暫停", "準備就緒"),
                "win": ("Enter 繼續", "戰鬥勝利" if self.outcome == "defeated" else "和平落幕"),
                "command": ("← → 選擇    Enter 確認    Esc 暫停", "你的回合"),
                "shift": ("Enter 繼續    Esc 暫停", "老王的形態改變"),
            }.get(self.phase, ("← → 選擇    Enter 確認    Esc 返回", "你的回合"))
            p.text(canvas, hint, (168, 1010), 21, T.MUTED)
            p.right_text(canvas, turn, 1752, 1010, 21, T.GOLD)
            if self.shift_page == 1 and self.elapsed < .9 and not self.app.reduced_motion:
                light = pygame.Surface(canvas.get_size())
                light.fill("#fff4dc")
                light.set_alpha(round(230 * (1 - self.elapsed / .9)))
                canvas.blit(light, (0, 0))
