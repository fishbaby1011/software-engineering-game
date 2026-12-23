"""Main-story steps on the adventure map, and the subtitles between regions."""
import math
from dataclasses import dataclass

YEARS_LATER = ((3.6, ("20 年後",)),)
SUNRISE = (
    (9, ("太陽高高升起。", "沒有比 50 年來從未出現的太陽，", "更能代表反抗的信號了。")),
    (8, ("被神都獨占的太陽，", "終於照到了這裡。", "這就是父親說過的訊號。")),
    (5, ("這象徵著，起義的時刻已經到來。",)),
)
# Drawn from the team's synopsis: their palace subtitle is still blank.
PALACE = ((8, ("王城裡，反抗軍與國王軍倒了滿地。", "反抗軍已經為你打通了一條路。")),)

NOTE_POSITION = 470, 1130
CELLAR_POSITION = 2398, 738
PINNED_POSITION = 2398, 730  # against the pillar beside the cellar


@dataclass(frozen=True)
class Step:
    objective: str
    # A companion waits here and speaks when the traveler comes within reach.
    companion: tuple | None = None
    reach: float = 0
    dialogue: str | None = None
    flag: str | None = None
    # The traveler may not walk past these map columns yet.
    low: float = -math.inf
    high: float = math.inf
    warning: str = ""


ARRIVAL = Step("與同伴會合", (520, 520), math.inf, "companion_search", "companion_met")
NOTE = Step("沿左下方的路尋找線索", high=780, warning="同伴往右邊去了。先沿左下方的路找找看。")
CROSSROADS = Step("到十字路口與同伴會合", (1185, 700), 120, "companion_crossroads", "companion_warned",
                  high=1290, warning="同伴就在十字路口，先去會合。")
CELLAR = Step("往右前進，尋找地窖", CELLAR_POSITION, 170, "companion_cellar", "captain_met",
              low=1060, warning="有人循著動靜來了，只能往前走了。")
# Saves from before this story was added join at the cellar and may walk anywhere.
OLD_SAVE_CELLAR = Step(CELLAR.objective, CELLAR.companion, CELLAR.reach, CELLAR.dialogue, CELLAR.flag)
STEP_FLAGS = ("companion_met", "note_read", "companion_warned", "captain_met")


def current_step(session):
    """The adventure step in progress, or None once the captain has appeared."""
    flags = session.flags
    if "captain" in session.boss_results or flags.get("relic_obtained") or flags.get("captain_met"):
        return None
    if not flags.get("story_started"):
        return OLD_SAVE_CELLAR
    for flag, step in zip(STEP_FLAGS, (ARRIVAL, NOTE, CROSSROADS, CELLAR)):
        if not flags.get(flag):
            return step


def leaves_step(step, before, after):
    return before[0] <= step.high < after[0] or after[0] < step.low <= before[0]


def restart(session):
    """Return the adventure map to its first story step."""
    for flag in STEP_FLAGS:
        session.flags.pop(flag, None)
    session.flags["story_started"] = True
