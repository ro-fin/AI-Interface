"""The screen layout: Screen 1, 2, 3 placed edge to edge, neighbours for the pointer crossing, and the same layout on
every connected device (in-memory sync between three devices)."""
import unittest

from cameo.link.layout import Layout, LayoutSync


class LayoutTest(unittest.TestCase):
    def three(self):
        layout = Layout()
        layout.ensure('a', 'A', [1920, 1080])
        layout.ensure('b', 'B', [1920, 1080])
        layout.ensure('c', 'C', [1280, 800])
        return layout

    def test_new_screens_line_up_to_the_right_with_the_next_number(self):
        layout = self.three()
        self.assertEqual([(t['no'], t['x'], t['y']) for t in layout.screens.values()], [(1, 0, 0), (2, 1920, 0), (3, 3840, 0)])
        self.assertFalse(layout.ensure('a', 'A', [1920, 1080]))  # already placed

    def test_neighbours_and_where_the_pointer_enters(self):
        layout = self.three()
        self.assertEqual(layout.neighbour('a', 'right', .5), ('b', (0.0, .5)))
        self.assertEqual(layout.neighbour('b', 'left', .25), ('a', (1.0, .25)))
        self.assertIsNone(layout.neighbour('a', 'left', .5))
        self.assertIsNone(layout.neighbour('a', 'up', .5))
        # C is shorter: below its bottom edge, B's right edge leads nowhere.
        self.assertEqual(layout.neighbour('b', 'right', .5)[0], 'c')
        self.assertIsNone(layout.neighbour('b', 'right', .9))

    def test_dragging_a_tile_snaps_it_edge_to_edge_without_overlap(self):
        layout = self.three()
        layout.move('c', 100, 900)  # dropped roughly below A
        c, a = layout.screens['c'], layout.screens['a']
        self.assertEqual(c['y'], a['y'] + a['h'])
        self.assertEqual(layout.neighbour('a', 'down', .5)[0], 'c')
        self.assertEqual(layout.neighbour('c', 'up', .5)[0], 'a')
        layout.move('b', -5000, 0)  # B to the left of A
        self.assertEqual(layout.neighbour('a', 'left', .5)[0], 'b')
        self.assertEqual(min(t['x'] for t in layout.screens.values()), 0)  # kept at the origin
        self.assertEqual(layout.direction('a', 'b'), 'left')
        self.assertEqual(layout.direction('a', 'c'), 'down')

    def test_renumbering_and_make_screen_one(self):
        layout = self.three()
        layout.renumber(first='c')
        self.assertEqual({p: t['no'] for p, t in layout.screens.items()}, {'c': 1, 'a': 2, 'b': 3})
        self.assertEqual(layout.by_number(1), 'c')
        layout.remove('a')
        self.assertEqual(sorted(t['no'] for t in layout.screens.values()), [1, 2])

    def test_a_bad_layout_from_the_network_is_cleaned(self):
        layout = Layout.from_dict({'screens': {'a': {'no': 1, 'x': 0, 'y': 0, 'w': 10, 'h': 10}, 'b': {'no': 'x'}}, 'version': 3})
        self.assertEqual(list(layout.screens), ['a'])
        self.assertEqual(Layout.from_dict('junk').screens, {})


class SyncTest(unittest.TestCase):
    """Three devices, fully connected, frames delivered in order by pump()."""

    def setUp(self):
        self.queue, self.devices, self.links = [], {}, set()
        for pid in 'abc':
            self.devices[pid] = LayoutSync(pid, pid.upper(), [1920, 1080], send=lambda peer, h, pid=pid: self.queue.append((pid, peer, h)),
                                           online=lambda pid=pid: [{'id': q} for q in self.devices if (pid, q) in self.links])

    def connect(self, x, y):
        self.links |= {(x, y), (y, x)}
        self.devices[x].peer_online(y, y.upper(), [1920, 1080])
        self.devices[y].peer_online(x, x.upper(), [1920, 1080])
        self.pump()

    def pump(self):
        for _ in range(200):
            if not self.queue:
                return
            src, dst, h = self.queue.pop(0)
            if (src, dst) in self.links:
                self.devices[dst].on_frame(src, h)
        self.fail('the layout never settled')

    def same_everywhere(self):
        layouts = [d.layout.to_dict()['screens'] for d in self.devices.values()]
        self.assertTrue(all(layout == layouts[0] for layout in layouts), layouts)
        return layouts[0]

    def test_three_devices_agree_on_numbers_and_positions(self):
        self.connect('a', 'b')
        self.connect('b', 'c')
        self.connect('a', 'c')
        screens = self.same_everywhere()
        self.assertEqual(sorted(screens), ['a', 'b', 'c'])
        self.assertEqual(sorted(t['no'] for t in screens.values()), [1, 2, 3])
        # A change made on any device reaches all of them.
        self.devices['c'].move('c', -9999, 0)
        self.pump()
        screens = self.same_everywhere()
        self.assertEqual(min(screens, key=lambda p: screens[p]['x']), 'c')
        self.devices['b'].make_first('b')
        self.pump()
        self.assertEqual(self.same_everywhere()['b']['no'], 1)


if __name__ == '__main__':
    unittest.main()
