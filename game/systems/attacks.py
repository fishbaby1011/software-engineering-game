"""Enemy moves: timing, movement and hit tests, ported from the team's Figma prototypes.

Each move owns one enemy turn. Coordinates are arena units, and ``ui/hazards.py``
draws exactly the state that ``hit`` tests.
"""
from dataclasses import dataclass
import json
import math
from pathlib import Path
import random

from pygame import Rect, Vector2


WIDTH, HEIGHT = 864, 434
CENTER = Vector2(WIDTH / 2, HEIGHT / 2)
CRACK = json.loads((Path(__file__).resolve().parents[1] / "data" / "guardian_crack.json").read_text())


def clamp(value, low, high):
    return max(low, min(high, value))


def unit(value):
    return clamp(value, 0, 1)


def mix(a, b, amount):
    return a + (b - a) * amount


def polar(degrees, length=1):
    radians = math.radians(degrees)
    return Vector2(math.cos(radians) * length, math.sin(radians) * length)


def heading(start, end):
    return math.degrees(math.atan2(end[1] - start[1], end[0] - start[0]))


def near_segment(point, start, end, distance):
    line = end - start
    length = line.length_squared()
    along = unit((point - start).dot(line) / length) if length else 0
    return point.distance_squared_to(start + line * along) < distance ** 2


def local_point(point, origin, degrees):
    """Return a point in the frame of an object rotated clockwise on screen."""
    return (point - origin).rotate(-degrees)


class Attack:
    name = cue = ""
    size = WIDTH, HEIGHT
    scale = 1
    prep = .95
    duration = 7.5
    speed = 395
    safe_time = 1.02
    margin = 19, 17
    start = WIDTH / 2, HEIGHT * .76
    tempo = 1

    def __init__(self, turn=1):
        self.turn = turn
        self.time = 0
        self.heart = Vector2(self.start)

    @property
    def clock(self):
        return (self.time - self.prep) * self.tempo

    def advance(self, dt, direction=(0, 0), factor=1, goal=None):
        """Move the heart by keys, or towards a dragged pointer, then advance the hazards."""
        self.time += dt
        direction = Vector2(direction)
        stride = self.speed * factor * dt
        if not direction and goal is not None:
            direction = goal - self.heart
            stride = min(stride, direction.length())
        if direction:
            self.heart += direction.normalize() * stride
        self.confine()
        self.step(dt)

    def confine(self):
        x, y = self.margin
        self.heart.x = clamp(self.heart.x, x, self.size[0] - x)
        self.heart.y = clamp(self.heart.y, y, self.size[1] - y)

    def step(self, dt):
        pass

    def hit(self, shrink=0):
        """Return a truthy token when a live hazard touches the heart."""
        return None

    def absorb(self, token):
        """Tell the move which hazard has just landed."""


# Ruins spearman -----------------------------------------------------------

@dataclass(frozen=True)
class Spear:
    id: str
    tip: Vector2
    angle: float
    length: float
    ready: bool

    @property
    def tail(self):
        return self.tip - polar(self.angle, self.length)


class SpearAttack(Attack):
    prep = 0
    duration = 9
    speed = 255
    safe_time = .85
    margin = 18, 18
    start = WIDTH / 2, HEIGHT * .68

    def __init__(self, turn=1):
        super().__init__(turn)
        self.landed = set()
        self.spears, self.guides, self.target = [], [], None

    def step(self, dt):
        self.spears, self.guides, self.target = [], [], None
        self.pose()

    def hit(self, shrink=0):
        return next((spear.id for spear in self.spears if not spear.ready and spear.id not in self.landed
                     and near_segment(self.heart, spear.tip, spear.tail, 13 - shrink)), None)

    def absorb(self, token):
        self.landed.add(token)


class SpearThrust(SpearAttack):
    name = "鎖定突刺"
    cue = "長矛瞄準愛心後向前突刺，再沿原路收回。"
    beat = 1.5
    combo = False

    def __init__(self, turn=1):
        super().__init__(turn)
        self.lock = None

    def pose(self):
        move, age = divmod(self.time, self.beat)
        move = int(move)
        sweeping = self.combo and move % 2 == 1
        if self.lock is None or self.lock[0] != move:
            self.lock = move, self.heart.copy()
        target = self.lock[1]
        pair = move // 2
        x = (.66 if (pair + sweeping) % 2 == 0 else .34) if self.combo else .5
        source = Vector2(x * WIDTH, 0)
        aim = heading(source, target)
        reach = source.distance_to(target) + 26
        rest = min(24, reach)
        ready = age < .52
        if sweeping:
            low, high = max(3.4, aim - 52.7), min(176.6, aim + 52.7)
            first, last = (low, high) if pair % 2 == 0 else (high, low)
            if ready:
                arc = [source + polar(mix(first, last, i / 18), reach) for i in range(19)]
                self.guides.append(("sweep", [source, *arc, source]))
            angle = mix(first, last, unit((age - .52) / .55))
            extension = unit(age / .43) if ready else 1 - unit((age - 1.07) / .36)
            resting = ready or age >= 1.07
        else:
            if ready:
                self.target = target
                self.guides.append(("line", [source, target]))
            angle = aim
            extension = unit((age - .52) / .26) * (1 - unit((age - .85) / .39))
            resting = ready or age >= 1.24
        radius = mix(rest, reach, extension)
        self.spears.append(Spear(f"spear-{move}", source + polar(angle, radius), angle, radius + 22, resting))


class SpearCombo(SpearThrust):
    name = "突刺與橫掃"
    cue = "先朝愛心突刺，再橫掃愛心附近的區域，反覆交替。"
    duration = 9.36
    beat = 1.56
    combo = True


class SpearRain(SpearAttack):
    name = "落矛波"
    cue = "整排長矛由左至右落下，越靠右越晚、落得越慢。"

    def pose(self):
        wave, age = divmod(self.time, 3)
        for column in range(7):
            x = WIDTH * (.09 + column * .82 / 6)
            time = age - column * .155
            if 0 <= time < .47:
                self.guides.append(("line", [Vector2(x, 0), Vector2(x, HEIGHT)]))
            elif time >= .47:
                spear = Spear(f"rain-{int(wave)}-{column}",
                              Vector2(x, HEIGHT * (time - .47) / (.64 + column * .06)), 90, HEIGHT * .55, False)
                if spear.tail.y <= HEIGHT + 12:
                    self.spears.append(spear)


# Ruins archer -------------------------------------------------------------

@dataclass
class Arrow:
    position: Vector2
    velocity: Vector2
    age: float = 0
    bounces: int = 0


class ArcherAttack(Attack):
    portrait = "draw"
    interval = 1.22
    fan = tuple((i - 3) * .35 for i in range(7))

    def __init__(self, turn=1):
        super().__init__(turn)
        self.arrows = []
        self.next_wave = self.prep
        self.wave = 0

    def can_spawn(self):
        return self.time < self.duration - .65

    def spawn(self):
        offset = 0 if self.wave % 2 == 0 else (.11 if self.wave % 4 == 1 else -.11)
        for angle in self.fan:
            self.arrows.append(Arrow(Vector2(WIDTH / 2, 14),
                                     Vector2(math.sin(angle + offset), math.cos(angle + offset)) * 265))

    def step(self, dt):
        if self.can_spawn() and self.time >= self.next_wave:
            self.spawn()
            self.wave += 1
            self.next_wave += self.interval
        self.arrows = [arrow for arrow in self.arrows if self.fly(arrow, dt)]

    def fly(self, arrow, dt):
        arrow.age += dt
        arrow.position += arrow.velocity * dt
        return -55 <= arrow.position.x <= WIDTH + 55 and -145 <= arrow.position.y <= HEIGHT + 55

    def hit(self, shrink=0):
        for arrow in self.arrows:
            forward = arrow.velocity.normalize()
            if near_segment(self.heart, arrow.position - forward * 15, arrow.position + forward * 17, 14 - shrink):
                return arrow
        return None

    def absorb(self, token):
        self.arrows = [arrow for arrow in self.arrows if arrow is not token]


class ArrowRain(ArcherAttack):
    name = "箭雨"
    cue = "跟上移動的安全區"
    interval = .55
    shelter = 58
    lanes = tuple(24 + i * 45 for i in range(19))

    @property
    def safe_x(self):
        return WIDTH / 2 + math.sin(max(0, self.time - self.prep) * 1.22) * 302

    def spawn(self):
        for i, x in enumerate(self.lanes):
            self.arrows.append(Arrow(Vector2(x + random.uniform(-9, 9), -25 - ((i + self.wave) % 4) * 28),
                                     Vector2(0, 260 + i % 3 * 23)))

    def hit(self, shrink=0):
        if abs(self.heart.x - self.safe_x) <= self.shelter:
            return None
        return super().hit(shrink)


class ArrowRing(ArcherAttack):
    name = "圓環"
    cue = "圓環鎖定後不會跟隨，沿箭道之間的空隙閃開"
    start = WIDTH / 2, HEIGHT / 2
    interval = 2.2
    radius = 176
    ring_speed = 140
    warning_time = .7

    def __init__(self, turn=1):
        super().__init__(turn)
        self.ring = CENTER.copy()
        self.ring_wave = 0  # The first ring always closes on the centre.

    @property
    def flight(self):
        return self.radius / self.ring_speed

    @property
    def warning(self):
        return self.ring_wave == self.wave

    def angles(self, wave):
        return [math.degrees((i + .5) * math.pi / 3 + wave % 3 * .09) for i in range(6)]

    def can_spawn(self):
        return self.next_wave + self.flight < self.duration

    def step(self, dt):
        if self.can_spawn() and self.ring_wave != self.wave and self.time >= self.next_wave - self.warning_time:
            self.ring = self.heart.copy()
            self.ring_wave = self.wave
        super().step(dt)

    def spawn(self):
        for angle in self.angles(self.wave):
            direction = polar(angle)
            self.arrows.append(Arrow(self.ring + direction * self.radius, -direction * self.ring_speed))

    def fly(self, arrow, dt):
        super().fly(arrow, dt)
        return arrow.age <= self.flight


class ArrowSpread(ArcherAttack):
    name = "擴散"
    cue = "留意牆邊反彈的箭矢"
    portrait = "idle"

    def fly(self, arrow, dt):
        arrow.age += dt
        arrow.position += arrow.velocity * dt
        x, y = arrow.position
        side, end = not 3 <= x <= WIDTH - 3, not 3 <= y <= HEIGHT - 3
        if side or end:
            if arrow.bounces:
                return False
            arrow.bounces += 1
            if side:
                arrow.velocity.x *= -1
            if end:
                arrow.velocity.y *= -1
            arrow.position.update(clamp(x, 3, WIDTH - 3), clamp(y, 3, HEIGHT - 3))
        return True


class ArrowHoming(ArcherAttack):
    name = "動態追蹤"
    cue = "等箭矢轉向，再閃開"
    portrait = "idle"
    interval = 1.52
    turn_start, turn_end = .68, .94

    def steering(self, arrow):
        return self.turn_start <= arrow.age < self.turn_end

    def fly(self, arrow, dt):
        before, after = arrow.age, arrow.age + dt
        time = min(after, self.turn_end) - max(before, self.turn_start)
        if time > 0:
            current = heading((0, 0), arrow.velocity)
            turn = (heading(arrow.position, self.heart) - current + 180) % 360 - 180
            limit = math.degrees(3.4 * time)
            speed = arrow.velocity.length() + 280 * time
            arrow.velocity = polar(current + clamp(turn, -limit, limit), speed)
        return super().fly(arrow, dt)


# Ruins swordsman ----------------------------------------------------------

@dataclass(frozen=True)
class Blade:
    position: Vector2
    angle: float
    length: float
    warning: bool = False
    locked: bool = False
    alpha: float = 1


class SwordAttack(Attack):
    wave_times = .65, 2.32, 4.02
    wave_flight = 1.16
    corners = tuple(Vector2(x, y) for x, y in ((38, 35), (WIDTH - 38, 35), (38, HEIGHT - 35), (WIDTH - 38, HEIGHT - 35)))

    @property
    def corners_lit(self):
        return any(at - .38 <= self.clock < at for at in self.wave_times)

    def waves(self):
        for start in self.wave_times:
            progress = (self.clock - start) / self.wave_flight
            if 0 <= progress < 1:
                for corner in self.corners:
                    yield corner.lerp(CENTER, progress), heading(corner, CENTER) + 90

    def blades(self):
        return ()

    def hit(self, shrink=0):
        for blade in self.blades():
            if blade.warning or blade.alpha < .28:
                continue
            point = local_point(self.heart, blade.position, blade.angle)
            y = point.y / blade.length
            if -.52 <= y <= .52:
                width = .055 if y < -.35 else .15 if y < -.21 else .08 if y > .39 else .108
                if abs(point.x) < width * blade.length + 8 - shrink:
                    return True
        for position, angle in self.waves():
            point = local_point(self.heart, position, angle)
            ridge = -19 + 41 * (point.x / 48) ** 2
            if abs(point.x) <= 54 - shrink and abs(point.y - ridge) < 14 - shrink:
                return True
        return None


class SwordSweep(SwordAttack):
    name = "交替橫掃"
    cue = "看到預警就移到亮帶外側"
    sweeps = tuple(zip((.35, 2.03, 3.71, 5.39), (.52, .62, .39, .57)))

    def blades(self):
        for i, (at, level) in enumerate(self.sweeps):
            age = self.clock - at
            right = i % 2 == 0
            y = HEIGHT * level
            if -1.25 <= age < 0:
                yield Blade(Vector2(36 if right else WIDTH - 36, y), 0, 252, warning=True)
            elif 0 <= age < (WIDTH + 88) / 644:
                yield Blade(Vector2(-44 + 644 * age if right else WIDTH + 44 - 644 * age, y), 0, 252)


class SwordCross(SwordAttack):
    name = "十字封位"
    cue = "十字會跟著你，變金色後斜向閃避"
    times = .18, 2.26, 4.34

    def __init__(self, turn=1):
        super().__init__(turn)
        self.locks = [CENTER.copy() for _ in self.times]

    def step(self, dt):
        for i, at in enumerate(self.times):
            if -1.1 <= self.clock - at < -.36:
                self.locks[i] = self.heart.copy()

    def blades(self):
        for (x, y), at in zip(self.locks, self.times):
            age = self.clock - at
            if not -1.1 <= age <= 1.63:
                continue
            progress = unit(age / .88)
            state = age < 0, age >= -.36, min(1, (1.63 - age) / .2)
            yield Blade(Vector2(x, 25 if age < 0 else mix(-153, y, progress)), 0, 302, *state)
            yield Blade(Vector2(25 if age < 0 else mix(-184, x, progress), y), -90, 366, *state)


class SwordSpin(SwordAttack):
    name = "中心旋刃"
    cue = "旋刃會慢慢追來，別停在角落"

    def __init__(self, turn=1):
        super().__init__(turn)
        self.center = CENTER.copy()

    def step(self, dt):
        if self.clock > 0:
            self.center.move_towards_ip(self.heart, 136 * min(dt, self.clock))

    def blades(self):
        yield Blade(self.center, 180 + max(0, self.clock) * 131.4, 322, warning=self.clock < 0)


# Royal hammer soldier. Its rules stay as they were; only the presentation is new.

@dataclass(frozen=True)
class Shot:
    position: Vector2
    angle: float = 90
    art: str = "hammer"
    warning: bool = False


def volleys(box, elapsed, waves):
    for x, y, vx, vy, delay, art in waves:
        time = elapsed - delay
        start = Vector2(x, y)
        if -.45 <= time < 0:
            yield Shot(start, warning=True)
        elif time >= 0:
            velocity = Vector2(vx, vy)
            point = start + velocity * time
            if box.collidepoint(point):
                yield Shot(point, velocity.as_polar()[1], art)


class HammerAttack(Attack):
    size = 640, 190
    scale = 1.35
    prep = 0
    duration = 4.2
    speed = 290
    safe_time = .55
    margin = 16, 16
    start = 320, 95
    box = Rect(0, 0, *size)

    def shots(self):
        return [shot for shot in self.pattern(self.box, self.time, self.turn)
                if self.box.collidepoint(shot.position)]

    def hit(self, shrink=0):
        return any(not shot.warning and self.heart.distance_to(shot.position) < 22 - shrink for shot in self.shots())


class HammerDrop(HammerAttack):
    name = "天降戰槌"
    cue = "留意上方預警，離開槌頭落下的位置。"

    def pattern(self, box, elapsed, turn):
        waves = ((box.left + 64 + ((i * 2 + turn) % 5) * 128,
                  box.top + 1, 0, 275, .47 + i * .43, "hammer") for i in range(9))
        yield from volleys(box, elapsed, waves)


class HammerShockwave(HammerAttack):
    name = "震盪波"
    cue = "重槌落地後，震波會往左右兩側推開。"
    wait = .14

    def pattern(self, box, elapsed, turn):
        for i in range(3):
            time = elapsed - (.8 + i * 1.1)
            x = box.left + 118 + ((turn + i * 2) % 3) * 196
            y = box.top + 132 - (i % 2) * 60
            if -.62 <= time < 0:
                yield Shot(Vector2(x, y), warning=True)
            elif 0 <= time < self.wait:
                yield Shot(Vector2(x, y))
            elif self.wait <= time <= self.wait + .63:
                for direction in (-1, 1):
                    yield Shot(Vector2(x + direction * 380 * (time - self.wait), y), 0, "wave")


class HammerDelayed(HammerShockwave):
    name = "延遲震盪波"
    cue = "落槌只是預告，蓄力後才放出震波。"
    wait = .47


class HammerRhythm(HammerAttack):
    name = "快慢刀"
    cue = "槌頭落下的速度忽快忽慢，看準再移動。"

    def pattern(self, box, elapsed, turn):
        waves = ((box.left + 90 + ((i * 3 + turn) % 5) * 112,
                  box.top + 1, 0, 180 if i % 2 == 0 else 510, .57 + i * .45, "hammer") for i in range(8))
        yield from volleys(box, elapsed, waves)


class HammerSweep(HammerAttack):
    name = "戰槌橫掃"
    cue = "戰槌會從兩側交替橫掃，留意高度。"

    def pattern(self, box, elapsed, turn):
        waves = ((box.left + 1 if i % 2 == 0 else box.right - 1,
                  box.top + 48 + (i % 2) * 88, 470 if i % 2 == 0 else -470,
                  0, .62 + i * .76, "hammer") for i in range(5))
        yield from volleys(box, elapsed, waves)


# Captain ------------------------------------------------------------------

@dataclass(frozen=True)
class Weapon:
    kind: str
    position: Vector2
    angle: float
    length: float
    swept_from: Vector2 | None = None


class CaptainAttack(Attack):
    size = 800, 250
    scale = 1.6
    prep = 0
    speed = 310
    safe_time = .78
    margin = 11, 11
    start = 400, 125
    total = 0

    def __init__(self, turn=1):
        super().__init__(turn)
        self.weapons, self.guides = [], []
        self.count = 0

    def step(self, dt):
        self.weapons, self.guides = [], []
        self.pose(dt)

    def hit(self, shrink=0):
        for weapon in self.weapons:
            if weapon.swept_from and near_segment(self.heart, weapon.swept_from, weapon.position, 13 - shrink):
                return True
            forward = polar(weapon.angle - 90, weapon.length)
            if near_segment(self.heart, weapon.position - forward * .4, weapon.position + forward * .48, 13 - shrink):
                return True
        return None


class CaptainShield(CaptainAttack):
    name = "盾壓・五連刺"
    cue = "退到終止線下方，看準紅色預警，左右閃避。"
    duration = 10.2
    total = 5
    start = 400, 214
    locked_x = 400

    @property
    def shield(self):
        return mix(-4, 180, unit(self.time / 1.55))

    def confine(self):
        self.heart.y = max(self.heart.y, self.shield + 11)
        super().confine()

    def pose(self, dt):
        index, tick = divmod(self.time - 1.45, 1.65)
        if not 0 <= index < self.total:
            return
        self.count = int(index) + 1
        if tick < .22:
            self.locked_x = self.heart.x
        if tick < .72:
            self.guides.append((Vector2(self.locked_x, 181), Vector2(self.locked_x, 250), False))
        elif tick < 1.47:
            travel = (tick - .72) / .28 if tick < 1 else 1 - (tick - 1) / .47
            self.weapons.append(Weapon("sword", Vector2(self.locked_x, mix(270, 181, travel) + 37), 0, 74))


class CaptainVolley(CaptainAttack):
    name = "夾擊・六列飛刀"
    cue = "留在中央狹縫，上下移動到每排飛刀留下的缺口。"
    duration = 11.2
    total = 6

    def __init__(self, turn=1):
        super().__init__(turn)
        self.gaps = [random.randrange(7) for _ in range(self.total)]

    @property
    def left(self):
        return mix(0, 344, unit(self.time / 1.3))

    def confine(self):
        super().confine()
        self.heart.x = clamp(self.heart.x, self.left + 11, self.size[0] - self.left - 11)

    def pose(self, dt):
        for index, gap in enumerate(self.gaps):
            tick = self.time - 1.4 - index * 1.35
            if not 0 <= tick <= 2.03:
                continue
            self.count = index + 1
            from_left = index % 2 == 0
            if tick < 1.35:
                y = 20 + gap * 35
                self.guides.append((Vector2(345, y), Vector2(455, y), True))
            travel = (tick - .48) * 570
            for lane in range(7):
                if lane == gap:
                    continue
                y = 20 + lane * 35
                if tick < .48:
                    edge = 0 if from_left else 762
                    self.guides.append((Vector2(edge, y), Vector2(edge + 38, y), False))
                else:
                    x = -20 + travel if from_left else 820 - travel
                    self.weapons.append(Weapon("dagger", Vector2(x, y), 90 if from_left else -90, 39))


class CaptainLunge(CaptainAttack):
    name = "四角・鎖定突刺"
    cue = "紅線會慢慢瞄準你；飛刀射出後只會直飛，看準方向往側邊閃。"
    duration = 15.2
    total = 4
    slot, warning_time = .72, .38
    corners = tuple(Vector2(x, y) for x, y in ((20, 18), (780, 18), (780, 232), (20, 232)))
    inner = tuple(Vector2(x, y) for x, y in ((280, 88), (520, 88), (520, 162), (280, 162)))

    def __init__(self, turn=1):
        super().__init__(turn)
        self.knives = [corner.copy() for corner in self.corners]
        self.angles = [heading(corner, (400, 125)) + 90 for corner in self.corners]

    def wall_distance(self, point, direction):
        distances = []
        for position, step, size in zip(point, direction, self.size):
            if abs(step) > 1e-8:
                distances.append(((size - 11 if step > 0 else 11) - position) / step)
        return max(0, min(distances))

    def pose(self, dt):
        lunging = swept_from = None
        if self.time < 1.5:
            travel = unit((self.time - .55) / .9)
            self.knives = [start.lerp(end, travel) for start, end in zip(self.corners, self.inner)]
            if travel == 0:
                self.guides = [(start, end, False) for start, end in zip(self.corners, self.inner)]
        else:
            cycle, tick = divmod(self.time - 1.5, 3.3)
            index, progress = divmod(tick, self.slot)
            index = int(index)
            self.count = min(self.total, int(cycle) + 1)
            if cycle < self.total and index < 4:
                knife = self.knives[index]
                if progress < self.warning_time:
                    aim = heading(knife, self.heart) + 90
                    turn = (aim - self.angles[index] + 180) % 360 - 180
                    self.angles[index] = aim if progress < dt else self.angles[index] + clamp(turn, -75 * dt, 75 * dt)
                direction = polar(self.angles[index] - 90)
                reach = self.wall_distance(knife, direction)
                if progress < self.warning_time:
                    self.guides.append((knife, knife + direction * reach, False))
                else:
                    lunging, swept_from = index, knife
                    stride = min(reach, 2600 * min(dt, progress - self.warning_time))
                    self.knives[index] = knife + direction * stride
        self.weapons = [Weapon("dagger", knife, self.angles[i], 43, swept_from if i == lunging else None)
                        for i, knife in enumerate(self.knives)]


# Dungeon guardian ---------------------------------------------------------

@dataclass(frozen=True)
class Orb:
    position: Vector2
    radius: float
    angle: float = 0


class GuardianAttack(Attack):
    prep = .74
    lanes = .27, .53, .78

    def __init__(self, turn=1):
        super().__init__(turn)
        self.clear()

    def clear(self):
        self.lances, self.rocks, self.bullets, self.lines = [], [], [], []
        self.cross = self.web = None
        self.cross_live = False

    def step(self, dt):
        self.clear()
        if self.clock >= 0:
            self.pose(self.clock)

    def horizontal(self, age, fire, levels, right_first):
        for index, level in enumerate(levels):
            y = HEIGHT * level
            from_right = (index % 2 == 0) == right_first
            start = WIDTH if from_right else 0
            if 0 <= age < fire:
                self.lines.append((Vector2(start, y), Vector2(WIDTH - start, y)))
            elapsed = age - fire - index * .095
            if 0 <= elapsed < 1.62:
                travel = elapsed * 675
                self.lances.append((Vector2(start - travel if from_right else start + travel, y),
                                    180 if from_right else 0, 165))

    def hit(self, shrink=0):
        for tip, angle, length in self.lances:
            point = local_point(self.heart, tip, angle)
            if -length - 7 < point.x < 8 and abs(point.y) < 7 + max(4, length * .038) - shrink:
                return True
        if any(orb.position.distance_to(self.heart) < orb.radius + 8 - shrink for orb in self.rocks + self.bullets):
            return True
        if self.cross and self.cross_live:
            dx, dy = self.heart - self.cross[0]
            if abs(dx) < 17 and abs(dy) < 49 or abs(dx) < 34 and abs(dy + 14) < 17:
                return True
        return bool(self.web and self.web[2] and self.web_hit(self.web[0]))

    def web_hit(self, left):
        rows = CRACK["rows"]
        x = (self.heart.x - left) * CRACK["width"] / GuardianWeb.web_size[0]
        y = self.heart.y * len(rows) / GuardianWeb.web_size[1]
        for row in rows[max(0, math.floor(y - 3)):max(0, math.ceil(y + 3) + 1)]:
            if any(start - 3 <= x < end + 3 for start, end in zip(row[::2], row[1::2])):
                return True
        return False


class GuardianCross(GuardianAttack):
    name = "墜十字"
    cue = "長槍會鎖定愛心。十字架落地後，避開碎石與兩側長槍。"
    duration = .74 + 8.1
    impact = 4.9
    launches = (1.08, 150), (2.26, 700), (3.44, 430)
    stone_angles = -.95, -.53, -.18, .22, .56, .93

    def __init__(self, turn=1):
        self.locks = [None] * 3
        super().__init__(turn)

    def pose(self, t):
        swing = math.sin(t * 5.4)
        if t < 4.05:
            self.cross = Vector2(WIDTH / 2 + swing * 92, 64 + abs(swing) * 18), -swing * 34
        elif t < self.impact + .72:
            drop = unit((t - 4.05) / (self.impact - 4.05))
            self.cross = Vector2(WIDTH / 2 + math.sin(4.05 * 5.4) * 92 * (1 - drop),
                                 64 + drop * drop * (HEIGHT - 110)), 0
            self.cross_live = t < self.impact + .1
        for index, (fire, x) in enumerate(self.launches):
            age = t - fire
            if age >= -.62 and (age < 0 or self.locks[index] is None):
                self.locks[index] = self.heart.copy()
            if not -.62 <= age <= 1.45:
                continue
            source = Vector2(x, HEIGHT)
            angle = heading(source, self.locks[index])
            if age < 0:
                self.lines.append((source, self.locks[index]))
            else:
                self.lances.append((source + polar(angle, age * 600), angle, 145))
        burst = t - self.impact
        if 0 <= burst < 2.15:
            for index, angle in enumerate(self.stone_angles):
                speed = 270 + index % 3 * 65
                self.rocks.append(Orb(Vector2(
                    WIDTH / 2 + math.sin(angle) * (16 + burst * speed),
                    HEIGHT - 20 - math.cos(angle) * burst * speed + 145 * burst * burst), 14, index * 28 + burst * 210))
        self.horizontal(burst + .25, .8, self.lanes, False)
        self.horizontal(burst - 1.03, .65, (.39, .66), True)


class GuardianWeb(GuardianAttack):
    name = "裂網雙擊"
    cue = "第一擊亮出裂網與瞄準線；第二擊前離開裂網，再躲開橫飛的長槍。"
    duration = .74 + 7.5
    web_size = 340, 288

    def pose(self, t):
        for index, first in enumerate((.92, 4.34)):
            age = t - first
            x = WIDTH * (.61 if index == 0 else .36)
            second = .98
            if -.63 <= age < 1.46:
                snap = max(unit((age + .37) / .37) * (1 - unit(age / .36)),
                           unit((age - .58) / .4) * (1 - unit((age - second) / .34)))
                self.cross = Vector2(x - (1 - snap) * 76, 27 - (1 - snap) * 49), -74 + snap * 74
            if 0 <= age < 1.38:
                self.web = x - self.web_size[0] * .53, age >= .23, second <= age < second + .18
            self.horizontal(age, second, self.lanes if index == 0 else (.20, .46, .73), index == 1)


class GuardianSpiral(GuardianAttack):
    name = "旋十字彈幕"
    cue = "上下長槍會停留片刻。右側十字架交替發射橫向連發與單股螺旋。"
    duration = .74 + 10
    columns = .14, .31, .49, .65, .77, .55, .37, .19

    @staticmethod
    def emitter(time):
        return HEIGHT * (.5 + .32 * math.sin((time - .62) * 1.8))

    def pose(self, t):
        if t < 9.3:
            self.cross = Vector2(WIDTH - 70, self.emitter(t)), -t * 205
        for index, column in enumerate(self.columns):
            from_top = index % 2 == 1
            x, edge, sign = WIDTH * column, 0 if from_top else HEIGHT, 1 if from_top else -1
            age = t - (.88 + index * .98)
            depth = HEIGHT * (.62 if index % 3 == 0 else .5)
            if -.52 <= age < 0:
                self.lines.append((Vector2(x, edge), Vector2(x, edge + sign * depth)))
            elif 0 <= age < 1.42:
                reach = unit(age / .31) * (1 - unit((age - 1.02) / .4))
                self.lances.append((Vector2(x, edge + sign * depth * reach), 90 * sign, depth + 7))
        for group in range(4):
            spiral = group % 2 == 1
            for index in range(14 if spiral else 9):
                delay = index * .105 if spiral else index // 3 * .47 + index % 3 * .105
                fire = .76 + group * 2.12 + delay
                age = t - fire
                if not 0 <= age <= 3.6:
                    continue
                angle = math.pi - 1.13 + index * .174 if spiral else math.pi
                travel = 18 + age * (263 if spiral else 328)
                point = Vector2(WIDTH - 70 + math.cos(angle) * travel, self.emitter(fire) + math.sin(angle) * travel)
                if point.x > -15 and -20 < point.y < HEIGHT + 20:
                    self.bullets.append(Orb(point, 9 if spiral else 8))


# Old King -----------------------------------------------------------------

@dataclass(frozen=True)
class CrossSweep:
    x: float
    gap: float
    direction: int
    warning: bool
    half: float = 68


class KingAttack(Attack):
    prep = .74
    tempo = 1.28
    duration = .74 + 6.78 / 1.28
    stage = 1
    has_sweeps = True

    def sweeps(self):
        """The wind walls that cross most of the king's moves."""
        if not self.has_sweeps:
            return
        for at, gap, direction in ((.95, 105, 1), (3.82, 321, -1)):
            age = self.clock - at
            if -.62 <= age <= 2.54:
                travel = max(0, age) * 365
                yield CrossSweep(-22 + travel if direction == 1 else WIDTH + 22 - travel, gap, direction, age < 0)

    def hit(self, shrink=0):
        if self.clock < 0:
            return None
        return self.weapon_hit(shrink) or any(
            not sweep.warning and abs(self.heart.x - sweep.x) < 21 - shrink
            and abs(self.heart.y - sweep.gap) > sweep.half - 10 + shrink for sweep in self.sweeps())

    def touches(self, point, radius):
        return self.heart.distance_to(point) < radius


class KingSweep(KingAttack):
    name = "來回斧掃"
    cue = "斧頭會折返掃到邊角，也要避開中央旋劍"
    center = Vector2(WIDTH / 2, 197)
    pivot = Vector2(WIDTH / 2, -23)

    @property
    def returning(self):
        return self.clock >= 3.03

    def axe_at(self, t):
        returning = t >= 3.03
        progress = 1 - unit((t - 3.03) / 2.38) if returning else unit((t - .22) / 2.38)
        theta = math.pi * progress
        return Vector2(WIDTH / 2 + math.cos(theta) * 414, 20 + math.sin(theta) * (397 if returning else 334))

    @property
    def swinging(self):
        return .22 <= self.clock < 5.42

    @property
    def active(self):
        return self.clock < 5.76

    @property
    def blade_angle(self):
        return 27 + max(0, self.clock) * 114

    def weapon_hit(self, shrink):
        if self.swinging and self.touches(self.axe_at(self.clock), 48 - shrink):
            return True
        if not self.active:
            return False
        point = local_point(self.heart, self.center, self.blade_angle)
        return -37 <= point.x <= 96 - shrink and abs(point.y) < 18 - shrink


class KingShadows(KingAttack):
    name = "四影齊襲"
    cue = "四隻小怪會同步出招，每波下落位置不同，躲開紅色箭道"
    times = .62, 2.48, 4.34
    columns = 120, 328, 536, 744

    def __init__(self, turn=1):
        super().__init__(turn)
        offsets = [random.randrange(136) for _ in self.columns]
        self.lanes = []
        for wave in range(3):
            if wave:
                offsets = [(offset + 42 + random.randrange(53)) % 136 for offset in offsets]
            self.lanes.append([x + offset - 68 for x, offset in zip(self.columns, offsets)])

    def volleys(self):
        for at, lanes in zip(self.times, self.lanes):
            age = self.clock - at
            if -.62 <= age <= 1.57:
                yield age, lanes

    @property
    def minions(self):
        wave = max((i for i, at in enumerate(self.times) if self.clock >= at - .62), default=0)
        return self.lanes[wave]

    def missiles(self):
        return [Vector2(x, 68 + age * 255) for age, lanes in self.volleys() if age >= 0 for x in lanes]

    def weapon_hit(self, shrink):
        return any(self.touches(missile, 26 - shrink) for missile in self.missiles())


class KingRockfall(KingAttack):
    name = "震斧落石"
    cue = "落石撞牆三次後會炸開，留意碎片"
    path = ((.86, Vector2(568, -26)), (2.57, Vector2(24, 248)), (3.55, Vector2(335, 410)), (5.17, Vector2(840, 147)))

    def rock_at(self, t):
        for (start, a), (end, b) in zip(self.path, self.path[1:]):
            if start <= t < end:
                return a.lerp(b, (t - start) / (end - start))
        return None

    @property
    def bounces(self):
        return sum(self.clock >= at for at, _ in self.path[1:])

    def shards(self):
        at, origin = self.path[-1]
        age = self.clock - at
        if not 0 <= age < 1.21:
            return []
        return [Orb(origin + polar(180 * (.52 + i * .16), age * (235 + i % 2 * 28)), 9) for i in range(7)]

    def weapon_hit(self, shrink):
        rock = self.rock_at(self.clock)
        return (rock is not None and self.touches(rock, 35 - shrink)
                or any(self.touches(shard.position, 19 - shrink) for shard in self.shards()))


class KingThrust(KingAttack):
    name = "鎖心突斧"
    cue = "斧頭先鎖定愛心的高度，閃過後小心右側噴出的碎岩"
    stage = 2
    times = .45, 3.45

    def __init__(self, turn=1):
        super().__init__(turn)
        self.locks = [None, None]

    def step(self, dt):
        for i, at in enumerate(self.times):
            if self.locks[i] is None and self.clock >= at - .8:
                self.locks[i] = self.heart.y

    def axe_at(self, t):
        for at, y in zip(self.times, self.locks):
            if y is not None and -.8 <= t - at < .88:
                return Vector2(mix(-78, WIDTH + 36, unit((t - at) / .88)), y), t >= at
        return None

    def stones(self):
        for at, y in zip(self.times, self.locks):
            age = self.clock - at - 1.01
            if y is not None and 0 <= age < 1.93:
                for j, lane in enumerate(range(-2, 3)):
                    yield Orb(Vector2(WIDTH + 3 - age * (410 + j % 2 * 51),
                                      clamp(y, 98, HEIGHT - 98) + lane * (29 + age * 58)),
                              15 if j % 2 else 20, j * 53 + age * 132)

    def weapon_hit(self, shrink):
        axe = self.axe_at(self.clock)
        return (axe is not None and axe[1] and self.touches(axe[0], 45 - shrink)
                or any(self.touches(stone.position, stone.radius + 10 - shrink) for stone in self.stones()))


class KingWaves(KingAttack):
    name = "斷弧劍氣"
    cue = "等劍氣靠近，從每一波的缺口穿過"
    stage = 2
    has_sweeps = False
    bursts = tuple(zip((.12, 1.02, 1.92, 2.82, 3.72, 4.62), (565, 346, 232, 445, 635, 408)))
    gap_half = 56

    @staticmethod
    def curve(x, y):
        return y - 92 * ((x - WIDTH / 2) / (WIDTH / 2)) ** 2

    def waves(self):
        for at, gap in self.bursts:
            age = self.clock - at
            if -.4 <= age < 2.13:
                yield max(26, age * 260), gap, age < 0

    def axe_at(self, t):
        for at, _ in self.bursts:
            if -.23 <= t - at < .28:
                sweep = (t - at + .23) / .51
                return Vector2(mix(620, 257, sweep), -31), 180 - sweep * 75
        return None

    def weapon_hit(self, shrink):
        return any(not warning and abs(self.heart.x - gap) > self.gap_half - 10 + shrink
                   and abs(self.heart.y - self.curve(self.heart.x, y)) < 20 - shrink
                   for y, gap, warning in self.waves())


@dataclass(frozen=True)
class Swing:
    start: float
    end: float
    origin: Vector2
    bend: Vector2
    target: Vector2
    tint: str

    def at(self, t):
        progress = unit((t - self.start) / (self.end - self.start))
        a, b = self.origin.lerp(self.bend, progress), self.bend.lerp(self.target, progress)
        return a.lerp(b, progress), heading(a, b)


class KingHook(KingAttack):
    name = "迴鉤三連"
    cue = "斧頭先下掃，再回鉤，最後轉向斜上方"
    stage = 2
    reach = 45
    swings = (
        Swing(.23, 1.69, Vector2(807, 33), Vector2(850, 255), Vector2(526, 403), "#ef976f"),
        Swing(2.02, 3.3, Vector2(526, 403), Vector2(287, 281), Vector2(57, 174), "#ef976f"),
        Swing(3.65, 5.35, Vector2(57, 174), Vector2(235, 179), Vector2(524, -30), "#8bd8f5"),
    )

    def swing_at(self, t):
        return next((swing for swing in self.swings if swing.start <= t <= swing.end),
                    next((swing for swing in self.swings if swing.start - .68 <= t < swing.start), None))

    def weapon_hit(self, shrink):
        swing = self.swing_at(self.clock)
        return (swing is not None and self.clock >= swing.start
                and self.touches(swing.at(self.clock)[0], self.reach - shrink))


def growing_swing(index, radius):
    y = 24 + index * 4
    ends = Vector2(490 - radius, y), Vector2(490 + radius, y)
    origin, target = ends[::-1] if index % 2 else ends
    tint = ("#8bd8f5", "#f5988f", "#efd080", "#e9d5f5")[min(index, 3)]
    return Swing(.12 + index * 1.02, .95 + index * 1.02, origin, Vector2(490, 48 + radius * 1.4), target, tint)


class KingWiden(KingHook):
    name = "擴徑短斧"
    cue = "每次折返都會擴大半徑，不要一直躲在底部"
    reach = 39
    swings = tuple(growing_swing(i, radius) for i, radius in enumerate((125, 205, 292, 390, 550, 720)))


ATTACKS = {
    "ruins_scout": (SpearThrust, SpearCombo, SpearRain),
    "ruins_archer": (ArrowRain, ArrowRing, ArrowSpread, ArrowHoming),
    "ruins_swordsman": (SwordSweep, SwordCross, SwordSpin),
    "royal_hammer": (HammerDrop, HammerShockwave, HammerDelayed, HammerRhythm, HammerSweep),
    "captain": (CaptainShield, CaptainVolley, CaptainLunge),
    "trial_guardian": (GuardianCross, GuardianWeb, GuardianSpiral),
    "king": (KingSweep, KingShadows, KingRockfall),
}
KING_SECOND_STAGE = KingThrust, KingWaves, KingHook, KingWiden
RANDOM_MOVES = {"ruins_archer", "ruins_swordsman"}
