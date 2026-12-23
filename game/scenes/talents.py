import pygame

from core.scenes import Scene
from domain.talents import BRANCHES, talent_rank
from ui import theme as T
from ui.journey import RULE, SELECTED, SOFT


# Each branch starts at its bottom node. Both middle nodes lead to the capstone.
PREREQUISITES = ((1, 2), (3,), (3,), ())

ICONS = {
    "sword": (64, (("IronBlade", 12, 9), ("LeatherGrip", 14, 37),
                    ("BronzeCrossguard", 19, 29), ("BronzePommel", 12, 47))),
    "small_sword": (52, (("IronBlade1", 10, 8), ("LeatherGrip1", 12, 30),
                          ("BronzeCrossguard1", 16, 24), ("BronzePommel1", 10, 38))),
    "large_sword": (68, (("IronBlade2", 13, 10), ("LeatherGrip2", 15, 39),
                          ("BronzeCrossguard2", 21, 31), ("BronzePommel2", 13, 50))),
    "shield": (52, (("Shield", 14, 10),)),
    "bread": (52, (("RoundLoaf", 8, 12), ("LeftScore", 16, 16), ("MiddleScore", 24, 16),
                   ("RightScore", 32, 20), ("CrumbPixels", 12, 36))),
    "boots": (52, (("RearBoot", 7, 11), ("FrontBoot", 22, 15))),
    "herb": (52, (("BrownStems", 16, 14), ("LeftHerb", 10, 12), ("UprightHerb", 20, 8),
                   ("RightHerb", 28, 12), ("CreamBinding", 18, 30))),
    "torch": (52, (("Flame", 18, 8), ("WoodenHandle", 22, 28), ("ClothWrapping", 20, 24))),
    "bottle": (52, (("GlassBottle", 13, 13), ("MossGreenAntidote", 17, 24),
                     ("ParchmentLabel", 17, 26), ("SquareCork", 17, 9))),
    "ore": (52, (("IronOre", 10, 10),)),
}


class TalentScene(Scene):
    name = "talents"
    upgrade_rect = pygame.Rect(1296, 826, 424, 58)
    back_rect = pygame.Rect(1512, 970, 240, 64)
    panel = "#141112"

    def __init__(self, app):
        super().__init__(app)
        self.branch = 0
        self.node = 0
        self.icons = {}

    @property
    def free(self):
        return self.app.dev.on("free_talents")

    def rank(self, talent):
        return talent_rank(self.app.session, talent.id)

    def missing(self, branch, node):
        if self.free:
            return []
        talents = BRANCHES[branch][2]
        return [talents[i] for i in PREREQUISITES[node] if self.rank(talents[i]) < talents[i].limit]

    def upgrade(self):
        player = self.app.session.player
        talent = BRANCHES[self.branch][2][self.node]
        if self.rank(talent) == talent.limit or self.missing(self.branch, self.node):
            self.app.toast("此天賦目前無法升級。", error=True)
        elif (player.skill_points <= 0 and not self.free) or len(self.app.session.skills) >= 100:
            self.app.toast("沒有可用的天賦點。", error=True)
        else:
            if not self.free:
                player.skill_points -= 1
            self.app.session.skills.append(talent.id)
            self.app.dirty = True
            self.app.toast(f"已升級 {talent.name}。")

    def node_rect(self, branch, node):
        center = 347 + 352 * branch
        x, y = ((center, 414), (center - 80, 600), (center + 80, 600), (center, 793))[node]
        return pygame.Rect(x - 38, y - 38, 76, 76)

    def handle(self, event):
        inputs = self.app.input
        if inputs.pressed(event, "cancel"):
            self.app.stack.pop()
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_TAB:
            self.branch = (self.branch + 1) % len(BRANCHES)
        elif inputs.pressed(event, "confirm"):
            self.upgrade()
        elif inputs.pressed(event, "up") or inputs.pressed(event, "down"):
            self.node = (self.node + (-1 if inputs.pressed(event, "up") else 1)) % 4
        elif inputs.pressed(event, "left") or inputs.pressed(event, "right"):
            if self.node == 2 and inputs.pressed(event, "left"):
                self.node = 1
            elif self.node == 1 and inputs.pressed(event, "right"):
                self.node = 2
            else:
                self.branch = (self.branch + (-1 if inputs.pressed(event, "left") else 1)) % len(BRANCHES)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            point = self.app.viewport.point(event.pos)
            if self.back_rect.collidepoint(point):
                self.app.stack.pop()
            elif self.upgrade_rect.collidepoint(point):
                self.upgrade()
            else:
                for branch, (_, _, talents) in enumerate(BRANCHES):
                    for node in range(len(talents)):
                        if self.node_rect(branch, node).inflate(20, 20).collidepoint(point):
                            self.branch, self.node = branch, node
                            return

    def draw_icon(self, canvas, icon, center, alpha=255):
        key = (icon, alpha)
        if key not in self.icons:
            size, layers = ICONS[icon]
            sprite = pygame.Surface((size, size), pygame.SRCALPHA)
            for name, x, y in layers:
                self.app.paint.icon(sprite, f"talent-img{name}.svg", (x, y))
            sprite.set_alpha(alpha)
            self.icons[key] = sprite
        sprite = self.icons[key]
        canvas.blit(sprite, sprite.get_rect(center=center))

    def draw_branch(self, canvas, index, title, subtitle, talents):
        p = self.app.paint
        center = 347 + 352 * index
        p.center_text(canvas, title, center, 261, 30, T.GOLD, pixel=True)
        p.center_text(canvas, f"{subtitle}  ·  {sum(self.rank(talent) for talent in talents)} 點",
                      center, 305, 18, SOFT)
        for top, middle, bottom in ((449, 520, 562), (638, 711, 755)):
            pygame.draw.line(canvas, RULE, (center, top if middle == 520 else middle),
                             (center, middle if middle == 520 else bottom), 3)
            pygame.draw.line(canvas, RULE, (center - 80, middle), (center + 80, middle), 3)
            for x in (center - 80, center + 80):
                pygame.draw.line(canvas, RULE, (x, middle if middle == 520 else top),
                                 (x, bottom if middle == 520 else middle), 3)
        for node, talent in enumerate(talents):
            rect = self.node_rect(index, node)
            focused = (index, node) == (self.branch, self.node)
            locked = bool(self.missing(index, node))
            if focused:
                rect = rect.inflate(12, 12)
            p.panel(canvas, rect, T.GOLD if focused else RULE, SELECTED if focused else "#201a15")
            pygame.draw.rect(canvas, T.LINE, rect.inflate(-10, -10), 1)
            self.draw_icon(canvas, talent.icon, rect.center, 72 if locked and not focused else 255)
            if focused:
                for x, y in (rect.topleft, (rect.right - 6, rect.bottom - 6)):
                    pygame.draw.rect(canvas, T.GOLD, (x - 3, y - 3, 12, 12))
            caption = pygame.Rect(rect.centerx - 78, rect.bottom + 8, 156, 65)
            canvas.fill(self.panel, caption)
            p.center_text(canvas, talent.name, rect.centerx, caption.y, 22, T.GOLD if focused else T.MUTED)
            p.center_text(canvas, f"{self.rank(talent)} / {talent.limit}", rect.centerx, caption.y + 34, 20, SOFT, pixel=True)

    def render(self, canvas):
        p = self.app.paint
        p.background(canvas, "talent")
        pygame.draw.line(canvas, RULE, (168, 71), (212, 71))
        pygame.draw.line(canvas, RULE, (262, 71), (336, 71))
        p.text(canvas, "◆", (222, 46), 24, T.GOLD)
        p.text(canvas, "天賦與技能樹", (168, 94), 64, pixel=True)
        p.text(canvas, "在幽暗之中，磨練活下去的本領。", (168, 178), 20, SOFT)
        p.right_text(canvas, "TALENTS & SKILLS", 1510, 108, 22, SOFT, pixel=True)
        points = self.app.session.player.skill_points
        invested = sum(self.rank(talent) for _, _, talents in BRANCHES for talent in talents)
        p.right_text(canvas, f"已投入 {invested} / {invested + points} 點", 1458, 183, 22)
        p.panel(canvas, (1500, 168, 252, 52), T.GOLD, SELECTED)
        p.text(canvas, "可用天賦點  ∞" if self.free else f"可用天賦點  {points:02d}", (1524, 176), 26, T.GOLD)
        p.panel(canvas, (168, 244, 1064, 676), T.BORDER, self.panel)
        pygame.draw.rect(canvas, T.LINE, (173, 249, 1052, 664), 1)
        for x in (523, 875):
            pygame.draw.line(canvas, T.LINE, (x, 268), (x, 890))
        for index, (title, subtitle, talents) in enumerate(BRANCHES):
            self.draw_branch(canvas, index, title, subtitle, talents)

        title, _, talents = BRANCHES[self.branch]
        talent = talents[self.node]
        level = self.rank(talent)
        missing = self.missing(self.branch, self.node)
        p.panel(canvas, (1264, 244, 488, 676), T.TEXT, self.panel)
        p.text(canvas, "天賦詳情", (1296, 269), 19, SOFT)
        p.right_text(canvas, f"{title}  ·  {'主動' if self.node == 0 else '被動'}", 1720, 269, 20, T.GOLD)
        p.panel(canvas, (1296, 322, 100, 100), RULE, SELECTED)
        self.draw_icon(canvas, "large_sword" if talent.id == "armor_break" else talent.icon, (1346, 372))
        p.text(canvas, talent.name, (1420, 329), 36, pixel=True)
        p.text(canvas, f"目前等級  {level} / {talent.limit}", (1420, 383), 22, T.GOLD)
        pygame.draw.line(canvas, RULE, (1296, 452), (1720, 452))
        p.wrap(canvas, talent.description, (1296, 477), 424, 22, SOFT)
        if self.node == 0:
            key = self.app.settings.keys["skill"].upper()
            p.text(canvas, f"戰鬥時按 {key} 開啟天賦", (1296, 575), 20, T.GOLD)
        p.text(canvas, "下一級" if level < talent.limit else "已達最高等級", (1296, 628), 26, T.GOLD)
        p.right_text(canvas, f"等級 {min(level + 1, talent.limit)} / {talent.limit}", 1720, 631, 20, SOFT)
        if missing:
            p.wrap(canvas, "前置天賦需滿級：" + "、".join(node.name for node in missing), (1296, 755), 424, 19, SOFT)
        else:
            p.text(canvas, "前置天賦已達成", (1296, 782), 19, SOFT)
        available = not missing and level < talent.limit and (self.free or points > 0)
        p.button(canvas, self.upgrade_rect, "升級天賦", available, available, size=24)
        p.right_text(canvas, "免點數" if self.free else "消耗 1 點", 1688, 839, 22, T.GOLD if available else SOFT)
        pygame.draw.line(canvas, RULE, (168, 950), (1752, 950))
        p.text(canvas, "↑ ↓ ← → 選擇天賦    Enter 升級    Tab 切換分支", (168, 970), 20, T.MUTED)
        p.text(canvas, "金色：目前選取  ／  暗色：尚未解鎖", (168, 1007), 16, SOFT)
        p.button(canvas, self.back_rect, "返回", size=26)
        p.right_text(canvas, "Esc", 1722, 984, 21, SOFT, pixel=True)
