"""What a grab picks up for another device (runs on a background thread while the hand carries it):

1. a browser window: the page itself, never a picture of it: the exact address in that window's address bar (UI
   Automation; the Bridge extension when that cannot be read), and which browser it was, so the other device opens it
   in the same one
2. the desktop or an Explorer window: the files under the pointer (or the selection they belong to)
3. any other window: a picture of that window

A page served from this device's own loopback (a web app under development at localhost:3000) would open the OTHER
device's localhost, so its address is rewritten to this device's network address.
"""
from pathlib import Path
import time
from urllib.parse import urlsplit, urlunsplit

from ..control import system
from ..paths import WINDOWS
from ..targets import BROWSERS
from .share import web_url

LOOPBACK = {'localhost', '0.0.0.0', '::1'}


def reachable(url, ip):
    parts = urlsplit(url)
    host = (parts.hostname or '').lower()
    if host in LOOPBACK or host.startswith('127.'):
        return urlunsplit(parts._replace(netloc=ip + (f':{parts.port}' if parts.port else '')))
    return url


def window_picture(hwnd, title, folder):
    from PIL import ImageGrab
    g = system.geometry(hwnd)
    box = (g['x'], g['y'], g['x'] + g['w'], g['y'] + g['h'])
    image = ImageGrab.grab(bbox=box, all_screens=True) if WINDOWS else ImageGrab.grab(bbox=box)
    folder.mkdir(parents=True, exist_ok=True)
    name = ''.join(c for c in title if c.isalnum() or c in ' -_').strip()[:40] or 'window'
    path = folder / f"{name} {time.strftime('%Y-%m-%d %H%M%S')}.png"
    image.save(path)
    return path


def as_url(text):
    """Address bar text -> a full address: browsers hide 'https://' (and 'http://' for local servers)."""
    text = (text or '').strip()
    if not text or text.startswith(('http://', 'https://')) or '://' in text:
        return text
    host = text.split('/')[0].rsplit(':', 1)[0].lower()
    local = host in LOOPBACK or host.startswith('127.')
    return ('http://' if local else 'https://') + text


def page_title(title):
    """'Example Domain - Profile 1 - Microsoft Edge' -> 'Example Domain'."""
    return (title or '').split(' - ')[0].strip()


def page_of(grab, bridge, ip):
    """The page in a grabbed browser window: {'kind': 'link', 'url', 'title', 'label', 'browser'} or None."""
    app = grab.get('app', '')
    if app not in BROWSERS:
        return None
    url = as_url(system.browser_address(grab['hwnd'])) if grab.get('hwnd') else ''
    title = page_title(grab.get('title', ''))
    if not web_url(url) and bridge is not None and bridge.connected:
        try:
            page = bridge.request('page', timeout=1.5) or {}
        except (ConnectionError, TimeoutError, RuntimeError):
            page = {}
        url, title = page.get('url', ''), page.get('title') or title
    if not web_url(url):
        return None
    url = reachable(url, ip)
    return {'kind': 'link', 'url': url, 'title': title, 'label': title or url, 'browser': app}


def resolve(grab, bridge, ip, outbox):
    """grab: {'kind': 'window' | 'mouse', 'at', 'app', 'hwnd', 'title', 'icon'} as Runtime.grab_start recorded it."""
    at, app = grab['at'], grab.get('app', '')
    if grab['kind'] == 'window':
        page = page_of(grab, bridge, ip)
        if page:
            return page
    if (grab['kind'] == 'window' and app == 'explorer') or grab.get('icon') == 'desktop':
        files = system.files_at(*at)
        if files:
            # ahead: real files get their token at the grab and start travelling before the hand leaves.
            return {'kind': 'files', 'paths': files, 'label': files[0].name if len(files) == 1 else f'{files[0].name} and {len(files) - 1} more',
                    'ahead': True}
    if grab['kind'] == 'window' and grab.get('hwnd'):
        path = window_picture(grab['hwnd'], grab.get('title', ''), Path(outbox))
        return {'kind': 'files', 'paths': [path], 'label': f"picture of {grab.get('title') or 'the window'}"}
    return None


def files_under(at):
    """The left hand's selection: the files under the pointer on the desktop or in a folder window (the whole
    selection when the pointer is on a selected item), sent ahead at once. None when the pointer is not on a file."""
    files = system.files_at(*at)
    if not files:
        return None
    return {'kind': 'files', 'paths': files, 'label': files[0].name if len(files) == 1 else f'{files[0].name} and {len(files) - 1} more',
            'ahead': True}


def clean_outbox(outbox, days=2):
    """Window pictures are only needed until they are sent."""
    cutoff = time.time() - days * 86400
    for p in Path(outbox).glob('*.png'):
        try:
            if p.stat().st_mtime < cutoff:
                p.unlink()
        except OSError:
            pass
