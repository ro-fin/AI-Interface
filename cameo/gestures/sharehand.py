"""The left hand shares files: point at a file, hold index + middle to select it, close the hand to take it, carry the
closed hand out of this camera's view to another device and open it there. The right hand keeps every other sign.

States: idle -> selected (index + middle held still SELECT_HOLD) -> holding (fist held TAKE_HOLD) -> carried (the
closed hand left the camera: the receiving device's camera sees it open). Over a browser window, open palm (PAGE_OPEN)
then fist within PAGE_WINDOW takes the page in one move: idle -> holding. Opening the hand while holding puts it back;
a selection not taken within SELECTED_TTL is let go. Pure: no I/O, time is passed in.

Events: ('share-point', (x, y)) every pointing frame; ('share-select', (x, y)); ('share-take', None);
('share-grab', (palm_x, palm_y)) for open palm -> fist (the runtime takes the browser page under the hand);
('share-carry', (palm_x, palm_y)) where the hand was last seen; ('share-put-back', None); ('share-unselect', why).
"""
import math

from .strokes import UNIT_DEFAULT

SELECT_HOLD = .5      # index + middle held still this long selects what is under the pointer
SELECT_STILL = .3     # palm widths of travel allowed while selecting
TAKE_HOLD = .3        # a fist held this long takes the selection
OPEN_HOLD = .2        # an open hand this long while holding puts it back here
SELECTED_TTL = 15.0   # a selection not taken by then is let go
PAGE_OPEN = .3        # open palm held this long ...
PAGE_WINDOW = 1.5     # ... then a fist starting within this long takes the page (held TAKE_HOLD)
DROPOUT = .3          # a detection gap shorter than this keeps every hold
OPEN = ('palm', 'four', 'three')
CLOSED = ('fist', 'thumb')
IDLE, SELECTED, HOLDING = 'idle', 'selected', 'holding'


class ShareHand:
    def __init__(self):
        self.state = IDLE
        self.pose, self.since, self.anchor = None, 0.0, None
        self.seen_at = -100.0
        self.last = None          # the last left-hand frame (where a carried hand left the view)
        self.fired = False        # one event per hold
        self.selected_at = 0.0
        self.opened_at = -100.0   # when an open palm was last held PAGE_OPEN (idle): the start of open -> close
        self.progress = None      # (sign, 0..1) of a hold in progress, for the HUD's arc

    def update(self, left, now):
        events = []
        self.progress = None
        if not left or not left.get('pose'):
            if now - self.seen_at > DROPOUT:
                if self.state == HOLDING:
                    self.state = IDLE  # the closed hand left this camera: it is carried on
                    events.append(('share-carry', (self.last.get('palm_x', .5), self.last.get('palm_y', .5))))
                self.pose = None
            self.expire(now, events)
            return events
        pose = left['pose']
        position = (left.get('palm_x', left['x']), left.get('palm_y', left['y']))
        unit = left.get('unit') or UNIT_DEFAULT
        family = 'open' if pose in OPEN else 'closed' if pose in CLOSED else pose
        if family != self.pose or now - self.seen_at > DROPOUT:
            self.pose, self.since, self.anchor, self.fired = family, now, position, False
        self.seen_at, self.last = now, left
        held = now - self.since
        if pose == 'point':
            events.append(('share-point', (left['x'], left['y'])))
        elif pose == 'two' and self.state != HOLDING:
            if math.hypot(position[0] - self.anchor[0], position[1] - self.anchor[1]) / unit > SELECT_STILL:
                self.since, self.anchor, held = now, position, 0.0  # a moving hand is not selecting
            self.progress = ('select', min(1, held / SELECT_HOLD))
            if held >= SELECT_HOLD and not self.fired:
                self.fired = True
                self.state, self.selected_at = SELECTED, now
                events.append(('share-select', (left['x'], left['y'])))
        elif family == 'closed' and self.state == SELECTED:
            self.progress = ('take', min(1, held / TAKE_HOLD))
            if held >= TAKE_HOLD:
                self.state, self.fired = HOLDING, True
                events.append(('share-take', None))
        elif family == 'closed' and self.state == IDLE and self.since - self.opened_at <= PAGE_WINDOW and not self.fired:
            self.progress = ('grab page', min(1, held / TAKE_HOLD))
            if held >= TAKE_HOLD:
                self.state, self.fired = HOLDING, True
                events.append(('share-grab', position))
        elif family == 'open' and self.state == IDLE and held >= PAGE_OPEN:
            self.opened_at = now
        elif family == 'open' and self.state == HOLDING and held >= OPEN_HOLD:
            self.state = IDLE
            events.append(('share-put-back', None))
        self.expire(now, events)
        return events

    def expire(self, now, events):
        if self.state == SELECTED and now - self.selected_at > SELECTED_TTL:
            self.state = IDLE
            events.append(('share-unselect', f'not taken within {SELECTED_TTL:g} s'))

    def cancel(self):
        """The runtime let the selection go (nothing under the pointer, or a right-hand grab replaced it)."""
        self.state = IDLE
