from random import random
from domain.session import ENCOUNTER_COOLDOWN, ENCOUNTER_STEP_LENGTH


ROAMING_ENEMY_POOLS = {
    "ruined_city": ("ruins_scout", "ruins_archer", "ruins_swordsman"),
    "royal_city": ("royal_hammer", "ruins_archer", "ruins_swordsman"),
}
CHANCE_PER_STEP = .40


def encounter_ready(session, dt, distance):
    cooldown = session.encounter_cooldown
    session.encounter_cooldown = max(0.0, cooldown - dt)
    if not distance or session.map_id not in ROAMING_ENEMY_POOLS or dt <= cooldown:
        return False
    if cooldown:
        # Count only the part of this frame after the cooldown expired.
        distance *= (dt - cooldown) / dt
    steps, session.encounter_step_progress = divmod(session.encounter_step_progress + distance,
                                                    ENCOUNTER_STEP_LENGTH)
    return any(random() < CHANCE_PER_STEP for _ in range(int(steps)))


def restart_cooldown(session):
    session.encounter_cooldown = ENCOUNTER_COOLDOWN
    session.encounter_step_progress = 0.0
