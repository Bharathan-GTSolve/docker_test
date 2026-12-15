"""Exercise the running production gateway with a real RFB client over WebSocket."""
import asyncio
import os
import struct
from aiohttp import BasicAuth, ClientSession, ClientTimeout, CookieJar, WSServerHandshakeError, WSMsgType

BASE = 'http://127.0.0.1:' + os.environ.get('PORT', '10000')


async def main():
    auth = BasicAuth(os.environ.get('GUI_USERNAME', 'calculator'), os.environ['GUI_PASSWORD'])
    async with ClientSession(timeout=ClientTimeout(total=45), cookie_jar=CookieJar(unsafe=True)) as client:
        async with client.get(BASE+'/health') as resp:
            assert resp.status == 200 and (await resp.json())['status'] == 'ok'
        async with client.get(BASE+'/', allow_redirects=False) as resp:
            assert resp.status == 401
        async with client.get(BASE+'/', auth=BasicAuth('bad', 'bad')) as resp:
            assert resp.status == 401
        try:
            await client.ws_connect(BASE+'/websockify', origin=BASE)
        except WSServerHandshakeError as exc:
            assert exc.status == 401
        else:
            raise AssertionError('Unauthenticated WS accepted')
        async with client.get(BASE+'/', auth=auth) as resp:
            assert resp.status == 200 and 'noVNC' in await resp.text()
        for asset in ['/core/rfb.js', '/app/ui.js', '/vendor/pako/lib/zlib/inflate.js']:
            async with client.get(BASE+asset) as resp:
                assert resp.status == 200, asset
        async with client.get(BASE+'/../calculator.py') as resp:
            assert resp.status == 404
        try:
            await client.ws_connect(BASE+'/websockify', origin='http://evil.invalid')
        except WSServerHandshakeError as exc:
            assert exc.status == 403
        else:
            raise AssertionError('Cross-origin WS accepted')
        print('PASS: health, authentication, noVNC assets, path restrictions, origin checks', flush=True)
        async with client.ws_connect(BASE+'/websockify', origin=BASE, protocols=('binary',)) as ws:
            buf = bytearray()
            async def read(n):
                while len(buf) < n:
                    msg = await ws.receive(timeout=20)
                    assert msg.type == WSMsgType.BINARY, msg.type
                    buf.extend(msg.data)
                data = bytes(buf[:n]); del buf[:n]; return data
            version = await read(12)
            assert version.startswith(b'RFB '), version
            await ws.send_bytes(b'RFB 003.008\n')
            count = (await read(1))[0]
            assert count > 0
            assert 1 in await read(count)  # loopback VNC has no separate password; gateway enforces auth
            await ws.send_bytes(b'\x01')
            assert await read(4) == b'\0'*4
            await ws.send_bytes(b'\x01')  # shared ClientInit
            info = await read(24)
            width, height = struct.unpack('!HH', info[:4]); name_len = struct.unpack('!I', info[20:24])[0]
            name = await read(name_len)
            assert (width,height) == (900,800), (width,height)
            try:
                await client.ws_connect(BASE+'/websockify', origin=BASE)
            except WSServerHandshakeError as exc:
                assert exc.status == 409
            else:
                raise AssertionError('Second remote session accepted')
            # Ask for one raw rectangle, proving real framebuffer bytes cross the bridge.
            await ws.send_bytes(struct.pack('!BBHi', 2, 0, 1, 0))
            await ws.send_bytes(struct.pack('!BBHHHH', 3, 0, 0, 0, 32, 32))
            while True:
                kind = (await read(1))[0]
                if kind == 0:
                    header = await read(3); rects = int.from_bytes(header[1:], 'big')
                    assert rects > 0
                    r = await read(12); _, _, w, h, encoding = struct.unpack('!HHHHi', r)
                    assert encoding == 0 and w > 0 and h > 0
                    pixels = await read(w*h*(info[4]//8))
                    assert pixels
                    break
                if kind == 2: continue
                if kind == 3:
                    length = int.from_bytes((await read(7))[3:], 'big'); await read(length); continue
                raise AssertionError(f'Unexpected RFB message {kind}')
            print(f'PASS: real RFB framebuffer {width}x{height}, one-session restriction', flush=True)
        # Verify persistence and reconnect after client closes.
        for _ in range(20):
            try:
                async with client.ws_connect(BASE+'/websockify', origin=BASE) as ws:
                    msg = await ws.receive(timeout=10)
                    assert msg.type == WSMsgType.BINARY and msg.data.startswith(b'RFB ')
                    break
            except WSServerHandshakeError as exc:
                assert exc.status == 409
                await asyncio.sleep(.25)
        else:
            raise AssertionError('Session did not release')
        async with client.get(BASE+'/health') as resp:
            assert resp.status == 200
        print('PASS: reconnect and persistent service', flush=True)


if __name__ == '__main__':
    asyncio.run(main())
