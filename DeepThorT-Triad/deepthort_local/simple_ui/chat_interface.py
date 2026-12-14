import tkinter as tk

PALETTE = {
    'base': '#2e3440',
    'selected': '#81a1c1',
    'accent': '#b48ead',
    'warning': '#bf616a',
    'lattice': '#4c566a'
}

def dragon_mark(parent):
    """Small scalable-by-layout angular serpent mark, no external assets."""
    canvas = tk.Canvas(parent, width=36, height=36, bg=PALETTE['base'],
                       highlightthickness=0, takefocus=False)
    canvas.create_polygon(18, 2, 33, 10, 33, 26, 18, 34, 3, 26, 3, 10,
                          fill='', outline=PALETTE['selected'], width=1)
    canvas.create_line(7, 23, 13, 12, 23, 12, 28, 7, 27, 17, 20, 21,
                       14, 20, 11, 26, 18, 30, 25, 26,
                       fill=PALETTE['accent'], width=2, joinstyle='miter')
    canvas.create_line(13, 12, 9, 7, 19, 9, fill=PALETTE['accent'], width=1)
    canvas.create_oval(21, 14, 23, 16, fill=PALETTE['warning'], outline='')
    return canvas

def lattice_border(parent, vertical=False):
    """Thin interwoven framing; resize-driven drawing, no timer or input binding."""
    canvas = tk.Canvas(parent, width=12 if vertical else 1, height=1 if vertical else 12,
                       bg=PALETTE['base'], highlightthickness=0, takefocus=False)
    def paint(event):
        canvas.delete('lattice')
        length = event.height if vertical else event.width
        def points(values):
            return [v for x, y in values for v in ((y, x) if vertical else (x, y))]
        for x in range(0, length + 24, 24):
            for offsets in (((0, 6), (12, 1), (24, 6), (12, 11), (0, 6)),
                            ((0, 2), (12, 9), (24, 2))):
                canvas.create_line(*points([(x + dx, dy) for dx, dy in offsets]),
                                   fill=PALETTE['lattice'], width=1, tags='lattice')
    canvas.bind('<Configure>', paint)
    return canvas

def create_chat(parent, on_send):
    """Create a chat interface with a lattice border and color change options."""
    frame = tk.Frame(parent, bg=PALETTE['base'])
    left_lattice = lattice_border(frame, vertical=True)
    left_lattice.pack(side=tk.LEFT, fill=tk.Y)
    transcript, append_message = attach_transcript(frame)
    transcript.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    top_lattice = lattice_border(frame, vertical=False)
    top_lattice.pack(side=tk.TOP, fill=tk.X)
    bottom_lattice = lattice_border(frame, vertical=False)
    bottom_lattice.pack(side=tk.BOTTOM, fill=tk.X)

    def set_palette(name):
        if name == 'light':
            PALETTE.update({
                'base': '#ffffff',
                'selected': '#000000',
                'accent': '#000000',
                'warning': '#ff0000',
                'lattice': '#808080'
            })
        elif name == 'dark':
            PALETTE.update({
                'base': '#2e3440',
                'selected': '#81a1c1',
                'accent': '#b48ead',
                'warning': '#bf616a',
                'lattice': '#4c566a'
            })
        for border in borders:
            border.configure(bg=PALETTE["base"])
            border.itemconfigure("lattice", fill=PALETTE["lattice"])

    palette_frame = tk.Frame(frame, bg=PALETTE['base'])
    palette_frame.pack(side=tk.BOTTOM, fill=tk.X)
    tk.Button(palette_frame, text='Light', command=lambda: set_palette('light')).pack(side=tk.LEFT)
    tk.Button(palette_frame, text='Dark', command=lambda: set_palette('dark')).pack(side=tk.LEFT)

    def send_message(event):
        message = entry.get()
        on_send(message)
        entry.delete(0, tk.END)

    entry = tk.Entry(frame, bg=PALETTE['base'], fg=PALETTE['selected'], insertbackground=PALETTE['selected'])
    entry.pack(side=tk.BOTTOM, fill=tk.X)
    entry.bind('<Return>', send_message)

    borders = [left_lattice, top_lattice, bottom_lattice]
    frame.append_message = append_message
    return frame


def attach_transcript(parent):
    widget = tk.Text(parent, state=tk.DISABLED)
    widget.pack(expand=True, fill=tk.BOTH)

    def append_message(speaker, text):
        try:
            widget.config(state=tk.NORMAL)
            widget.insert(tk.END, f"{speaker}: {text}\n")
            widget.see(tk.END)
        finally:
            widget.config(state=tk.DISABLED)

    return widget, append_message
