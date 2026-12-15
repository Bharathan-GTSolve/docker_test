"""Single-port authenticated noVNC static server and binary WS-to-RFB bridge."""
import asyncio
import base64
import hashlib
import hmac
import logging
import os
import secrets
import time
from pathlib import Path
from urllib.parse import urlsplit
from aiohttp import web, WSMsgType
from common import heartbeat_ok, settings

COOKIE = 'calculator_session'
TTL = 8 * 3600
LOG = logging.getLogger('gateway')


def create_app():
    user, password, port = settings()
    expected = f'{user}:{password}'.encode('ascii')
    signing_key = secrets.token_bytes(32)
    local_http = os.environ.get('GUI_ALLOW_INSECURE_HTTP') == '1'
    if os.environ.get('RENDER') and local_http:
        raise ValueError('Insecure HTTP mode is for local testing only')
    assets = Path(os.environ.get('NOVNC_DIR', '/usr/share/novnc')).resolve()
    if not (assets/'vnc.html').is_file():
        raise RuntimeError('noVNC assets missing')
    busy = False

    def mint():
        stamp = str(int(time.time()) + TTL)
        return stamp + '.' + hmac.new(signing_key, stamp.encode(), hashlib.sha256).hexdigest()

    def valid_cookie(request):
        try:
            stamp, signature = request.cookies.get(COOKIE, '').split('.', 1)
            if not (int(time.time()) < int(stamp) <= int(time.time()) + TTL):
                return False
            correct = hmac.new(signing_key, stamp.encode(), hashlib.sha256).hexdigest()
            return hmac.compare_digest(signature, correct)
        except (ValueError, TypeError):
            return False

    def valid_basic(request):
        try:
            scheme, encoded = request.headers.get('Authorization', '').split(' ', 1)
            return scheme.lower() == 'basic' and hmac.compare_digest(base64.b64decode(encoded, validate=True), expected)
        except (ValueError, TypeError):
            return False

    def origin_ok(request):
        try:
            origin = urlsplit(request.headers.get('Origin', ''))
        except ValueError:
            return False
        allowed_scheme = 'http' if local_http else 'https'
        return (origin.scheme == allowed_scheme and origin.netloc.lower() == request.host.lower()
                and not origin.path and not origin.query and not origin.fragment)

    @web.middleware
    async def auth(request, handler):
        if request.path == '/health':
            return await handler(request)
        cookie = valid_cookie(request)
        basic = valid_basic(request)
        if not (cookie or basic):
            # Small delay discourages rapid guesses; use a random high-entropy password.
            await asyncio.sleep(.25)
            return web.Response(status=401, text='Authentication required', headers={
                'WWW-Authenticate': 'Basic realm="Calculator remote desktop", charset="UTF-8"',
                'Cache-Control': 'no-store'})
        if request.path == '/websockify':
            return await handler(request)
        try:
            response = await handler(request)
        except web.HTTPException as exc:
            response = exc
        response.headers.update({'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
                                 'X-Frame-Options': 'DENY', 'Referrer-Policy': 'no-referrer'})
        if not cookie and basic:
            response.set_cookie(COOKIE, mint(), max_age=TTL, httponly=True, secure=not local_http, samesite='Strict', path='/')
        return response

    async def health(request):
        ok = heartbeat_ok()
        return web.json_response({'status': 'ok' if ok else 'unhealthy'}, status=200 if ok else 503,
                                 headers={'Cache-Control': 'no-store'})

    async def root(request):
        return web.HTTPFound('/vnc.html?autoconnect=1&resize=scale&path=websockify&reconnect=1&quality=5&compression=2')

    async def static(request):
        relative = request.match_info['path']
        # Permit only the browser entry point and its asset trees, not arbitrary files.
        if not (relative == 'vnc.html' or relative.split('/')[0] in {'app','core','vendor','images','locale'}):
            raise web.HTTPNotFound()
        path = (assets/relative).resolve()
        if not path.is_relative_to(assets) or not path.is_file():
            raise web.HTTPNotFound()
        return web.FileResponse(path)

    async def websocket(request):
        nonlocal busy
        if not origin_ok(request):
            raise web.HTTPForbidden(text='WebSocket origin rejected')
        if not heartbeat_ok():
            raise web.HTTPServiceUnavailable(text='GUI is not ready')
        if busy:
            raise web.HTTPConflict(text='One remote session is already active')
        ws = web.WebSocketResponse(protocols=('binary',), heartbeat=25, max_msg_size=2*1024*1024, compress=False)
        if not ws.can_prepare(request).ok:
            raise web.HTTPBadRequest(text='WebSocket upgrade required')
        busy = True
        writer = None
        tasks = []
        try:
            reader, writer = await asyncio.wait_for(asyncio.open_connection('127.0.0.1', 5900), timeout=3)
            await ws.prepare(request)
            LOG.info('Authenticated VNC session connected')

            async def to_vnc():
                async for msg in ws:
                    if msg.type == WSMsgType.BINARY:
                        writer.write(msg.data)
                        await writer.drain()
                    elif msg.type == WSMsgType.TEXT:
                        await ws.close(code=1003, message=b'Binary RFB required')
                        return
                    elif msg.type == WSMsgType.ERROR:
                        return

            async def to_browser():
                while chunk := await reader.read(65536):
                    await ws.send_bytes(chunk)

            tasks = [asyncio.create_task(to_vnc()), asyncio.create_task(to_browser())]
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        except (OSError, asyncio.TimeoutError) as exc:
            LOG.warning('VNC connection ended: %s', type(exc).__name__)
            if not ws.prepared:
                raise web.HTTPServiceUnavailable(text='VNC unavailable')
        finally:
            for task in tasks: task.cancel()
            if tasks: await asyncio.gather(*tasks, return_exceptions=True)
            if writer:
                writer.close()
                try: await writer.wait_closed()
                except OSError: pass
            if ws.prepared: await ws.close()
            busy = False
            LOG.info('Remote session released')
        return ws

    app = web.Application(middlewares=[auth], client_max_size=1024*1024)
    app.router.add_get('/health', health)
    app.router.add_get('/', root)
    app.router.add_get('/websockify', websocket)
    app.router.add_get('/{path:.*}', static)
    return app


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='[GATEWAY] %(message)s')
    _, _, port = settings()
    web.run_app(create_app(), host='0.0.0.0', port=port, access_log=None,
                print=lambda s: LOG.info(s), shutdown_timeout=5)
