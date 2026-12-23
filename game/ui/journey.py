import pygame
from ui import theme as T

RULE = "#57422c"
SOFT = "#a0927c"
SELECTED = "#302216"
BACK = pygame.Rect(1480, 984, 272, 64)
MAP_NAMES = {
    "fortress_start": "初始要塞",
    "ruined_city": "冒險區域",
    "trial_dungeon": "地牢區域",
    "royal_city": "皇城區域",
}


def heading(paint, canvas, title, tag, background="dungeon", pixel=True):
    paint.background(canvas, background)
    pygame.draw.line(canvas, RULE, (168, 88), (212, 88), 2)
    pygame.draw.line(canvas, RULE, (262, 88), (336, 88), 2)
    pygame.draw.polygon(canvas, T.GOLD, [(233, 76), (245, 88), (233, 100), (221, 88)])
    paint.text(canvas, title, (168, 114), 80, pixel=pixel)
    paint.right_text(canvas, tag, 1752, 147, 24, SOFT, pixel=True)


def footer(paint, canvas, hint, back):
    pygame.draw.line(canvas, RULE, (168, 984), (1752, 984))
    if hint:
        paint.text(canvas, hint, (168, 1002), 23, SOFT)
    paint.right_text(canvas, back, 1752, 1002, 23)


def map_name(session):
    return MAP_NAMES.get(session.map_id, session.map_id)


def play_time(session):
    hours, remainder = divmod(int(session.play_time), 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
