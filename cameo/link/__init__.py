"""Cameo Link: grab something on one device, open the hand at another paired device, and it arrives there.

node.py     discovery, pairing, encrypted links (the transport)
share.py    the carry protocol: carry, claim, commit, streams, receipts; the drop detector
package.py  the .cameo package (files and folders as one stream / file)
content.py  what a grab picks up (page, files, picture of a window)
ui.py       the Devices window (connect ticks, screen layout, settings) and the pairing prompt
layout.py   Screen 1, 2, 3...: where the connected screens stand, synced to all of them
remote.py   the pointer crossing into the neighbouring screen (controller, receiver, edge push)
"""
