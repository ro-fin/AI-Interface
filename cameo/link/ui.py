"""The Devices window (pair, place, forget) and the pairing prompt. Tk, on the UI thread only."""
import tkinter as tk

from ..hud import AMBER, CYAN, DIM, EDGE, FONT, GLASS, GREEN, MONO, RED, TEXT, scrollable
from .node import PORT

BUTTON = {'bg': '#0F1B26', 'fg': TEXT, 'activebackground': '#17324A', 'activeforeground': TEXT, 'relief': 'flat', 'font': (FONT, 10)}


class PairPrompt:
    """Numeric comparison: both devices show the same 6 digits; the person confirms here only if they match."""

    def __init__(self, root, peer, code, answer):
        self.answer, self.closed = answer, False
        self.top = top = tk.Toplevel(root)
        top.title('Cameo - pair a device')
        top.configure(bg=GLASS, highlightthickness=1, highlightbackground=EDGE)
        top.attributes('-topmost', True)
        top.resizable(False, False)
        tk.Label(top, text=f'Pair with {peer}?', bg=GLASS, fg=TEXT, font=(FONT, 13, 'bold')).pack(padx=24, pady=(18, 6))
        tk.Label(top, text=f'{code[:3]} {code[3:]}', bg=GLASS, fg=CYAN, font=(MONO, 30, 'bold')).pack(padx=24, pady=6)
        tk.Label(top, text='Pair only if the other device shows the same code.\nConfirm on both devices: the button, or show\n'
                 'two open palms (a fist held says no).', bg=GLASS, fg=DIM,
                 font=(FONT, 10), justify='center').pack(padx=24, pady=(0, 12))
        row = tk.Frame(top, bg=GLASS)
        row.pack(fill='x', padx=18, pady=(0, 16))
        tk.Button(row, text='Same code - pair', command=lambda: self.done(True), **{**BUTTON, 'fg': GREEN}).pack(side='left', expand=True, fill='x', padx=4)
        tk.Button(row, text='Cancel', command=lambda: self.done(False), **BUTTON).pack(side='left', expand=True, fill='x', padx=4)
        top.protocol('WM_DELETE_WINDOW', lambda: self.done(False))
        top.after(120_000, lambda: self.done(False))  # the code expires with the link's pairing timeout
        top.lift()
        top.focus_force()

    def done(self, ok):
        if self.closed:
            return
        self.closed = True
        self.top.destroy()
        self.answer(ok)


class DevicesWindow:
    """Every Cameo device on this Wi-Fi, each with a Connect tick: paired devices connect while ticked (unticking keeps
    the pairing), a device not paired yet is invited by its tick and pairs once it accepts too (its own tick, or two open
    palms there), with the 6-digit code on both. Join mode, pairing by address, placement and forget. Refreshes once a second."""

    def __init__(self, root, node, inbox, open_inbox, runtime=None):
        self.node, self.runtime = node, runtime
        self.top = top = tk.Toplevel(root)
        top.title('Cameo - devices')
        top.configure(bg=GLASS)
        top.attributes('-topmost', True)
        # Never taller than the screen: everything inside scrolls instead (small screens, many devices).
        top.geometry(f"600x{min(820, top.winfo_screenheight() - 100)}")
        outer = top
        top = scrollable(outer)
        self.status = tk.StringVar(value='')
        head = tk.Frame(top, bg=GLASS)
        head.pack(fill='x', padx=16, pady=(14, 4))
        tk.Label(head, text='DEVICES', bg=GLASS, fg=CYAN, font=(FONT, 13, 'bold')).pack(side='left')
        self.join_button = tk.Button(head, text='Join mode (60 s)', command=self.toggle_join, **BUTTON)
        self.join_button.pack(side='right')
        self.me = tk.Label(top, text='', bg=GLASS, fg=DIM, font=(MONO, 10), anchor='w', justify='left')
        self.me.pack(fill='x', padx=16)
        self.screens_drawn = None
        if runtime is not None:
            self.build_screens(top)
        self.body = tk.Frame(top, bg=GLASS)
        self.body.pack(fill='both', expand=True, padx=16, pady=6)
        add = tk.Frame(top, bg=GLASS)
        add.pack(fill='x', padx=16, pady=4)
        tk.Label(add, text='Pair by address', bg=GLASS, fg=DIM, font=(FONT, 9, 'bold')).pack(anchor='w')
        row = tk.Frame(add, bg=GLASS)
        row.pack(fill='x', pady=2)
        self.address = tk.Entry(row, bg='#0F1B26', fg=TEXT, insertbackground=TEXT, relief='flat', font=(MONO, 11))
        self.address.pack(side='left', fill='x', expand=True, ipady=4)
        self.address.bind('<Return>', lambda e: self.pair_address())
        tk.Button(row, text='Pair', command=self.pair_address, **BUTTON).pack(side='left', padx=(6, 0))
        tk.Label(top, textvariable=self.status, bg=GLASS, fg=AMBER, font=(FONT, 10), wraplength=420, justify='left', anchor='w').pack(fill='x', padx=16, pady=4)
        foot = tk.Frame(top, bg=GLASS)
        foot.pack(fill='x', padx=16, pady=(0, 12))
        tk.Label(foot, text=f'Inbox: {inbox}', bg=GLASS, fg=DIM, font=(FONT, 9), anchor='w').pack(side='left', fill='x', expand=True)
        tk.Button(foot, text='Open inbox', command=open_inbox, **BUTTON).pack(side='right')
        self.shown = None
        self.refresh()

    @property
    def alive(self):
        try:
            return bool(self.top.winfo_exists())
        except tk.TclError:
            return False

    def lift(self):
        self.top.deiconify()
        self.top.lift()

    def refresh(self):
        if not self.alive:
            return
        node = self.node
        self.refresh_screens()
        listening = {True: f'listening on port {node.port}', False: f'NOT listening: {node.listen_error}', None: 'starting...'}[node.listening]
        self.me.configure(text=f'This device: {node.name}\n{node.ip}  ·  {listening}', fg=RED if node.listening is False else DIM)
        joining = node.joining()
        self.join_button.configure(text='Stop joining' if joining else 'Join mode (60 s)', fg=CYAN if joining else TEXT)
        peers = sorted(node.peers().values(), key=lambda p: (not p['paired'], p['name'].lower()))
        signature = [(p['id'], p['paired'], p['online'], p['side'], p['addr'], p.get('enabled'), p.get('invited'),
                      p.get('inviting'), p.get('joining'), self.runtime.screens.layout.number(p['id']) if self.runtime is not None else None)
                     for p in peers]
        if signature != self.shown:
            self.shown = signature
            self.build(peers)
        self.top.after(1000, self.refresh)

    def build(self, peers):
        for child in self.body.winfo_children():
            child.destroy()
        paired = [p for p in peers if p['paired']]
        nearby = [p for p in peers if not p['paired']]
        tk.Label(self.body, text='PAIRED  (tick = connected)', bg=GLASS, fg=DIM, font=(FONT, 9, 'bold')).pack(anchor='w', pady=(6, 2))
        if not paired:
            tk.Label(self.body, text='None yet. Tick a device below, or show two open palms on both devices.', bg=GLASS, fg=DIM,
                     font=(FONT, 10)).pack(anchor='w')
        for p in paired:
            row = tk.Frame(self.body, bg=GLASS)
            row.pack(fill='x', pady=2)
            self.tick(row, p['enabled'], lambda on, pid=p['id']: self.node.set_enabled(pid, on))
            colour = GREEN if p['online'] else DIM if p['enabled'] else RED
            tk.Label(row, text=f"● {p['name']}", bg=GLASS, fg=colour, font=(FONT, 11), anchor='w', width=18).pack(side='left')
            tk.Label(row, text=p['addr'] or '', bg=GLASS, fg=DIM, font=(MONO, 9), width=15, anchor='w').pack(side='left')
            no = self.runtime.screens.layout.number(p['id']) if self.runtime is not None else None
            if no:  # placed in the screen layout above: its direction comes from there
                tk.Label(row, text=f"Screen {no} · {p['side'] or '-'}", bg=GLASS, fg=CYAN, font=(FONT, 9), width=14, anchor='w').pack(side='left', padx=4)
            else:
                side = tk.StringVar(value=p['side'] or 'any side')
                menu = tk.OptionMenu(row, side, 'any side', 'left', 'right', command=lambda v, pid=p['id']: self.node.set_side(pid, '' if v == 'any side' else v))
                menu.configure(bg='#0F1B26', fg=TEXT, activebackground='#17324A', relief='flat', highlightthickness=0, font=(FONT, 9), width=7)
                menu.pack(side='left', padx=4)
            tk.Button(row, text='Forget', command=lambda pid=p['id']: self.forget(pid), **{**BUTTON, 'fg': RED}).pack(side='right')
        tk.Label(self.body, text='ON THIS WI-FI, NOT PAIRED  (tick = connect)', bg=GLASS, fg=DIM, font=(FONT, 9, 'bold')).pack(anchor='w', pady=(12, 2))
        if not nearby:
            tk.Label(self.body, text='No other Cameo seen on this network. You can pair by address.', bg=GLASS, fg=DIM,
                     font=(FONT, 10)).pack(anchor='w')
        for p in nearby:
            row = tk.Frame(self.body, bg=GLASS)
            row.pack(fill='x', pady=2)
            self.tick(row, p.get('invited'), lambda on, pid=p['id']: self.node.invite(pid) if on else self.node.uninvite(pid))
            tk.Label(row, text=f"{p['name']}  {p['addr']}", bg=GLASS, fg=TEXT, font=(FONT, 11), anchor='w').pack(side='left')
            state = ('waiting for it to accept (tick this device there, or two open palms)' if p.get('invited') and not p.get('joining')
                     else 'invites this device: tick it to accept' if p.get('inviting')
                     else 'in join mode: tick it to pair' if p.get('joining') else '')
            if state:
                tk.Label(row, text=state, bg=GLASS, fg=AMBER, font=(FONT, 9), anchor='w').pack(side='left', padx=6)

    # -- screens: the layout of the connected devices (drag a tile to place it) ---------------------
    CANVAS_W, CANVAS_H, PAD = 540, 170, 14

    def build_screens(self, top):
        box = tk.Frame(top, bg=GLASS)
        box.pack(fill='x', padx=16, pady=(8, 0))
        tk.Label(box, text='SCREENS  (drag to arrange, like display settings)', bg=GLASS, fg=DIM, font=(FONT, 9, 'bold')).pack(anchor='w')
        self.canvas = tk.Canvas(box, width=self.CANVAS_W, height=self.CANVAS_H, bg='#0B141C', highlightthickness=0)
        self.canvas.pack(fill='x', pady=4)
        row = tk.Frame(box, bg=GLASS)
        row.pack(fill='x')
        tk.Button(row, text='Identify', command=self.runtime.identify, **BUTTON).pack(side='left')
        self.first_button = tk.Button(row, text='Make this Screen 1', command=self.make_first, **BUTTON)
        self.first_button.pack(side='left', padx=6)
        settings = tk.Frame(box, bg=GLASS)
        settings.pack(fill='x', pady=(4, 0))
        for key, text in (('files', 'Receive files on this device'), ('control', 'Allow pointer control from other screens')):
            var = tk.BooleanVar(value=self.runtime.link_settings[key])
            tk.Checkbutton(settings, text=text, variable=var, command=lambda k=key, v=var: self.runtime.set_link_setting(k, v.get()),
                           bg=GLASS, fg=TEXT, activebackground=GLASS, activeforeground=TEXT, selectcolor='#0F1B26',
                           font=(FONT, 10), highlightthickness=0).pack(anchor='w')
        self.selected = self.node.id
        self.drag = None
        self.canvas.tag_bind('tile', '<ButtonPress-1>', self.drag_start)
        self.canvas.tag_bind('tile', '<B1-Motion>', self.drag_move)
        self.canvas.tag_bind('tile', '<ButtonRelease-1>', self.drag_end)
        self.refresh_screens()

    def scale(self, layout):
        tiles = layout.screens.values()
        width = max((t['x'] + t['w'] for t in tiles), default=1)
        height = max((t['y'] + t['h'] for t in tiles), default=1)
        # Room for one more screen on every side, so a tile can be dropped left of / above the others.
        return min((self.CANVAS_W - 2 * self.PAD) / (width * 1.6), (self.CANVAS_H - 2 * self.PAD) / (height * 1.6))

    def refresh_screens(self):
        if not self.alive or self.runtime is None or self.drag:
            return
        layout = self.runtime.screens.layout
        online = {p['id'] for p in self.node.online()}
        signature = (layout.version, layout.by, tuple(sorted(online)), self.selected)
        if signature == self.screens_drawn:
            return
        self.screens_drawn = signature
        c, k = self.canvas, self.scale(layout)
        c.delete('all')
        width = max((t['x'] + t['w'] for t in layout.screens.values()), default=0) * k
        height = max((t['y'] + t['h'] for t in layout.screens.values()), default=0) * k
        self.origin = ((self.CANVAS_W - width) / 2, (self.CANVAS_H - height) / 2)
        for pid, t in sorted(layout.screens.items(), key=lambda item: item[1]['no']):
            me = pid == self.node.id
            colour = CYAN if me else GREEN if pid in online else DIM
            x0, y0 = self.origin[0] + t['x'] * k, self.origin[1] + t['y'] * k
            tag = f'tile-{pid}'
            c.create_rectangle(x0 + 2, y0 + 2, x0 + t['w'] * k - 2, y0 + t['h'] * k - 2, fill='#17324A' if pid == self.selected else '#0F1B26',
                               outline=colour, width=2, tags=('tile', tag))
            c.create_text(x0 + t['w'] * k / 2, y0 + t['h'] * k / 2, text=f"{t['no']}\n{t['name'][:14]}{' (this)' if me else ''}",
                          fill=colour, font=(FONT, 10, 'bold'), justify='center', tags=('tile', tag))
        name = layout.screens.get(self.selected, {}).get('name', '')
        self.first_button.configure(text=f'Make {name[:14] or "this"} Screen 1')

    def tile_at(self, event):
        for tag in self.canvas.gettags('current'):
            if tag.startswith('tile-'):
                return tag[5:]
        return None

    def drag_start(self, event):
        pid = self.tile_at(event)
        if pid:
            self.selected = pid
            self.drag = {'pid': pid, 'x': event.x, 'y': event.y, 'x0': event.x, 'y0': event.y}

    def drag_move(self, event):
        if self.drag:
            self.canvas.move(f"tile-{self.drag['pid']}", event.x - self.drag['x'], event.y - self.drag['y'])
            self.drag.update(x=event.x, y=event.y)

    def drag_end(self, event):
        d, self.drag = self.drag, None
        if not d:
            return
        layout = self.runtime.screens.layout
        t, k = layout.screens[d['pid']], self.scale(layout)
        moved = (event.x - d['x0'], event.y - d['y0'])
        if abs(moved[0]) + abs(moved[1]) > 4:  # a click only selects the tile
            self.runtime.screens.move(d['pid'], int(t['x'] + moved[0] / k), int(t['y'] + moved[1] / k))
        self.screens_drawn = None
        self.refresh_screens()

    def make_first(self):
        self.runtime.screens.make_first(self.selected)

    def tick(self, row, value, changed):
        var = tk.BooleanVar(value=bool(value))
        tk.Checkbutton(row, variable=var, command=lambda: changed(var.get()), bg=GLASS, activebackground=GLASS,
                       selectcolor='#0F1B26', highlightthickness=0).pack(side='left')

    def forget(self, pid):
        self.node.forget(pid)
        if self.runtime is not None:
            self.runtime.screens.forget(pid)

    def toggle_join(self):
        self.node.join_mode(0 if self.node.joining() else 60)

    def pair(self, host, port, name=None):
        self.node.connect(host, int(port), allow_pair=True)
        self.status.set(f'Pairing with {name or host}: it must be in join mode (two open palms there). '
                        'Compare the 6-digit code on both devices and confirm on both.')

    def pair_address(self):
        text = self.address.get().strip()
        if not text:
            return
        host, _, port = text.partition(':')
        if port and not port.isdigit():
            self.status.set('Type an address like 192.168.1.20 or 192.168.1.20:47820')
            return
        self.pair(host, int(port or PORT))

    def show_result(self, ok, text):
        if self.alive:
            self.status.set(text)
