"""Запуск локального приложения с автоматической остановкой после закрытия вкладок."""
import ctypes
import json
import os
from pathlib import Path
import socket
import sys
import threading
import time
import traceback
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)


def run():
    from backend.data import build_id
    expected = {"app":"FormulaCost","build":build_id()}
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    ports = list(range(17841,17851))
    marker = ROOT / "data" / "last_port.txt"
    if marker.exists():
        last = marker.read_text().strip()
        if last.isdigit() and int(last) in ports:
            ports.remove(int(last))
            ports.insert(0,int(last))
    for port in ports:
        url = f"http://127.0.0.1:{port}/"
        sock = socket.socket()
        try:
            sock.bind(("127.0.0.1",port))
            break
        except OSError:
            sock.close()
            try:
                with opener.open(url+"api/ping",timeout=1) as r:
                    if json.loads(r.read(512)) == expected:
                        if "--no-browser" not in sys.argv:
                            webbrowser.open(url)
                        return
            except (OSError,ValueError):
                continue
    else:
        raise RuntimeError("Нет свободного порта для FormulaCost.")
    marker.write_text(str(port))
    import uvicorn
    from backend import main
    server=uvicorn.Server(uvicorn.Config(main.app, host="127.0.0.1",port=port,
                                          log_config=None,access_log=False,ws="none"))
    def monitor():
        while not server.started:
            time.sleep(.1)
        if "--no-browser" not in sys.argv:
            webbrowser.open(url)
        while True:
            time.sleep(10)
            if time.monotonic()-main.last_use>180:
                server.should_exit=True
                return
    threading.Thread(target=monitor,daemon=True).start()
    server.run(sockets=[sock])


if __name__=="__main__":
    (ROOT/"data").mkdir(exist_ok=True)
    if sys.stderr is None:
        sys.stderr=sys.stdout=open(ROOT/"data"/"run.log","a",encoding="utf-8")
    try:
        run()
    except Exception as exc:
        traceback.print_exc()
        if "--no-browser" not in sys.argv:
            ctypes.windll.user32.MessageBoxW(0,f"Ошибка запуска. Запустите Start.bat.\n{exc}","FormulaCost",16)
        sys.exit(1)
