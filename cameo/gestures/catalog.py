"""Every hand sign in one table, built from the live constants (docs/SIGN-PROTOCOL-PLAN.md, phase 5).

GESTURES.md's sign table is this output (python -m cameo signs); tests/test_catalog.py fails when they differ, so the
document cannot drift from the code. Distances are palm widths (pw, about 8 cm), times seconds.
"""
from . import classic as c
from . import sharehand as h
from .signs import SPECS, Circle, Hold, LevelLine

VERIFIED = 'read back'
SENT = 'sent (no read-back exists)'


def _spec(kind, name=None):
    return next(s for s in SPECS if isinstance(s, kind) and (name is None or s.name == name))


def rows():
    volume, brightness = _spec(LevelLine, 'volume-line'), _spec(LevelLine, 'brightness-line')
    circle, sleep = _spec(Circle), _spec(Hold, 'sleep')

    def line(spec, directions, what):
        return (f'Index + middle up, draw a straight line {directions}',
                f'{spec.engage_pw:g} pw along the {"horizontal" if spec.axis == "x" else "vertical"}, drift ≤ {spec.slant:g} of the length, '
                f'turning ≤ {round(spec.turn * 57.2958)}°; then continuous. Ends: fingers released or still {spec.still:g} s = keep; '
                f'fist, or hand lost within {spec.lost_within:g} s of starting = back to where it was',
                f'{what}: {round(spec.gain * 100)} % per palm width from the level at the start, both ways; bar shows start, target, actual',
                VERIFIED)

    return [
        ('Point', 'every frame', 'Move the pointer (One Euro filtered); held still while a measured sign is in control', 'guarded input'),
        ('Point, flick the middle finger up and down', f'point ≥ {c.TAP_MIN_POINT:g} s, middle up < {c.TAP_MAX_FLICK:g} s',
         'Left click where the index pointed before the flick; two flicks = double-click', SENT),
        ('Hold index + middle still', f'{c.RIGHT_CLICK_HOLD:g} s, travel < {c.DRAW_MOVED:g} pw (arc fills)', 'Right click where the index pointed', SENT),
        ('Point, tap the thumb on the index', f'pinch closes below {c.KEY_CLOSED:g} and opens above {c.KEY_OPEN:g} within {c.KEY_HOLD:g} s, '
         f'palm travel < {c.KEY_STILL:g} pw', 'Open what is under the pointer (double-click; taskbar buttons single)', SENT),
        ('Open palm, then fist', f'palm {c.PALM_HOLD:g} s, fist {c.FIST_HOLD:g} s (arc fills), within 4 s', 'Minimize the window under the pointer', VERIFIED),
        ('Fist, then open palm', f'palm within {c.RESTORE_WINDOW:g} s of a new fist, held {c.PALM_HOLD:g} s', 'Restore the window last minimized by sign', VERIFIED),
        ('Thumb + index, pinch or spread', f'settle {c.ZOOM_SETTLE:g} s, hand still (< {c.ZOOM_STILL:g} pw), change ≥ {c.ZOOM_STEP:g}',
         'Zoom in / out (Ctrl+wheel) under the pointer', SENT),
        ('Four fingers, then move the hand up / down', f'four fingers {c.SCROLL_HOLD:g} s; free play {c.SCROLL_DEAD:g} pw',
         'Scroll under the pointer: ' + ', '.join(f'{rate:g}/s at {offset:g} pw' for offset, rate in c.SCROLL_RATES) + ' (exact at any frame rate)', SENT),
        line(volume, 'right / left', 'Volume up / down'),
        line(brightness, 'up / down', 'Brightness up / down'),
        ('Index + middle up, draw a circle', f'turn ≥ {round(circle.turn * 57.2958)}°, fitted radius ≥ {circle.radius:g} pw, '
         f'RMS off the circle ≤ {round(circle.residual * 100)} % of the radius',
         f'Clockwise opens a new Edge window, anticlockwise closes the ones Cameo opened; once per gesture, {circle.cooldown:g} s apart', VERIFIED),
        ('Thumb + index + middle out, then close to a fist', f'open ≥ {c.GRAB_MIN_OPEN:g} s', 'Grab the window or icon under the pointer; open the fingers to drop', VERIFIED),
        ('Four fingers closed, thumb out; open palm drops', f'thumb sign {c.THUMB_GRAB_HOLD:g} s (arc fills)', 'Grab and drop here or on a paired device', VERIFIED),
        ('Grab, then move the closed hand out of view', f'hand gone {c.DROPOUT:g} s while closed', 'Carry it to a paired device', VERIFIED),
        ('Little finger alone, held still', f'countdown from {sleep.engage_s:g} s, sleep at {sleep.commit_s:g} s; moving > {sleep.travel:g} pw or '
         'another pose cancels', 'The computer sleeps', SENT),
        ('Clap (two hands meet)', f'apart > {c.CLAP_APART:g} hand sizes, then touching within {c.CLAP_WINDOW:g} s',
         f'Screenshot to Pictures/Screenshots; other signs wait {c.TWO_HANDS_QUIET:g} s', VERIFIED),
        ('Two open palms, apart, held still', f'both hands palm, gap > {c.CLAP_APART:g} hand sizes, travel < {c.JOIN_STILL:g} pw, '
         f'{c.JOIN_HOLD:g} s (arc fills); while a pairing code shows, a fist held {c.JOIN_FIST:g} s says no',
         'Join devices: accept pairing for 60 s, or say yes to the 6-digit code on screen', VERIFIED),
        ('LEFT hand: point', 'every frame, while the right hand is out of view', 'Move the pointer onto a file', 'guarded input'),
        ('LEFT hand: index + middle, held still', f'{h.SELECT_HOLD:g} s, travel < {h.SELECT_STILL:g} pw (arc fills)',
         'Select the file(s) under the pointer: its token is made and it starts travelling to the connected devices', VERIFIED),
        ('LEFT hand: close to a fist', f'fist {h.TAKE_HOLD:g} s after selecting (within {h.SELECTED_TTL:g} s)', 'Take the selection', VERIFIED),
        ('LEFT hand over a browser: open palm, then fist', f'palm {h.PAGE_OPEN:g} s, fist within {h.PAGE_WINDOW:g} s held {h.TAKE_HOLD:g} s',
         "Take that window's exact page address (and which browser); opens in the same browser on the other device", VERIFIED),
        ('LEFT hand: carry it out of view closed, open it at another device', f'hand gone {h.DROPOUT:g} s while closed; '
         f'opening here ({h.OPEN_HOLD:g} s) puts it back', 'Received there at once (already staged), SHA-256 checked', VERIFIED),
    ]


def markdown():
    lines = ['| Sign | Rule | Action | Checked by |', '| --- | --- | --- | --- |']
    lines += [f'| {sign} | {rule} | {action} | {check} |' for sign, rule, action, check in rows()]
    return '\n'.join(lines)
