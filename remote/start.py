"""Supervise every runtime process; terminate the service if a child fails."""
import os
import re
import secrets
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from common import heartbeat_ok, settings

BASE = Path(__file__).resolve().parent
children = []
stopping = False


def log(msg):
    print('[STARTUP] ' + msg, flush=True)


def stop(signum, frame):
    global stopping
    stopping = True


def launch(name, args, env):
    p = subprocess.Popen(args, env=env, start_new_session=True)
    children.append((name, p))
    log(f'{name} started (pid={p.pid})')
    return p


def ensure_alive():
    for name, p in children:
        if p.poll() is not None:
            raise RuntimeError(f'{name} exited unexpectedly with status {p.returncode}')


def wait_for(name, predicate, timeout=60):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if stopping:
            raise InterruptedError('shutdown requested')
        ensure_alive()
        if predicate():
            log(name + ' ready')
            return
        time.sleep(.25)
    raise RuntimeError(name + ' readiness timed out')


def x_ready(env):
    try:
        return subprocess.run(['xdpyinfo'], env=env, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=5).returncode == 0
    except subprocess.TimeoutExpired:
        return False


def wait_vnc(timeout=100):
    """Allow slow CPU quotas and TCP fragmentation; validate the whole RFB banner."""
    deadline = time.monotonic() + timeout
    attempt = 0
    while time.monotonic() < deadline:
        if stopping:
            raise InterruptedError('shutdown requested')
        ensure_alive()
        attempt += 1
        try:
            with socket.create_connection(('127.0.0.1', 5900),
                                          timeout=min(3, max(.1, deadline-time.monotonic()))) as sock:
                banner = bytearray()
                read_deadline = min(deadline, time.monotonic() + 15)
                while len(banner) < 12:
                    if stopping:
                        raise InterruptedError('shutdown requested')
                    remaining = read_deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError('RFB banner not received in 15 seconds')
                    sock.settimeout(remaining)
                    chunk = sock.recv(12-len(banner))
                    if not chunk:
                        raise ConnectionError('VNC closed before sending the RFB banner')
                    banner.extend(chunk)
                if not re.fullmatch(rb'RFB [0-9]{3}\.[0-9]{3}\n', banner):
                    raise ValueError(f'Unexpected RFB banner: {bytes(banner)!r}')
                log(f'RFB handshake ready ({bytes(banner).decode().strip()}, attempt {attempt})')
                return
        except (OSError, ValueError) as exc:
            if stopping:
                raise InterruptedError('shutdown requested') from exc
            log(f'RFB readiness attempt {attempt}: {type(exc).__name__}: {exc}')
        time.sleep(1)
    raise RuntimeError(f'RFB handshake readiness timed out after {timeout} seconds; check VNC logs above')


def cleanup():
    for _, p in reversed(children):
        if p.poll() is None:
            try: os.killpg(p.pid, signal.SIGTERM)
            except ProcessLookupError: pass
    deadline = time.monotonic() + 6
    for _, p in reversed(children):
        try: p.wait(timeout=max(.1, deadline-time.monotonic()))
        except subprocess.TimeoutExpired:
            try: os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError: pass
            p.wait()


def main():
    settings()  # fail closed before starting any GUI services
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    display = os.environ.get('GUI_DISPLAY', ':99')
    if not re.fullmatch(r':\d{1,3}', display):
        raise ValueError('GUI_DISPLAY must look like :99')
    with tempfile.TemporaryDirectory(prefix='calculator-') as tmp:
        env = os.environ.copy()
        env.update(DISPLAY=display, XAUTHORITY=tmp+'/Xauthority',
                   XDG_RUNTIME_DIR=tmp, GUI_HEARTBEAT=tmp+'/heartbeat', QT_QPA_PLATFORM='xcb')
        # Only the gateway needs the browser password; don't pass it to X11 or Qt.
        private_env = {k: v for k, v in env.items() if k != 'GUI_PASSWORD'}
        Path(env['XAUTHORITY']).touch(mode=0o600)
        subprocess.run(['xauth', '-f', env['XAUTHORITY'], 'add', display, '.', secrets.token_hex(16)], check=True, env=private_env)
        try:
            launch('Xvfb', ['Xvfb', display, '-screen', '0', '900x800x24', '-s', '0', '-nolisten', 'tcp', '-noreset', '-auth', env['XAUTHORITY']], private_env)
            wait_for('X11 display', lambda: x_ready(private_env))
            launch('Openbox', ['openbox', '--sm-disable', '--config-file', str(BASE/'openbox.xml')], private_env)
            launch('PySide6 GUI', [sys.executable, str(BASE/'gui.py')], private_env)
            wait_for('Qt event loop', lambda: heartbeat_ok(env['GUI_HEARTBEAT']))
            launch('Private VNC', ['x11vnc', '-display', display, '-auth', env['XAUTHORITY'], '-localhost', '-listen', '127.0.0.1', '-no6', '-rfbport', '5900', '-forever', '-shared', '-nopw', '-noremote', '-nolookup', '-wait', '120', '-defer', '100', '-rfbwait', '30000'], private_env)
            wait_vnc()
            launch('HTTP/WebSocket gateway', [sys.executable, str(BASE/'gateway.py')], env)
            while not stopping:
                ensure_alive()
                if not heartbeat_ok(env['GUI_HEARTBEAT'], 25):
                    raise RuntimeError('Qt event loop heartbeat stale')
                time.sleep(1)
            log('Graceful shutdown requested')
        except Exception as exc:
            log(f'Runtime stopping: {exc}')
            raise
        finally:
            cleanup()
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except InterruptedError:
        sys.exit(0)
    except Exception as exc:
        log(f'FATAL: {exc}')
        sys.exit(1)
