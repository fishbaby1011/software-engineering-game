class Dialogue:
    def __init__(self, lines, characters_per_second=24):
        if not lines:
            raise ValueError("對話至少需要一行文字。")
        self.lines = lines
        self.index = 0
        self.revealed = 0.0
        self.speed = characters_per_second
        self.complete = False

    @property
    def current(self):
        return self.lines[self.index]

    @property
    def visible_text(self):
        return self.current["text"][:int(self.revealed)]

    @property
    def is_revealed(self):
        return self.revealed >= len(self.current["text"])

    def update(self, dt):
        self.revealed = min(len(self.current["text"]), self.revealed + self.speed * dt)

    def confirm(self):
        if self.complete:
            return True
        if not self.is_revealed:
            self.revealed = float(len(self.current["text"]))
            return False
        if self.index == len(self.lines) - 1:
            self.complete = True
            return True
        self.index += 1
        self.revealed = 0.0
        return False
