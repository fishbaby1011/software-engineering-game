"""Enemy turn patterns shared by projectile rendering and hit detection."""
from dataclasses import dataclass
import math

from pygame import Vector2


@dataclass(frozen=True)
class Shot:
    position: Vector2
    angle: float = 0.0
    art: str = ""
    warning: bool = False


def angled(position, velocity, art):
    return Shot(Vector2(position), velocity.as_polar()[1], art)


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
                yield angled(point, velocity, art)


def spear_rows(box, elapsed, turn, target):
    waves = ((box.left + 1, box.top + 36 + ((i + turn + 1) % 3) * 57, 470, 0, .55 + i * .39, "spear")
             for i in range(8))
    yield from volleys(box, elapsed, waves)


def spear_columns(box, elapsed, turn, target):
    waves = ((box.left + 66 + (i * 2 % 5) * 127, box.top + 1, 0, 390, .63 + i * .37, "spear")
             for i in range(9))
    yield from volleys(box, elapsed, waves)


def arrow_rain(box, elapsed, turn, target):
    waves = ((box.left + 48 + (i * 5 % 6) * 104 + (i % 2) * 27,
              box.top + 1, 0, 315, .56 + i * .22, "arrow") for i in range(16))
    yield from volleys(box, elapsed, waves)


def arrow_ring(box, elapsed, turn, target):
    center = Vector2(box.center)
    for delay in (.52, 2.31):
        time = elapsed - delay
        for i in range(10):
            direction = Vector2(1, 0).rotate(i * 36 + turn * 9)
            if -.45 <= time < 0:
                yield Shot(center + direction * 83, warning=True)
            elif 0 <= time < 1.32:
                radius = 84 - 32 * time if time < .66 else 63 - 232 * (time - .66)
                yield angled(center + direction * radius, -direction, "arrow")


def reflected(value, span):
    return span - abs(value % (span * 2) - span)


def arrow_fan(box, elapsed, turn, target, homing=False):
    start = Vector2(box.centerx, box.top + 5)
    delays = (.5,) if homing else (.56, 2.25)
    for delay in delays:
        time = elapsed - delay
        if -.45 <= time < 0:
            yield Shot(start, warning=True)
        if time < 0 or time >= 1.75:
            continue
        for i in range(-3, 4):
            velocity = Vector2(i * 78, 150 - abs(i) * 12)
            point = start + velocity * time
            if homing and time >= .62:
                point = start + velocity * .62
                offset = target - point
                if offset.length_squared():
                    velocity = offset.normalize() * 290
                point += velocity * (time - .62)
            elif not homing:
                wrapped = Vector2(box.left + reflected(point.x - box.left, box.w - 1),
                                  box.top + reflected(point.y - box.top, box.h - 1))
                previous = point - velocity * .01
                velocity = wrapped - Vector2(box.left + reflected(previous.x - box.left, box.w - 1),
                                             box.top + reflected(previous.y - box.top, box.h - 1))
                point = wrapped
            if box.collidepoint(point):
                yield angled(point, velocity, "arrow")


def chasing_arrows(box, elapsed, turn, target):
    yield from arrow_fan(box, elapsed, turn, target, homing=True)


def sword_sides(box, elapsed, turn, target):
    waves = ((box.left + 1 if i % 2 == 0 else box.right - 1,
              box.top + 34 + (i * 2 % 3) * 58,
              285 if i % 2 == 0 else -285, 0, .5 + i * .47, "sword_upright") for i in range(8))
    yield from volleys(box, elapsed, waves)


def sword_cross(box, elapsed, turn, target):
    waves = []
    for i in range(3):
        x = box.left + 138 + (i + turn) % 3 * 180
        delay = .5 + i * 1.11
        waves.extend(((x, box.top + 1, 0, 340, delay, "sword"),
                      (box.right - 1, box.top + 44 + i * 48, -370, 0, delay + .24, "sword")))
    yield from volleys(box, elapsed, waves)


def sword_spin(box, elapsed, turn, target):
    center = Vector2(box.center)
    if elapsed < .58:
        yield Shot(center, warning=True)
    elif elapsed < 3.8:
        angle = (elapsed - .58) * 172
        for span in (-48, 0, 48):
            point = center + Vector2(span, 0).rotate(angle)
            yield Shot(point, angle, "sword")
    if turn % 3 == 0:
        yield from corner_waves(box, elapsed, turn, target)


def corner_waves(box, elapsed, turn, target):
    center = Vector2(box.center)
    waves = []
    for i, corner in enumerate((box.topleft, box.topright, box.bottomright, box.bottomleft)):
        corner = Vector2(corner).lerp(center, .027)
        velocity = (center - corner).normalize() * 245
        waves.append((*corner, *velocity, .56 + i * .68, "wave"))
    yield from volleys(box, elapsed, waves)


def hammer_drop(box, elapsed, turn, target):
    waves = ((box.left + 64 + ((i * 2 + turn) % 5) * 128,
              box.top + 1, 0, 275, .47 + i * .43, "hammer") for i in range(9))
    yield from volleys(box, elapsed, waves)


def shockwave(box, elapsed, turn, target, delayed=False):
    for i in range(3):
        time = elapsed - (.8 + i * 1.1)
        x = box.left + 118 + ((turn + i * 2) % 3) * 196
        y = box.top + 132 - (i % 2) * 60
        wait = .47 if delayed else .14
        if -.62 <= time < 0:
            yield Shot(Vector2(x, y), warning=True)
        elif 0 <= time < wait:
            yield Shot(Vector2(x, y), art="hammer")
        elif wait <= time <= wait + .63:
            for direction in (-1, 1):
                yield Shot(Vector2(x + direction * 380 * (time - wait), y), 0, "wave")


def delayed_shockwave(box, elapsed, turn, target):
    yield from shockwave(box, elapsed, turn, target, delayed=True)


def measured_strikes(box, elapsed, turn, target):
    waves = ((box.left + 90 + ((i * 3 + turn) % 5) * 112,
              box.top + 1, 0, 180 if i % 2 == 0 else 510, .57 + i * .45, "hammer") for i in range(8))
    yield from volleys(box, elapsed, waves)


def hammer_sweep(box, elapsed, turn, target):
    waves = ((box.left + 1 if i % 2 == 0 else box.right - 1,
              box.top + 48 + (i % 2) * 88, 470 if i % 2 == 0 else -470,
              0, .62 + i * .76, "hammer") for i in range(5))
    yield from volleys(box, elapsed, waves)


def captain_charge(box, elapsed, turn, target):
    waves = ((box.left + 1 if i % 2 == 0 else box.right - 1,
              box.top + 32 + (i * 2 % 3) * 62,
              395 if i % 2 == 0 else -395, 0, .54 + i * .4, "spear") for i in range(8))
    yield from volleys(box, elapsed, waves)


def crossfire(box, elapsed, turn, target):
    waves = []
    for i in range(3):
        delay = .56 + i * .96
        x = box.left + 120 + ((i + turn) % 3) * 200
        y = box.top + 35 + ((i + turn) % 3) * 60
        waves.extend(((box.left + 1, y, 350, 0, delay, "cross"),
                      (box.right - 1, box.top + box.bottom - y, -350, 0, delay + .25, "cross"),
                      (x, box.top + 1, 0, 245, delay + .12, "cross"),
                      (box.left + box.right - x, box.bottom - 1, 0, -245, delay + .4, "cross")))
    yield from volleys(box, elapsed, waves)


def spiral(box, elapsed, turn, target):
    center = Vector2(box.center)
    if elapsed < .32:
        yield Shot(center, warning=True)
    for i in range(21):
        time = elapsed - .48 - i * .16
        if time < 0:
            break
        velocity = Vector2(270, 0).rotate(i * 46 + turn * 17)
        point = center + velocity * time
        if box.collidepoint(point):
            yield angled(point, velocity, "cross")


def stonefall(box, elapsed, turn, target):
    waves = ((box.left + 48 + (i * 5 % 8) * 77, box.top + 1, (-1) ** i * 35,
              250 + i % 3 * 30, .55 + i * .26, "stone") for i in range(13))
    yield from volleys(box, elapsed, waves)


def lateral_barrage(box, elapsed, turn, target):
    waves = ((box.left + 1 if i % 2 else box.right - 1, box.top + 27 + (i * 5 % 4) * 45,
              305 if i % 2 else -305, 0, .55 + i * .24, "cross") for i in range(14))
    yield from volleys(box, elapsed, waves)


def king_barrage(box, elapsed, turn, target):
    waves = ((box.left + 32 + ((i * 5 + turn) % 9) * 71,
              box.top + 1 if i % 3 else box.bottom - 1, 0, 270 if i % 3 else -315,
              .52 + i * .21, "ember") for i in range(16))
    yield from volleys(box, elapsed, waves)


ATTACKS = {
    "ruins_scout": (("長槍突刺", spear_rows), ("落槍", spear_columns)),
    "ruins_archer": (("箭雨", arrow_rain), ("圓環合圍", arrow_ring),
                     ("擴散反彈", arrow_fan), ("擴散追蹤", chasing_arrows)),
    "ruins_swordsman": (("左右飛劍", sword_sides), ("交錯劍陣", sword_cross),
                        ("旋劍與劍氣", sword_spin), ("四角劍氣", corner_waves)),
    "royal_hammer": (("天降戰槌", hammer_drop), ("震盪波", shockwave),
                     ("延遲震盪波", delayed_shockwave), ("快慢刀", measured_strikes), ("戰槌橫掃", hammer_sweep)),
    "captain": (("長槍橫掃", captain_charge), ("劍槍交擊", sword_cross)),
    "trial_guardian": (("十字彈網", crossfire), ("螺旋彈幕", spiral), ("橫向彈幕", lateral_barrage),
                       ("碎石落下", stonefall), ("長槍突襲", captain_charge)),
    "king": (("王城焰雨", king_barrage), ("十字火網", crossfire), ("王座餘燼", corner_waves)),
}
