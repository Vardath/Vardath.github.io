"""Author a standard-library desktop memory game from a bounded specification."""
import re
from zipfile import ZIP_DEFLATED, ZipFile

REQUEST = re.compile(
    r"(?i)(?:please |can you |could you )?(?:build|create|make) (?:a )?(?:windows )?"
    r"(?:tile[- ]matching|memory[- ]matching|memory) game (?:called|named) "
    r"""["']?([a-z][a-z0-9 _-]{0,39}?)["']?(?: with (\d{1,2}) pairs)?[.!?]?"""
)
TOKEN = "COBBLE_GAME_SMOKE_PASS"
PROGRAM = '''import random
import sys
import tkinter as tk
from tkinter import ttk

TITLE = {title!r}
PAIRS = {pairs}


class Board:
    def __init__(self, values):
        self.values = tuple(values)
        self.solved = set()
        self.open = []
        self.moves = 0

    def flip(self, index):
        if index in self.solved or index in self.open or len(self.open) == 2:
            return "ignored"
        self.open.append(index)
        if len(self.open) == 1:
            return "first"
        self.moves += 1
        a, b = self.open
        if self.values[a] == self.values[b]:
            self.solved.update(self.open)
            self.open.clear()
            return "won" if len(self.solved) == len(self.values) else "match"
        return "miss"

    def hide(self):
        if len(self.open) == 2:
            self.open.clear()


class Game:
    def __init__(self, root, values=None, interactive=True):
        self.root = root
        self.interactive = interactive
        self.round = 0
        root.title(TITLE)
        main = ttk.Frame(root, padding=16)
        main.pack(fill="both", expand=True)
        self.notice = tk.StringVar()
        ttk.Label(main, textvariable=self.notice).pack(pady=(0, 6))
        self.grid = ttk.Frame(main)
        self.grid.pack()
        ttk.Button(main, text="New game", command=self.reset).pack(pady=(10, 0))
        self.reset(values)

    def reset(self, values=None):
        self.round += 1
        if values is None:
            values = list(range(1, PAIRS + 1)) * 2
            random.shuffle(values)
        self.board = Board(values)
        for child in self.grid.winfo_children():
            child.destroy()
        self.buttons = []
        for index in range(len(values)):
            widget = ttk.Button(self.grid, text="?", width=7, command=lambda i=index: self.click(i))
            widget.grid(row=index//4, column=index%4, padx=3, pady=3)
            self.buttons.append(widget)
        self.notice.set("Moves: 0")

    def click(self, index):
        result = self.board.flip(index)
        if result == "ignored":
            return result
        self.buttons[index].configure(text=str(self.board.values[index]))
        if result in ("match", "won"):
            for solved in self.board.solved:
                self.buttons[solved].configure(state="disabled")
        if result == "miss" and self.interactive:
            turn = self.round
            self.root.after(650, lambda: self.clear_mismatch() if self.round == turn else None)
        self.notice.set("You won in " + str(self.board.moves) + " moves!" if result == "won"
                        else "Moves: " + str(self.board.moves))
        return result

    def clear_mismatch(self):
        old = tuple(self.board.open)
        self.board.hide()
        for index in old:
            if index not in self.board.open:
                self.buttons[index].configure(text="?")


def main():
    root = tk.Tk()
    if sys.argv[1:] == ["--self-test"]:
        try:
            game = Game(root, (1, 2, 1, 2), interactive=False)
            root.update()
            game.buttons[0].invoke()
            game.buttons[0].invoke()
            game.buttons[1].invoke()
            assert game.board.moves == 1 and game.buttons[1]["text"] == "2"
            game.buttons[2].invoke()
            assert game.board.open == [0, 1]
            game.clear_mismatch()
            assert game.buttons[0]["text"] == "?" and not game.board.open
            for index in (0, 2, 1, 3):
                game.buttons[index].invoke()
            assert game.notice.get() == "You won in 3 moves!"
            assert all(button.instate(["disabled"]) for button in game.buttons)
            game.reset()
            assert len(game.buttons) == PAIRS * 2 and game.notice.get() == "Moves: 0"
            print({token!r})
        finally:
            root.destroy()
    else:
        Game(root)
        root.mainloop()


if __name__ == "__main__":
    main()
'''


def memory_game_request(request):
    match = REQUEST.fullmatch(request.strip())
    if not match:
        return None
    title = match[1].strip()
    pairs = int(match[2] or 8)
    if not 2 <= pairs <= 12:
        raise ValueError("Choose between 2 and 12 pairs.")
    name = re.sub(r"[ _-]+", "-", title.lower())
    return name, title, pairs


def author_game(archive, title, pairs):
    source = PROGRAM.format(title=title, pairs=pairs, token=TOKEN)
    compile(source, "__main__.py", "exec", dont_inherit=True)
    with ZipFile(archive, "x", compression=ZIP_DEFLATED) as packaged:
        packaged.writestr("__main__.py", source)
