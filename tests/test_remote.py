"""The pointer crossing into another screen: edge push, relative moves, and the controlled side's guards (its own
setting, its physical mouse, its own hand, releasing a held button when the link drops). No real input is sent."""
import unittest

from cameo.link.remote import PUSH_S, EdgePush, RemoteControl, RemoteReceiver


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class FakePointer:
    def __init__(self):
        self.sent, self.physical, self.guard = [], False, None

    def send(self, events):
        if self.guard:
            raise RuntimeError(self.guard)
        self.sent.extend(events)

    def physical_moved(self):
        return self.physical

    def remote_moved(self):
        pass


class Pair:
    """A controller wired straight to a receiver (frames delivered at once)."""

    def __init__(self, allowed=True):
        self.clock, self.pointer, self.posts, self.replies = Clock(), FakePointer(), [], []
        self.allowed = allowed
        self.rx = RemoteReceiver(self.pointer, lambda pid: self.allowed, lambda pid, h: self.replies.append(h), self.posts.append,
                                 lambda: (1001, 501), now=self.clock)
        self.tx = RemoteControl(lambda pid, h: self.rx.on_frame('ctrl', h), margin=.1, now=self.clock)

    def step(self, x, y, unit=.08, dt=.02):
        self.clock.t += dt
        return self.tx.move(x, y, unit)


class EdgePushTest(unittest.TestCase):
    def test_a_push_past_the_edge_must_be_deep_and_held(self):
        push, t = EdgePush(), 0.0
        self.assertIsNone(push.update(.99, .5, .08, .12, t))           # 0.11 past (1.4 pw): deep enough, not held yet
        self.assertIsNone(push.update(.99, .5, .08, .12, t + .1))
        self.assertEqual(push.update(.99, .5, .08, .12, t + PUSH_S + .01), 'right')
        self.assertIsNone(push.update(.89, .5, .08, .12, t + 1))        # inside the mapped area
        self.assertIsNone(push.update(.9, .5, .08, .12, t + 2))         # 0.02 past = 0.25 pw: too shallow


class RemoteTest(unittest.TestCase):
    def test_moves_are_relative_and_land_in_the_other_screens_pixels(self):
        pair = Pair()
        pair.tx.enter('b', (0.0, .5), hand=(.5, .5))
        self.assertTrue(pair.rx.peer)
        self.assertEqual(pair.pointer.sent[-1], ('move', 0, 250))
        pair.step(.9, .5)  # right by 0.4 of the camera's 0.8 span = half the screen
        self.assertEqual(pair.pointer.sent[-1], ('move', 500, 250))
        pair.step(.1, .5)  # left by a whole span: clamped at the edge, the rest is a push past it
        self.assertEqual(pair.pointer.sent[-1], ('move', 0, 250))
        pair.step(.5, .5)  # moving back first takes back that push: the pointer stays at the edge
        self.assertEqual(pair.pointer.sent[-1], ('move', 0, 250))
        pair.tx.click()
        self.assertEqual(pair.pointer.sent[-2:], [('down', 'left'), ('up', 'left')])
        pair.tx.wheel(1, zoom=True)
        self.assertEqual(pair.pointer.sent[-3:], [('key', 'ctrl', True), ('wheel', 120), ('key', 'ctrl', False)])

    def test_pushing_past_the_remote_edge_returns_that_edge_once_held(self):
        pair = Pair()
        pair.tx.enter('b', (0.0, .5), hand=(.5, .5))
        edges = [pair.step(.5 - .05 * i, .5) for i in range(1, 4)]  # moving left past the left edge, 0.15 of the screen
        edges += [pair.step(.35, .5, dt=.1) for _ in range(4)]       # held there
        self.assertEqual([e for e in edges if e], ['left'])

    def test_control_is_refused_when_that_device_does_not_allow_it(self):
        pair = Pair(allowed=False)
        pair.tx.enter('b', (.5, .5), hand=(.5, .5))
        self.assertEqual(pair.replies[0]['t'], 'rc_refused')
        self.assertEqual(pair.pointer.sent, [])

    def test_the_physical_mouse_and_the_local_hand_win(self):
        pair = Pair()
        pair.tx.enter('b', (.5, .5), hand=(.5, .5))
        sent = len(pair.pointer.sent)
        pair.pointer.physical = True
        pair.step(.6, .5, dt=.05)
        self.assertEqual(len(pair.pointer.sent), sent)
        self.assertEqual(pair.replies[-1]['refused'], 'physical mouse')
        pair.pointer.physical = False
        pair.rx.local_hand()
        pair.step(.7, .5, dt=.05)
        self.assertEqual(pair.replies[-1]['refused'], 'local hand')
        pair.clock.t += 1
        pair.step(.75, .5, dt=.05)
        self.assertGreater(len(pair.pointer.sent), sent)

    def test_guards_on_the_controlled_device_refuse_input(self):
        pair = Pair()
        pair.tx.enter('b', (.5, .5), hand=(.5, .5))
        pair.pointer.guard = 'Secure desktop or locked session; input is disabled'
        pair.tx.click()
        self.assertIn('locked', pair.replies[-1]['refused'])

    def test_a_held_button_is_released_when_the_link_drops(self):
        pair = Pair()
        pair.tx.enter('b', (.5, .5), hand=(.5, .5))
        pair.rx.on_frame('ctrl', {'t': 'input', 'seq': 99, 'ev': [['down', 'left']]})
        pair.rx.peer_gone('ctrl')
        self.assertEqual(pair.pointer.sent[-1], ('up', 'left'))
        self.assertIsNone(pair.rx.peer)
        self.assertFalse(pair.posts[-1]['on'])

    def test_switching_control_off_ends_the_session(self):
        pair = Pair()
        pair.tx.enter('b', (.5, .5), hand=(.5, .5))
        pair.allowed = False
        pair.step(.6, .5, dt=.05)
        self.assertIsNone(pair.rx.peer)

    def test_no_hand_for_a_long_time_ends_it(self):
        pair = Pair()
        pair.tx.enter('b', (.5, .5), hand=(.5, .5))
        pair.clock.t += 31
        self.assertTrue(pair.tx.tick())
        self.assertFalse(pair.tx.active)
        self.assertIsNone(pair.rx.peer)


if __name__ == '__main__':
    unittest.main()
