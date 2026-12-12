"""The left (share) hand: point, select with index + middle, close to take, leave the view closed to carry it."""
import unittest

from cameo.gestures.sharehand import SELECTED_TTL, ShareHand


def left(pose, x=.5, y=.5):
    return {'pose': pose, 'x': x, 'y': y, 'palm_x': x, 'palm_y': y + .1, 'unit': .08}


class ShareHandTest(unittest.TestCase):
    def setUp(self):
        self.hand, self.now = ShareHand(), 10.0

    def hold(self, frame, seconds):
        events = []
        for _ in range(round(seconds / .04)):
            self.now += .04
            events += self.hand.update(frame, self.now)
        return [name for name, _ in events]

    def test_point_select_take_and_carry(self):
        self.assertIn('share-point', self.hold(left('point'), .2))
        self.assertNotIn('share-select', self.hold(left('two'), .3))  # not yet
        self.assertEqual(self.hold(left('two'), .4).count('share-select'), 1)
        self.assertEqual(self.hold(left('fist'), .5), ['share-take'])
        events = self.hold(None, .5)  # the closed hand leaves the camera
        self.assertEqual(events, ['share-carry'])
        self.assertEqual(self.hand.state, 'idle')

    def test_opening_the_hand_here_puts_it_back(self):
        self.hold(left('two'), .7)
        self.hold(left('fist'), .5)
        self.assertEqual(self.hold(left('palm'), .4), ['share-put-back'])
        self.assertEqual(self.hold(None, .5), [])  # nothing is carried afterwards

    def test_a_fist_without_a_selection_takes_nothing(self):
        self.assertEqual(self.hold(left('fist'), 1), [])
        self.assertEqual(self.hold(None, .5), [])

    def test_a_moving_hand_does_not_select(self):
        events = []
        for i in range(30):
            self.now += .04
            events += self.hand.update(left('two', x=.3 + (i % 2) * .1), self.now)
        self.assertNotIn('share-select', [e[0] for e in events])

    def test_a_brief_detection_gap_keeps_the_hold(self):
        self.hold(left('two'), .7)
        self.hold(left('fist'), .5)
        self.assertEqual(self.hold(None, .2), [])  # under the dropout: still holding
        self.assertEqual(self.hand.state, 'holding')

    def test_open_palm_then_fist_takes_the_page_in_one_move(self):
        self.hold(left('palm'), .4)
        self.assertEqual(self.hold(left('fist'), .5), ['share-grab'])
        self.assertEqual(self.hand.state, 'holding')
        self.assertEqual(self.hold(None, .5), ['share-carry'])

    def test_a_fist_long_after_the_palm_is_not_a_page_grab(self):
        self.hold(left('palm'), .4)
        self.hold(left('point'), 2.0)
        self.assertNotIn('share-grab', self.hold(left('fist'), .5))
        self.hold(left('palm'), .1)  # too short to count as the open palm
        self.assertNotIn('share-grab', self.hold(left('fist'), .5))

    def test_a_selection_not_taken_is_let_go(self):
        self.hold(left('two'), .7)
        self.now += SELECTED_TTL + 1
        self.assertEqual(self.hold(None, .1), ['share-unselect'])


if __name__ == '__main__':
    unittest.main()
