from dataclasses import dataclass


@dataclass(frozen=True)
class Talent:
    id: str
    name: str
    limit: int
    icon: str
    description: str


BRANCHES = (
    ("戰技", "以攻為守", (
        Talent("armor_break", "破甲重擊", 3, "sword",
               "限用一次。成功命中時，每階追加 3 傷害，接下來兩回合的命中也會各追加 3 傷害。"),
        Talent("blade_polish", "利刃研磨", 3, "small_sword", "每階增加 1 點攻擊力。"),
        Talent("precision", "精準打擊", 3, "small_sword", "每階讓計時打擊的金色區域加寬 3 個百分點。"),
        Talent("battle_instinct", "戰鬥本能", 3, "shield", "每階讓精準打擊多造成 2 點傷害。"),
    )),
    ("生存", "在絕境中站穩", (
        Talent("resolve", "不屈意志", 3, "shield", "每場限用一次。每階立即回復 6 點生命。"),
        Talent("vitality", "強健體魄", 2, "bread", "每階讓每瓶回復藥水多回復 3 點生命。"),
        Talent("light_step", "輕盈步伐", 2, "boots", "每階增加 5% 探索移動與戰鬥閃避速度。"),
        Talent("survival_instinct", "求生本能", 3, "herb", "生命值降至 30% 以下時，每階減少 1 點受到的傷害。"),
    )),
    ("秘法", "引燃黑暗中的力量", (
        Talent("ember_wrath", "餘燼之怒", 3, "torch", "引燃敵人，每階立刻造成 5 點傷害。每場可施放一次，可用法力湧泉增加次數。"),
        Talent("spreading_fire", "餘火蔓延", 2, "torch", "施放餘燼之怒後的兩次敵方回合結束時，每階追加 2 點灼燒傷害。"),
        Talent("mana_spring", "法力湧泉", 2, "bottle", "每階增加 1 次餘燼之怒的使用次數。"),
        Talent("arcane_lessons", "秘法啟蒙", 3, "ore", "每階讓精準打擊多造成 1 點火焰傷害，餘燼之怒多造成 2 點傷害。"),
    )),
)
TALENTS = {talent.id: talent for _, _, branch in BRANCHES for talent in branch}
ACTIVE_TALENTS = tuple(branch[0] for _, _, branch in BRANCHES)


def talent_rank(session, talent_id):
    return min(TALENTS[talent_id].limit, session.skills.count(talent_id))
