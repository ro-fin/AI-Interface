"""Where the connected screens stand: Screen 1, Screen 2, ... placed side by side like an extended display.

Every device keeps the same layout: tiles in virtual pixels (each tile is its device's screen size), touching edge to
edge, never overlapping. The layout is synced to every connected device; the newest (version, changed_by) wins on all
of them, so the numbers and positions are the same everywhere. It says WHERE the screens are; what each device allows
(receiving files, being controlled from another screen) is that device's own setting and is never synced.

Used by: the Screens panel (drag tiles, Identify, make Screen 1), carrying a grab toward a direction, and the pointer
crossing from one screen into the neighbouring one. Pure: no I/O; sending and saving are callbacks.
"""
EDGES = ('left', 'right', 'up', 'down')
OPPOSITE = {'left': 'right', 'right': 'left', 'up': 'down', 'down': 'up'}
DEFAULT_SCREEN = (1920, 1080)


def _size(screen):
    if isinstance(screen, (list, tuple)) and len(screen) == 2 and all(isinstance(v, int) and 0 < v < 100_000 for v in screen):
        return tuple(screen)
    return DEFAULT_SCREEN


def _overlap(a0, a1, b0, b1):
    return min(a1, b1) - max(a0, b0)


class Layout:
    def __init__(self, screens=None, version=0, by=''):
        self.screens = {}  # node_id -> {'no', 'name', 'x', 'y', 'w', 'h'}
        for pid, t in (screens or {}).items():
            try:
                self.screens[str(pid)[:40]] = {'no': int(t['no']), 'name': str(t.get('name', ''))[:60],
                                               'x': int(t['x']), 'y': int(t['y']), 'w': int(t['w']), 'h': int(t['h'])}
            except (KeyError, TypeError, ValueError):
                continue
        self.version, self.by = int(version), str(by)

    # -- state ------------------------------------------------------------------------------------
    def to_dict(self):
        return {'screens': {pid: dict(t) for pid, t in self.screens.items()}, 'version': self.version, 'by': self.by}

    @classmethod
    def from_dict(cls, d):
        d = d if isinstance(d, dict) else {}
        return cls(d.get('screens') if isinstance(d.get('screens'), dict) else {}, d.get('version', 0) or 0, d.get('by', '') or '')

    def newer_than(self, other):
        return (self.version, self.by) > (other.version, other.by)

    def number(self, pid):
        t = self.screens.get(pid)
        return t['no'] if t else None

    def by_number(self, no):
        return next((pid for pid, t in self.screens.items() if t['no'] == no), None)

    # -- editing ----------------------------------------------------------------------------------
    def ensure(self, pid, name='', screen=None):
        """Adds a device's screen to the right of the others (False when it is already placed: only its name/size follow)."""
        w, h = _size(screen)
        t = self.screens.get(pid)
        if t:
            changed = (t['name'], t['w'], t['h']) != (name or t['name'], w, h)
            t.update(name=name or t['name'], w=w, h=h)
            if changed:
                self._settle(pid)
            return changed
        right = max((o['x'] + o['w'] for o in self.screens.values()), default=0)
        used = {o['no'] for o in self.screens.values()}
        self.screens[pid] = {'no': next(n for n in range(1, len(used) + 2) if n not in used), 'name': name, 'x': right, 'y': 0, 'w': w, 'h': h}
        return True

    def remove(self, pid):
        if self.screens.pop(pid, None) is None:
            return False
        self.renumber()
        return True

    def renumber(self, first=None):
        """Numbers 1..n left to right (then top to bottom); `first` becomes Screen 1."""
        order = sorted(self.screens, key=lambda p: (p != first, self.screens[p]['x'], self.screens[p]['y']))
        for no, pid in enumerate(order, 1):
            self.screens[pid]['no'] = no

    def move(self, pid, x, y):
        """Drops a tile near (x, y): it snaps edge to edge with the nearest other tile and never overlaps one."""
        t = self.screens[pid]
        others = [o for p, o in self.screens.items() if p != pid]
        if not others:
            t['x'], t['y'] = 0, 0
            return
        best = None
        for o in others:
            candidates = [
                (o['x'] - t['w'], min(max(y, o['y'] - t['h'] + 1), o['y'] + o['h'] - 1)),   # left of o
                (o['x'] + o['w'], min(max(y, o['y'] - t['h'] + 1), o['y'] + o['h'] - 1)),   # right of o
                (min(max(x, o['x'] - t['w'] + 1), o['x'] + o['w'] - 1), o['y'] - t['h']),   # above o
                (min(max(x, o['x'] - t['w'] + 1), o['x'] + o['w'] - 1), o['y'] + o['h']),   # below o
            ]
            for cx, cy in candidates:
                if any(_overlap(cx, cx + t['w'], q['x'], q['x'] + q['w']) > 0 and _overlap(cy, cy + t['h'], q['y'], q['y'] + q['h']) > 0
                       for q in others):
                    continue
                d = (cx - x) ** 2 + (cy - y) ** 2
                if best is None or d < best[0]:
                    best = (d, cx, cy)
        if best:
            t['x'], t['y'] = best[1], best[2]
        self._normalise()

    def _settle(self, pid):
        """After a size change: put the tile back against its neighbours without overlap."""
        t = self.screens[pid]
        self.move(pid, t['x'], t['y'])

    def _normalise(self):
        """Keeps the top-left of the whole layout at (0, 0)."""
        if self.screens:
            mx = min(t['x'] for t in self.screens.values())
            my = min(t['y'] for t in self.screens.values())
            for t in self.screens.values():
                t['x'] -= mx
                t['y'] -= my

    # -- reading ----------------------------------------------------------------------------------
    def neighbour(self, pid, edge, frac):
        """The screen touching `pid`'s `edge` at `frac` (0..1 along that edge) and where the pointer enters it:
        (other_id, (nx, ny)) in the other screen's 0..1 coordinates, or None."""
        t = self.screens.get(pid)
        if not t:
            return None
        frac = min(1.0, max(0.0, frac))
        if edge in ('left', 'right'):
            px = t['x'] if edge == 'left' else t['x'] + t['w']
            py = t['y'] + frac * t['h']
            for q, o in self.screens.items():
                touching = o['x'] + o['w'] == px if edge == 'left' else o['x'] == px
                if q != pid and touching and o['y'] <= py < o['y'] + o['h'] + (1 if frac == 1 else 0):
                    return q, (1.0 if edge == 'left' else 0.0, min(1.0, (py - o['y']) / o['h']))
        else:
            px = t['x'] + frac * t['w']
            py = t['y'] if edge == 'up' else t['y'] + t['h']
            for q, o in self.screens.items():
                touching = o['y'] + o['h'] == py if edge == 'up' else o['y'] == py
                if q != pid and touching and o['x'] <= px < o['x'] + o['w'] + (1 if frac == 1 else 0):
                    return q, (min(1.0, (px - o['x']) / o['w']), 1.0 if edge == 'up' else 0.0)
        return None

    def direction(self, src, dst):
        """Which way `dst` stands from `src` ('left' / 'right' / 'up' / 'down'), by the larger offset of their centres."""
        a, b = self.screens.get(src), self.screens.get(dst)
        if not a or not b:
            return ''
        dx = (b['x'] + b['w'] / 2) - (a['x'] + a['w'] / 2)
        dy = (b['y'] + b['h'] / 2) - (a['y'] + a['h'] / 2)
        if abs(dx) >= abs(dy):
            return 'right' if dx > 0 else 'left'
        return 'down' if dy > 0 else 'up'


class LayoutSync:
    """Keeps this device's layout in step with the connected devices.

    send(peer_id, header) sends a frame; save(dict) stores the layout; changed() tells the UI. Every local change bumps
    the version past every version seen and is sent to all; a received layout replaces ours only if it is newer, and
    any device it misses that this one knows is added back (with a new version), so all devices converge."""

    def __init__(self, me, name, screen, layout=None, send=None, online=None, save=None, changed=None):
        self.me = me
        self.layout = layout or Layout()
        self.send = send or (lambda peer, header: False)
        self.online = online or (lambda: [])
        self.save = save or (lambda d: None)
        self.changed = changed or (lambda: None)
        if self.layout.ensure(me, name, screen):
            self.commit(broadcast=False)

    def commit(self, broadcast=True):
        self.layout.version += 1
        self.layout.by = self.me
        self.save(self.layout.to_dict())
        self.changed()
        if broadcast:
            self.broadcast()

    def broadcast(self, only=None):
        frame = {'t': 'layout', **self.layout.to_dict()}
        for p in self.online():
            if only is None or p['id'] == only:
                self.send(p['id'], frame)

    def peer_online(self, pid, name, screen):
        """A device connected: make sure it has a tile, and tell it ours."""
        if self.layout.ensure(pid, name, screen):
            self.commit()
        else:
            self.broadcast(only=pid)

    def on_frame(self, pid, h):
        theirs = Layout.from_dict(h)
        if theirs.newer_than(self.layout):
            mine = self.layout
            self.layout = theirs
            missing = [(p, t) for p, t in mine.screens.items() if p not in theirs.screens and (p == self.me or p in self._online_ids())]
            for p, t in missing:
                self.layout.ensure(p, t['name'], (t['w'], t['h']))
            if missing:
                self.commit()
            else:
                self.save(self.layout.to_dict())
                self.changed()
        elif self.layout.newer_than(theirs):
            self.broadcast(only=pid)  # it is behind: give it ours

    def _online_ids(self):
        return {p['id'] for p in self.online()}

    # -- edits from the panel -----------------------------------------------------------------------
    def move(self, pid, x, y):
        self.layout.move(pid, x, y)
        self.commit()

    def make_first(self, pid):
        self.layout.renumber(first=pid)
        self.commit()

    def forget(self, pid):
        if self.layout.remove(pid):
            self.commit()
