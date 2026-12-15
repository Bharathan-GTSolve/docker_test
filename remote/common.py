import os
import time
from pathlib import Path


def heartbeat_ok(path=None, limit=12):
    try:
        stamp = float(Path(path or os.environ['GUI_HEARTBEAT']).read_text())
        return 0 <= time.monotonic() - stamp < limit
    except (OSError, ValueError, KeyError):
        return False


def settings():
    user = os.environ.get('GUI_USERNAME', 'calculator')
    password = os.environ.get('GUI_PASSWORD', '')
    if not user or ':' in user or not user.isascii() or not password.isascii() or len(password) < 20:
        raise ValueError('Set GUI_USERNAME (ASCII, no colon) and GUI_PASSWORD (ASCII, at least 20 characters).')
    port = int(os.environ.get('PORT', '10000'))
    if not 1024 <= port <= 65535 or port == 5900:
        raise ValueError('PORT must be 1024–65535, except private VNC port 5900.')
    return user, password, port
