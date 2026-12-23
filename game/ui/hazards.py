"""Draw enemy moves inside the battle arena, following the Figma battle prototypes."""
from functools import lru_cache, singledispatchmethod
import math

import pygame
from pygame import Vector2

from systems.attacks import (
    CENTER, CRACK, HEIGHT, WIDTH, ArcherAttack, ArrowHoming, ArrowRain, ArrowRing, ArrowSpread,
    Attack, CaptainAttack, CaptainShield, CaptainVolley, GuardianAttack, GuardianWeb, HammerAttack,
    KingAttack, KingHook, KingRockfall, KingShadows, KingSweep, KingThrust, KingWaves,
    SpearAttack, SwordAttack, SwordCross, SwordSpin, SwordSweep, clamp, mix, polar, unit,
)
from ui import theme as T


FLOOR = "#110f12"
HEART = ((2, 0), (5, 0), (5, 1), (8, 1), (8, 0), (11, 0), (11, 1), (13, 1), (13, 6), (12, 6), (12, 7), (11, 7),
         (11, 8), (10, 8), (10, 9), (9, 9), (9, 10), (8, 10), (8, 11), (7, 11), (7, 12), (6, 12), (6, 11), (5, 11),
         (5, 10), (4, 10), (4, 9), (3, 9), (3, 8), (2, 8), (2, 7), (1, 7), (1, 6), (0, 6), (0, 1), (2, 1))
TRAIL = 0, .035, .075, .12, .17, .23
STAGE_TINT = {1: "#aa5838", 2: "#427c9e"}


@lru_cache(maxsize=256)
def tint(color, opacity, floor=FLOOR):
    """Flatten a translucent colour onto the arena floor, which avoids per-frame alpha layers."""
    return pygame.Color(floor).lerp(pygame.Color(color), clamp(opacity, 0, 1))


def dashed(canvas, color, start, end, width=2, dash=8, gap=8):
    start, end = Vector2(start), Vector2(end)
    length = start.distance_to(end)
    if length < 1:
        return
    direction = (end - start) / length
    at = 0
    while at < length:
        pygame.draw.line(canvas, color, start + direction * at, start + direction * min(length, at + dash), width)
        at += dash + gap


def dashed_path(canvas, color, points, width=2, stride=2):
    """Dash a finely sampled path by skipping alternate groups of points."""
    for i in range(0, len(points) - stride, stride * 2):
        pygame.draw.lines(canvas, color, False, points[i:i + stride + 1], width)


def moved(points, position, angle=0, scale=1):
    return [Vector2(point).rotate(angle) * scale + position for point in points]


def draw_heart(canvas, position, scale=1, color="#ff5a5f"):
    unit_size = 34.6 / 13 * scale
    origin = Vector2(position) - Vector2(6.5, 6) * unit_size
    pygame.draw.polygon(canvas, color, [origin + Vector2(point) * unit_size for point in HEART])


class HazardArt:
    def __init__(self, paint, reduced_motion=False):
        self.paint = paint
        self.reduced_motion = reduced_motion
        self.sprites = {}
        self.floors = {}

    def sprite(self, canvas, name, size, position, angle=0, offset=None, alpha=1):
        """Blit art rotated clockwise around ``position``; ``offset`` is its unrotated top-left corner."""
        angle = round(angle / 3) * 3 % 360
        alpha = round(alpha * 10)
        key = name, size, angle, alpha
        if key not in self.sprites:
            if len(self.sprites) > 900:
                self.sprites.clear()
            image = pygame.transform.scale(self.paint.image(f"{name}.png", "battle"), size)
            image = pygame.transform.rotate(image, -angle) if angle else image
            if alpha < 10:
                image.set_alpha(round(alpha * 25.5))
            self.sprites[key] = image
        image = self.sprites[key]
        center = Vector2(position)
        if offset is not None:
            center += (Vector2(offset) + Vector2(size) / 2).rotate(angle)
        canvas.blit(image, image.get_rect(center=center))

    def floor(self, canvas, attack):
        stage = getattr(attack, "stage", 0)
        if not stage:
            canvas.fill(FLOOR)
            return
        if stage not in self.floors:
            small = pygame.Surface((108, 54))
            centre, edge = tint(STAGE_TINT[stage], .28), pygame.Color("#100d12")
            for x in range(108):
                for y in range(54):
                    distance = math.hypot((x / 108 - .5) / .63, (y / 54 - .58) / .63)
                    small.set_at((x, y), centre.lerp(edge, unit(distance)))
            floor = pygame.transform.smoothscale(small, (WIDTH, HEIGHT))
            line = tint(STAGE_TINT[stage], .3)
            pygame.draw.polygon(floor, line, [CENTER + Vector2(p) for p in ((0, -83), (83, 0), (0, 83), (-83, 0))], 1)
            for i in range(54):
                pygame.draw.circle(floor, line, CENTER + polar(i * 360 / 54, 112), 2)
            for x, y, angle in ((14, 14, 0), (WIDTH - 14, 14, 90), (WIDTH - 14, HEIGHT - 14, 180), (14, HEIGHT - 14, 270)):
                for path in (((0, 28), (0, 0), (28, 0)), ((6, 17), (6, 6), (17, 6))):
                    pygame.draw.lines(floor, tint(STAGE_TINT[stage], .78), False, moved(path, (x, y), angle), 2)
            self.floors[stage] = floor
        canvas.blit(self.floors[stage], (0, 0))

    def trail(self, canvas, points, color, width):
        """A tapering streak behind a moving weapon, newest point first."""
        if self.reduced_motion:
            return
        for i in range(len(points) - 2, -1, -1):
            newer, older = points[i], points[i + 1]
            length = newer.distance_to(older)
            if not .4 <= length <= 85:
                continue
            weight = 1 - i / (len(points) - 1)
            side = Vector2(older.y - newer.y, newer.x - older.x) * (width * (.24 + weight * .76) / length)
            pygame.draw.polygon(canvas, tint(color, weight * .4),
                                (older - side * .72, newer - side, newer + side, older + side * .72))
            pygame.draw.line(canvas, tint(color, .2 + weight * .55), older, newer, round(2 + weight * 5))

    def impact(self, canvas, point, age, color, size=1):
        if not 0 <= age < .53:
            return
        if self.reduced_motion:
            pygame.draw.circle(canvas, color, point, 26 * size, 3)
            return
        t = age / .53
        fade = tint(color, (1 - t) ** 1.35)
        radius = (10 + 73 * (1 - (1 - t) ** 2)) * size
        pygame.draw.circle(canvas, fade, point, radius, 3)
        for i in range(10):
            reach = (17 + t * (60 + i % 3 * 37)) * size
            pygame.draw.line(canvas, fade, point + polar(i * 36 + 14, reach - 9), point + polar(i * 36 + 14, reach + 10), 4)

    @singledispatchmethod
    def draw(self, attack: Attack, canvas):
        raise TypeError(f"No drawing for {type(attack).__name__}")

    @draw.register
    def draw_spears(self, attack: SpearAttack, canvas):
        self.floor(canvas, attack)
        for kind, path in attack.guides:
            color = "#79cff8" if kind == "sweep" else T.GOLD
            if kind == "sweep":
                pygame.draw.polygon(canvas, tint(color, .13), path)
            for start, end in zip(path, path[1:]):
                dashed(canvas, color, start, end, 2, 7, 5)
        if attack.target is not None:
            pygame.draw.polygon(canvas, T.GOLD, moved(((0, -18), (18, 0), (0, 18), (-18, 0)), attack.target), 2)
            for angle in range(0, 360, 90):
                pygame.draw.line(canvas, T.GOLD, attack.target + polar(angle, 16), attack.target + polar(angle, 24), 2)
        for spear in attack.spears:
            opacity = .55 if spear.ready else 1
            neck = spear.tip - polar(spear.angle, 9)
            pygame.draw.line(canvas, tint("#bf995f", opacity), spear.tail, neck, 5)
            pygame.draw.line(canvas, tint("#ffe0a7", opacity), spear.tail, neck, 1)
            head = moved(((0, 0), (-19, -7), (-15, 0), (-19, 7)), spear.tip, spear.angle)
            pygame.draw.polygon(canvas, tint("#ffe0a7", opacity), head)
            pygame.draw.polygon(canvas, tint("#ad7541", opacity), head, 1)

    @draw.register
    def draw_arrows(self, attack: ArcherAttack, canvas):
        self.floor(canvas, attack)
        getattr(self, {ArrowRain: "rain_paths", ArrowRing: "ring_paths"}.get(type(attack), "fan_paths"))(attack, canvas)
        clip = canvas.get_clip()
        areas = [clip]
        if isinstance(attack, ArrowRain):
            left, right = round(attack.safe_x - attack.shelter), round(attack.safe_x + attack.shelter)
            areas = [pygame.Rect(0, 0, max(0, left), HEIGHT), pygame.Rect(right, 0, max(0, WIDTH - right), HEIGHT)]
        for area in areas:
            canvas.set_clip(area)
            for arrow in attack.arrows:
                angle = arrow.velocity.as_polar()[1]
                self.sprite(canvas, "arrow", (8, 44), arrow.position, angle - 90)
        canvas.set_clip(clip)

    def rain_paths(self, attack, canvas):
        left, width = attack.safe_x - attack.shelter, attack.shelter * 2
        canvas.fill("#1a3037", (left, 2, width, HEIGHT - 4))
        for x in (left, left + width):
            dashed(canvas, "#86b4bd", (x, 2), (x, HEIGHT - 2), 3, 7, 7)
        if attack.time < attack.prep:
            for lane in attack.lanes:
                if abs(lane - attack.safe_x) > attack.shelter:
                    dashed(canvas, tint("#f4ac71", .55), (lane, 16), (lane, 72), 1, 6, 7)

    def ring_paths(self, attack, canvas):
        if not attack.warning and not attack.arrows:
            return
        opacity = .9 if attack.warning else .4
        size = attack.radius * 2
        self.sprite(canvas, "arrow-ring", (size, size), attack.ring, alpha=opacity)
        pygame.draw.circle(canvas, tint("#f4ac71", opacity), attack.ring, 8, 2)
        for angle in attack.angles(attack.ring_wave):
            dashed(canvas, tint("#f4ac71", .7 * opacity), attack.ring + polar(angle, 22),
                   attack.ring + polar(angle, attack.radius), 1, 6, 7)

    def fan_paths(self, attack, canvas):
        homing = isinstance(attack, ArrowHoming)
        origin = Vector2(WIDTH / 2, 14)
        canvas.fill("#f4ac71", (origin.x - 3, 11, 6, 6))
        for angle in attack.fan:
            direction = Vector2(math.sin(angle), math.cos(angle))
            distance = 180 if homing else min((WIDTH / 2 - 3) / max(abs(direction.x), 1e-6), (HEIGHT - 17) / direction.y)
            dashed(canvas, tint("#f4ac71", .78 if attack.time < attack.prep else .24), origin, origin + direction * distance)
        turning = [arrow for arrow in attack.arrows if (attack.steering(arrow) if homing else arrow.bounces)]
        if homing and turning:
            self.sprite(canvas, "homing-mark", (58, 58), attack.heart)
        for arrow in turning:
            pygame.draw.line(canvas, tint("#86b4bd", .76), arrow.position,
                             arrow.position - arrow.velocity.normalize() * 43, 2)

    @draw.register
    def draw_swords(self, attack: SwordAttack, canvas):
        self.floor(canvas, attack)
        blades = list(attack.blades())
        if isinstance(attack, SwordSpin):
            for i in range(0, 60, 2):
                start = polar(i * 6, blades[0].length / 2)
                pygame.draw.line(canvas, tint("#86b4bd", .6), blades[0].position + start,
                                 blades[0].position + start.rotate(6), 2)
        if attack.corners_lit:
            for corner in attack.corners:
                dashed(canvas, tint("#86b4bd", .55), corner, CENTER, 2, 7, 10)
                pygame.draw.polygon(canvas, "#b3e3f8", moved(((0, -7), (7, 0), (0, 7), (-7, 0)), corner))
        for blade in blades:
            if not blade.warning:
                continue
            x, y = blade.position
            if isinstance(attack, SwordSweep):
                top, bottom = y - blade.length / 2, y + blade.length / 2
                canvas.fill(tint("#86b4bd", .08), (0, top, WIDTH, blade.length))
                for edge in (top, bottom):
                    dashed(canvas, tint("#86b4bd", .48), (0, edge), (WIDTH, edge), 2, 9, 12)
            elif isinstance(attack, SwordCross):
                line = ((x, 0), (x, HEIGHT)) if blade.angle == 0 else ((0, y), (WIDTH, y))
                color = tint("#e1ad61" if blade.locked else "#86b4bd", .85)
                dashed(canvas, color, *line, 4, 8, 0 if blade.locked else 10)
        for blade in blades:
            size = round(blade.length * 9 / 28), round(blade.length)
            self.sprite(canvas, "spectral-blade", size, blade.position, blade.angle,
                        alpha=.34 if blade.warning else blade.alpha)
        for position, angle in attack.waves():
            self.sprite(canvas, "sword-wave", (96, 50), position, angle)

    @draw.register
    def draw_hammers(self, attack: HammerAttack, canvas):
        self.floor(canvas, attack)
        k = attack.scale
        width, height = attack.size
        for shot in attack.shots():
            position = shot.position * k
            if shot.warning:
                # Keep the whole marker visible when a hammer starts on the arena edge.
                position = Vector2(clamp(shot.position.x, 15, width - 15), clamp(shot.position.y, 15, height - 15)) * k
                pygame.draw.circle(canvas, tint(T.GOLD, .18), position, 15)
                pygame.draw.circle(canvas, T.GOLD, position, 15, 2)
            elif shot.art == "wave":
                pygame.draw.line(canvas, "#f2ad61", position - (0, 24), position + (0, 24), 7)
                pygame.draw.circle(canvas, T.TEXT, position, 4)
            else:
                # The hammer head sits at the bottom of the art and leads the swing.
                self.sprite(canvas, "hammer-falling", (44, 104), position, shot.angle - 90, (-22, -88))

    @draw.register
    def draw_captain(self, attack: CaptainAttack, canvas):
        k = attack.scale
        width, height = attack.size[0] * k, attack.size[1] * k
        canvas.fill("#100e10")
        for x in range(0, round(width) + 1, 40):
            pygame.draw.line(canvas, "#292021", (x, 0), (x, height))
        for y in range(0, round(height) + 1, 40):
            pygame.draw.line(canvas, "#292021", (0, y), (width, y))
        if isinstance(attack, CaptainShield):
            edge = attack.shield * k
            canvas.fill("#332623", (0, 181 * k, width, 69 * k))
            dashed(canvas, T.TEXT, (0, 180 * k), (width, 180 * k), 2, 12, 10)
            wall = pygame.Rect(0, edge - 61 * k, width, 61 * k)
            canvas.fill("#262021", wall)
            pygame.draw.rect(canvas, "#a48360", wall, 2)
            self.sprite(canvas, "captain-shield", (211, 86), (width / 2, edge - 31 * k))
        elif isinstance(attack, CaptainVolley):
            left, right = attack.left * k, width - attack.left * k
            canvas.fill("#221a1b", (0, 0, left, height))
            canvas.fill("#221a1b", (right, 0, width - right, height))
            for x in (left, right):
                dashed(canvas, "#a48360", (x, 0), (x, height), 2, 8, 8)
            self.sprite(canvas, "captain-sword", (76, 346), (left - 21 * k - 10, height / 2))
            self.sprite(canvas, "captain-shield", (172, 230), (right + 36 * k + 38, height / 2))
        for start, end, safe in attack.guides:
            if safe:
                box = pygame.Rect(start.x * k, (start.y - 16) * k, (end.x - start.x) * k, 32 * k)
                canvas.fill("#2b3627", box)
                for a, b in ((box.topleft, box.topright), (box.bottomleft, box.bottomright)):
                    dashed(canvas, "#b1cf92", a, b, 2, 8, 8)
            else:
                dashed(canvas, "#f88b81", start * k, end * k, 4, 10, 10)
        for weapon in attack.weapons:
            thickness = 26 if weapon.kind == "sword" else 10
            size = round(thickness * k), round(weapon.length * k)
            self.sprite(canvas, f"captain-{weapon.kind}", size, weapon.position * k, weapon.angle)

    @draw.register
    def draw_guardian(self, attack: GuardianAttack, canvas):
        self.floor(canvas, attack)
        for start, end in attack.lines:
            dashed(canvas, "#88caff", start, end, 3, 10, 8)
        if attack.web:
            left, full, live = attack.web
            width, height = GuardianWeb.web_size
            if full:
                canvas.blit(self.crack("#ff897d" if live else "#f4e4c9"), (left, 0))
            else:
                size = width - 48, round(height * .72)
                self.sprite(canvas, "guardian-crack", size, (left + width / 2, size[1] / 2))
        if attack.cross:
            position, angle = attack.cross
            self.sprite(canvas, "guardian-cross", (64, 92), position, angle)
        for tip, angle, length in attack.lances:
            size = round(length * .11), round(length)
            self.sprite(canvas, "guardian-spear", size, tip, angle + 90, (-size[0] / 2, 0))
        for name, orbs in (("guardian-rubble", attack.rocks), ("guardian-orb", attack.bullets)):
            for orb in orbs:
                self.sprite(canvas, name, (orb.radius * 2, orb.radius * 2), orb.position, orb.angle)

    def crack(self, color):
        if color not in self.sprites:
            rows = CRACK["rows"]
            art = pygame.Surface((CRACK["width"], len(rows)), pygame.SRCALPHA)
            for y, row in enumerate(rows):
                for start, end in zip(row[::2], row[1::2]):
                    art.fill(color, (start, y, end - start, 1))
            self.sprites[color] = pygame.transform.scale(art, GuardianWeb.web_size)
        return self.sprites[color]

    # The king's moves share the floor and wind walls, then draw their own weapon.
    @draw.register
    def draw_king(self, attack: KingAttack, canvas):
        self.floor(canvas, attack)
        weapon = {KingSweep: self.king_sweep, KingShadows: self.king_shadows, KingRockfall: self.king_rockfall,
                  KingThrust: self.king_thrust, KingWaves: self.king_waves}.get(type(attack), self.king_hook)
        weapon(attack, canvas)
        for sweep in attack.sweeps():
            self.wind_wall(sweep, attack.stage, canvas)

    def wind_wall(self, sweep, stage, canvas):
        color = "#ff9d5b" if stage == 1 else "#80c9fa"
        x = clamp(sweep.x, 0, WIDTH) if sweep.warning else sweep.x
        top, bottom = sweep.gap - sweep.half, sweep.gap + sweep.half
        for start, end in ((0, top), (bottom, HEIGHT)):
            if sweep.warning:
                canvas.fill(tint(color, .24), (x - 10, start, 20, end - start))
                dashed(canvas, color, (x, start), (x, end), 5, 8, 8)
                continue
            if not self.reduced_motion:
                back = -53 * sweep.direction
                pygame.draw.polygon(canvas, tint(color, .2), ((x, start), (x + back, start), (x + back * .6, (start + end) / 2),
                                                              (x + back, end), (x, end)))
            canvas.fill(tint(color, .42), (x - 15, start, 31, end - start))
            canvas.fill("#fff0d4", (x - 3, start, 6, end - start))
        if not sweep.warning:
            for y in (top, bottom):
                pygame.draw.polygon(canvas, color, moved(((0, -8), (8, 0), (0, 8), (-8, 0)), (x, y)))
                pygame.draw.polygon(canvas, "#fff0d4", moved(((0, -8), (8, 0), (0, 8), (-8, 0)), (x, y)), 2)

    def king_sweep(self, attack, canvas):
        t = attack.clock
        if not attack.active:
            return
        back = t >= 2.6
        arc = [Vector2(WIDTH / 2 + math.cos(a * math.pi / 60) * 414, 20 + math.sin(a * math.pi / 60) * (397 if back else 334))
               for a in range(61)]
        dashed_path(canvas, tint("#ed9364", .8 if t < .22 or back and t < 3.03 else .32), arc, 4, 1)
        axe = attack.axe_at(t)
        if attack.swinging:
            first = 3.03 if attack.returning else .22
            self.trail(canvas, [attack.axe_at(max(first, t - age)) for age in TRAIL], "#ff8744", 25)
        pygame.draw.line(canvas, tint("#8c6757", .65), attack.pivot, axe, 10)
        angle = math.degrees(math.atan2(*(axe - attack.pivot).yx))
        self.sprite(canvas, "king-axe-head", (70, 90), axe, angle - 123, (-35, -32), .6 if t < 0 else 1)
        if t >= 0 and not self.reduced_motion:
            for start, color, width in ((-57, tint("#db9c5c", .28), 14), (-44, tint("#ffe0a1", .75), 3)):
                points = [attack.center + polar(attack.blade_angle + start * i / 8, 91) for i in range(9)]
                pygame.draw.lines(canvas, color, False, points, width)
        blade = moved(((-36, -5), (-10, -5), (-10, -17), (0, -17), (0, -8), (74, -8), (96, 0), (74, 8), (0, 8),
                       (0, 17), (-10, 17), (-10, 5), (-36, 5)), attack.center, attack.blade_angle)
        pygame.draw.polygon(canvas, tint("#dce4d6", .54 if t < 0 else 1), blade)
        pygame.draw.polygon(canvas, "#765b54", blade, 3)
        pygame.draw.circle(canvas, "#efaa71", attack.center, 5)

    def king_shadows(self, attack, canvas):
        warning = False
        for age, lanes in attack.volleys():
            warning |= age < 0
            for x in lanes:
                if age < 0:
                    for y in range(66, HEIGHT, 19):
                        canvas.fill(tint("#ee8c6c", .28), (x - 20, y, 40, 9))
                else:
                    dashed(canvas, tint("#ee8c6c", .18), (x, 66), (x, HEIGHT), 13, 9, 10)
        for x in attack.minions:
            body = moved(((-24, 29), (-24, 4), (-14, -10), (14, -10), (24, 4), (24, 29), (12, 22), (0, 31), (-12, 22)), (x, 35))
            pygame.draw.polygon(canvas, "#483135", body)
            pygame.draw.polygon(canvas, "#cc947a", body, 3)
            pygame.draw.line(canvas, "#ffb081" if warning else "#e8c698", (x - 10, 42), (x + 10, 42), 4)
        for missile in attack.missiles():
            if not self.reduced_motion:
                pygame.draw.polygon(canvas, tint("#f16f53", .36), moved(((-13, -7), (-5, -41), (0, -68), (7, -43), (13, -7)), missile))
            shell = moved(((0, -23), (15, -6), (0, 22), (-15, -6)), missile)
            pygame.draw.polygon(canvas, "#db806b", shell)
            pygame.draw.polygon(canvas, "#ffd5b1", shell, 3)
            pygame.draw.polygon(canvas, "#fff0cc", moved(((0, -13), (4, -6), (0, 10), (-4, -6)), missile))

    def king_rockfall(self, attack, canvas):
        t = attack.clock
        rock = attack.rock_at(t)
        if rock:
            self.trail(canvas, [point for age in TRAIL if (point := attack.rock_at(t - age))], "#d57242", 18)
        for i, (at, point) in enumerate(attack.path[1:]):
            self.impact(canvas, point, t - at, "#ffe1a0" if i == 2 else "#e9945f", 1.5 if i == 2 else 1)
        if t < attack.path[-1][0]:
            for (_, start), (_, end) in zip(attack.path, attack.path[1:]):
                dashed(canvas, tint("#c78e67", .75 if t < .86 else .25), start, end, 3, 8, 10)
        if t < 1.4:
            swing = unit(t / .86)
            point = Vector2(568 + math.sin(swing * math.pi) * 60, -142 + swing * 144)
            name, size, offset = (("king-axe-head", (59, 76), (-29, -27)) if t >= .86
                                  else ("king-axe", (118, 260), (-79, -27)))
            self.sprite(canvas, name, size, point, swing * 128 - 44, offset)
        if rock:
            self.sprite(canvas, "king-rock", (48, 48), rock, t * 89)
        shards = attack.shards()
        for i, shard in enumerate(shards):
            self.sprite(canvas, "king-shard", (18, 18), shard.position, t * 89 + i * 51)
        if rock or shards:
            self.paint.text(canvas, f"反彈 {attack.bounces} / 3", (20, 384), 26, "#f1caa0")

    def stage_axe(self, canvas, position, angle, color, short, live):
        angle += 20
        if live:
            pygame.draw.circle(canvas, tint(color, .2), position, 27 if short else 33)
        if not short:
            pygame.draw.line(canvas, "#987c7c", *moved(((-190, 65), (-29, 12)), position, angle), 9)
        self.sprite(canvas, "king-axe-head", (66, 80), position, angle, (-33, -40), 1 if live else .7)

    def king_thrust(self, attack, canvas):
        t = attack.clock
        axe = attack.axe_at(t)
        if axe:
            y = axe[0].y
            canvas.fill(tint("#f4a779", .16), (0, y - 27, WIDTH, 55))
            dashed(canvas, tint("#f4a779", .85), (0, y), (WIDTH, y), 3, 11, 10)
            if axe[1]:
                points = [prior[0] for age in TRAIL if (prior := attack.axe_at(t - age)) and prior[1]]
                self.trail(canvas, points, "#f4a779", 28)
        for at, y in zip(attack.times, attack.locks):
            if y is not None:
                self.impact(canvas, Vector2(WIDTH - 7, clamp(y, 98, HEIGHT - 98)), t - at - 1.01, "#f4b68c", 1.28)
        if axe:
            self.stage_axe(canvas, axe[0], 0, "#f4a779", False, axe[1])
        for i, stone in enumerate(attack.stones()):
            size = round(stone.radius * 2), round(stone.radius * 2)
            self.sprite(canvas, "king-shard" if i % 2 else "king-rock", size, stone.position, stone.angle)

    def king_waves(self, attack, canvas):
        for y, gap, warning in attack.waves():
            for left, right in ((0, gap - attack.gap_half), (gap + attack.gap_half, WIDTH)):
                points = [Vector2(mix(left, right, i / 20), attack.curve(mix(left, right, i / 20), y)) for i in range(21)]
                if warning:
                    dashed_path(canvas, tint("#9de3fb", .56), points, 3, 1)
                    continue
                for color, half in ((tint("#347da9", .5), 16), (tint("#67bdec", .8), 7), ("#effcff", 2.5)):
                    pygame.draw.polygon(canvas, color, [point - (0, half) for point in points]
                                        + [point + (0, half) for point in reversed(points)])
            if warning:
                pygame.draw.lines(canvas, "#a1e3c7", False, ((gap - 19, 21), (gap, 37), (gap + 19, 21)), 4)
        axe = attack.axe_at(attack.clock)
        if axe:
            self.stage_axe(canvas, *axe, "#8bd8f5", True, False)

    def king_hook(self, attack: KingHook, canvas):
        t = attack.clock
        swing = attack.swing_at(t)
        if swing is None:
            return
        live = t >= swing.start
        path = [swing.at(mix(swing.start, swing.end, i / 48))[0] for i in range(49)]
        dashed_path(canvas, tint(swing.tint, .38 if live else .84), path, 5 if live else 7, 1)
        if live:
            self.trail(canvas, [swing.at(max(swing.start, t - age))[0] for age in TRAIL], swing.tint, 20 if attack.reach < 45 else 28)
        position, angle = swing.at(t)
        self.stage_axe(canvas, position, angle, swing.tint, attack.reach < 45, live)


def king_portrait(paint, stage, height, summoned=False):
    """The king in front of his seal; his four shadows replace him during 四影齊襲."""
    k = height / 258 * 2  # Draw at twice the size so the thin seal lines stay smooth.
    canvas = pygame.Surface((round(400 * k), round(258 * k)), pygame.SRCALPHA)
    color = pygame.Color("#ed9a58" if stage == 1 else "#91d8ff")
    middle = Vector2(200, 128) * k

    def ink(opacity):
        return color.r, color.g, color.b, round(255 * opacity)

    for i in range(40, 0, -1):
        rx, ry = 172 * k * i / 40, 120 * k * i / 40
        pygame.draw.ellipse(canvas, ink(.27 * (1 - i / 40)), (middle.x - rx, middle.y - ry, rx * 2, ry * 2))
    line = max(1, round(k))
    pygame.draw.circle(canvas, ink(.5), middle, 97 * k, line)
    for start in range(0, 360, 32):
        for a, b in ((0, 21), (25, 27)):
            pygame.draw.lines(canvas, ink(.6), False, [middle + polar(start + mix(a, b, i / 6), 105 * k) for i in range(7)], line * 2)
    pygame.draw.polygon(canvas, ink(.32), [middle + polar(angle, 118 * k) for angle in range(0, 360, 90)], line)
    for i in range(32):
        inner, outer = (111, 119) if i % 4 == 0 else (108, 112)
        pygame.draw.line(canvas, ink(.56), middle + polar(i * 11.25, inner * k), middle + polar(i * 11.25, outer * k), line)
    for side in (-1, 1):
        pygame.draw.line(canvas, ink(.72), middle + (side * 163 * k, 0), middle + (side * 130 * k, 0), line)
        pygame.draw.polygon(canvas, ink(.9), [middle + (side * 151 * k, 0) + polar(angle, 5 * k) for angle in range(0, 360, 90)])
    if summoned:
        for x in (82, 160, 240, 318):
            for shape in (((-28, 56), (-28, 28), (-17, 17), (17, 17), (28, 28), (28, 56), (14, 48), (0, 58), (-14, 48)),
                          ((-19, 17), (-19, 0), (-9, -10), (9, -10), (19, 0), (19, 17))):
                points = moved(shape, Vector2(x, 149) * k, 0, k)
                pygame.draw.polygon(canvas, "#82605a", points)
                pygame.draw.polygon(canvas, "#e6b280", points, line * 2)
            pygame.draw.line(canvas, "#ffe1a6", Vector2(x - 7, 155) * k, Vector2(x + 7, 155) * k, line * 2)
    else:
        art = paint.image(f"king-stage-{'one' if stage == 1 else 'two'}.png", "battle")
        scale = 250 * k / art.get_height()
        art = pygame.transform.smoothscale(art, (round(art.get_width() * scale), round(250 * k)))
        canvas.blit(art, art.get_rect(midtop=(200 * k, 4 * k)))
    return pygame.transform.smoothscale(canvas, (canvas.get_width() // 2, canvas.get_height() // 2))
