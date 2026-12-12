"""The pointer crosses into the neighbouring screen: one hand, several computers, like an extended display.

Controlling device (the camera that sees the hand):
  EdgePush       the pointer is held against a screen edge and the hand keeps pushing past it (PUSH_PW palm widths
                 beyond the mapped area, PUSH_S seconds): cross to the screen the layout puts on that edge.
  RemoteControl  while on another screen, hand movement is RELATIVE (the hand starts at the far side of the camera,
                 so absolute mapping would jump): one full camera span = one full screen. Pointing, clicks, right
                 click, double click, scroll and zoom go to that screen as 'input' frames on the input lane; moves are
                 latest-wins at most RATE per second. Pushing past an edge of that screen crosses on (or back home).
Controlled device:
  RemoteReceiver accepts a session only when its own "Allow pointer control" setting is on, and only from that one
                 device; every event runs through this device's own Pointer, so all of its guards apply (physical mouse
                 wins for 1.5 s, held buttons / modifiers block, nothing on the lock screen). Its own hand in front of
                 its own camera wins too. A held button is released whenever the session ends.

Frames: rc_start, rc_ok, rc_refused, rc_end, input {seq, ev}, rc_ack {seq}.
"""
import threading
import time

PUSH_PW = .3        # palm widths past the mapped camera area
PUSH_S = .25        # ... held this long, so brushing the edge never crosses
RATE = 60           # moves per second at most
IDLE_END = 30.0     # no hand for this long: the session ends (the pointer stays on that screen until then)
LOCAL_WINS = .5     # seconds the controlled device ignores remote moves after its own camera saw a hand


def edge_of(x, y, margin):
    """Which edge (camera coordinates, mirrored like the pointer) the hand is past, and how far; (None, 0) inside."""
    hi = 1 - margin
    past = {'left': margin - x, 'right': x - hi, 'up': margin - y, 'down': y - hi}
    edge = max(past, key=past.get)
    return (edge, past[edge]) if past[edge] > 0 else (None, 0.0)


class EdgePush:
    """Pure: update(x, y, unit, margin, now) -> edge once the push has lasted PUSH_S, else None."""

    def __init__(self):
        self.edge, self.since = None, 0.0

    def reset(self):
        self.edge = None

    def update(self, x, y, unit, margin, now):
        edge, past = edge_of(x, y, margin)
        if edge is None or past / (unit or .08) < PUSH_PW:
            self.edge = None
            return None
        if edge != self.edge:
            self.edge, self.since = edge, now
            return None
        if now - self.since >= PUSH_S:
            self.edge = None
            return edge
        return None


class RemoteControl:
    """The controlling side. send(peer, header) sends on the input lane. Not thread-safe: the UI thread only."""

    def __init__(self, send, margin=.12, now=time.monotonic):
        self.send, self.margin, self.now = send, margin, now
        self.target = None
        self.seq = 0
        self.acked = {}

    @property
    def active(self):
        return self.target is not None

    def enter(self, pid, at, hand):
        """Start controlling `pid` with its pointer at `at` (0..1) and the hand now at `hand` (camera coordinates)."""
        self.target, self.pos, self.hand = pid, [min(1, max(0, at[0])), min(1, max(0, at[1]))], hand
        self.over = [0.0, 0.0]
        self.sent_at = 0.0
        self.pending = None
        self.seen_at = self.now()
        self.push_edge, self.push_since = None, 0.0
        self._send({'t': 'rc_start'})
        self._move(force=True)

    def leave(self):
        if self.target:
            self._send({'t': 'rc_end'})
        self.target = None

    def move(self, x, y, unit):
        """The hand pointed at (x, y): moves the remote pointer by the hand's movement. Returns an edge when the hand
        has pushed PUSH_PW palm widths past the remote screen's edge for PUSH_S (the caller asks the layout where that
        leads), else None."""
        now = self.now()
        span = 1 - 2 * self.margin
        dx, dy = (x - self.hand[0]) / span, (y - self.hand[1]) / span
        if now - self.seen_at > .3:
            dx = dy = 0.0  # the hand came back after a gap: no jump
        self.hand, self.seen_at = (x, y), now
        for i, d in ((0, dx), (1, dy)):
            if self.over[i]:
                o = self.over[i] + d
                if o * self.over[i] > 0:  # still past the edge: the pointer stays on it
                    self.over[i] = o
                    continue
                self.over[i], d = 0.0, o  # back inside by what is left
            v = self.pos[i] + d
            self.pos[i] = min(1.0, max(0.0, v))
            self.over[i] = v - self.pos[i]
        self._move()
        ox, oy = self.over
        edge = None
        if abs(ox) >= abs(oy) and ox:
            edge = 'left' if ox < 0 else 'right'
        elif oy:
            edge = 'up' if oy < 0 else 'down'
        if edge is None or max(abs(ox), abs(oy)) * span / (unit or .08) < PUSH_PW:
            self.push_edge = None
            return None
        if edge != self.push_edge:
            self.push_edge, self.push_since = edge, now
            return None
        if now - self.push_since >= PUSH_S:
            self.push_edge, self.over = None, [0.0, 0.0]
            return edge
        return None

    def frac_along(self, edge):
        return self.pos[1] if edge in ('left', 'right') else self.pos[0]

    def click(self, button='left', double=False):
        self._move(force=True)
        self._send({'t': 'input', 'ev': [['click', button, bool(double)]]})

    def wheel(self, direction, zoom=False, amount=120):
        self._send({'t': 'input', 'ev': [['wheel', int(direction), bool(zoom), int(amount)]]})

    def tick(self):
        """Sends a move held back by the rate limit; ends the session after IDLE_END without a hand."""
        if not self.target:
            return False
        if self.pending:
            self._move()
        if self.now() - self.seen_at > IDLE_END:
            self.leave()
            return True
        return False

    def _move(self, force=False):
        now = self.now()
        self.pending = [round(self.pos[0], 5), round(self.pos[1], 5)]
        if force or now - self.sent_at >= 1 / RATE:
            self.sent_at = now
            self._send({'t': 'input', 'ev': [['move', *self.pending]]})
            self.pending = None

    def _send(self, header):
        self.seq += 1
        header['seq'] = self.seq
        self.acked[self.seq] = self.now()
        if len(self.acked) > 256:
            self.acked = dict(list(self.acked.items())[-128:])
        self.send(self.target, header)

    def on_ack(self, h):
        """Round trip of an input frame (seconds), or None."""
        sent = self.acked.pop(h.get('seq'), None)
        return self.now() - sent if sent is not None else None


class RemoteReceiver:
    """The controlled side. pointer: this device's Pointer; allowed(peer_id) -> bool (its own setting, not paused);
    send(peer, header); post(event) for the HUD; size() -> this screen's (width, height)."""

    def __init__(self, pointer, allowed, send, post, size, now=time.monotonic):
        self.pointer, self.allowed, self.send, self.post, self.size, self.now = pointer, allowed, send, post, size, now
        self.lock = threading.Lock()
        self.peer = None
        self.down = set()
        self.local_at = -100.0

    def local_hand(self):
        """This device's own camera saw a hand: its own signs win for a moment."""
        self.local_at = self.now()

    def on_frame(self, pid, h):
        t = h.get('t')
        with self.lock:
            if t == 'rc_start':
                if self.allowed(pid):
                    if self.peer and self.peer != pid:
                        self._end('taken over')
                    self.peer = pid
                    self.send(pid, {'t': 'rc_ok', 'seq': h.get('seq')})
                    self.post({'type': 'controlled', 'peer': pid, 'on': True})
                else:
                    self.send(pid, {'t': 'rc_refused', 'seq': h.get('seq'), 'reason': 'pointer control is off on that device'})
            elif t == 'rc_end' and pid == self.peer:
                self._end('ended')
            elif t == 'input' and pid == self.peer:
                reason = self._input(h.get('ev'))
                self.send(pid, {'t': 'rc_ack', 'seq': h.get('seq'), **({'refused': reason} if reason else {})})

    def end(self, why='ended'):
        with self.lock:
            self._end(why)

    def peer_gone(self, pid):
        with self.lock:
            if pid == self.peer:
                self._end('link lost')

    def _end(self, why):
        if self.peer is None:
            return
        for button in list(self.down):  # never leave a button held down by a device that is gone
            try:
                self.pointer.send([('up', button)])
            except RuntimeError:
                pass
        self.down.clear()
        self.post({'type': 'controlled', 'peer': self.peer, 'on': False, 'why': why})
        self.peer = None

    def _input(self, events):
        if not self.allowed(self.peer):
            self._end('control switched off here')
            return 'off'
        if self.now() - self.local_at < LOCAL_WINS:
            return 'local hand'
        width, height = self.size()
        out = []
        try:
            for ev in events if isinstance(events, list) else []:
                kind = ev[0]
                if kind == 'move':
                    x, y = (min(1.0, max(0.0, float(v))) for v in ev[1:3])
                    out.append(('move', int(round(x * (width - 1))), int(round(y * (height - 1)))))
                elif kind == 'click' and ev[1] in ('left', 'right'):
                    for _ in range(2 if ev[2] else 1):
                        out += [('down', ev[1]), ('up', ev[1])]
                elif kind in ('down', 'up') and ev[1] in ('left', 'right'):
                    out.append((kind, ev[1]))
                    (self.down.add if kind == 'down' else self.down.discard)(ev[1])
                elif kind == 'wheel':
                    amount = max(-1200, min(1200, int(ev[3] if len(ev) > 3 else 120) * (1 if int(ev[1]) > 0 else -1)))
                    out += [('key', 'ctrl', True), ('wheel', amount), ('key', 'ctrl', False)] if ev[2] else [('wheel', amount)]
        except (IndexError, TypeError, ValueError):
            return 'bad input'
        if not out:
            return None
        if self.pointer.physical_moved():
            return 'physical mouse'
        try:
            self.pointer.send(out)  # this device's guards: held buttons / modifiers, the lock screen
        except RuntimeError as error:
            return str(error)[:80]
        self.pointer.remote_moved()
        return None
