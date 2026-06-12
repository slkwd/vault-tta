import asyncio
import os
import pty
from aiohttp import web

async def websocket_handler(request):
    ws = web.WebSocketResponse()
    await ws.prepare(request)

    pid, fd = pty.fork()

    if pid == 0:
        os.execvp("python3", ["python3", "/opt/vault-tta/main.py"])

    os.set_blocking(fd, False)

    async def read_from_pty():
        while True:
            try:
                data = os.read(fd, 1024)
                if data:
                    await ws.send_str(data.decode(errors="ignore"))
                else:
                    break
            except BlockingIOError:
                await asyncio.sleep(0.01)

    asyncio.create_task(read_from_pty())

    async for msg in ws:
        if msg.type == web.WSMsgType.TEXT:
            os.write(fd, msg.data.encode())

    return ws

app = web.Application()
app.router.add_get("/ws/vault", websocket_handler)

web.run_app(app, host="127.0.0.1", port=8765)
