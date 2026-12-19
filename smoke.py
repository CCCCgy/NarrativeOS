"""Local HTTP smoke test after build. Starts and stops only its own server."""
import json
import subprocess
import time
from urllib.request import Request,build_opener,ProxyHandler
from run import PY,ROOT,ENV,URL,prepare

prepare()
client=build_opener(ProxyHandler({}))
server=subprocess.Popen([str(PY),"-B","-X","utf8","backend/web.py"],cwd=ROOT,env=ENV)
try:
    for _ in range(80):
        if server.poll() is not None:
            raise RuntimeError("Port busy or app failed")
        time.sleep(.25)
        try:
            with client.open(URL+"/api/health",timeout=1) as response:
                assert json.load(response)["status"]=="ok"
            break
        except OSError:
            pass
    else:
        raise TimeoutError("startup")
    assert b'id="app"' in client.open(URL+"/").read()
    assert not json.load(client.open(URL+"/api/p3"))["ready"]
    req=Request(URL+"/api/room/inspect?book=wudu",
        data=json.dumps(dict(text="许禾将钥匙还给了林叔。",draft="她把钥匙递回去。",chapter=1)).encode(),
        headers={"Content-Type":"application/json","Origin":URL,"X-P3":"wudu"})
    assert len(json.load(client.open(req))["alerts"])==1
    assert server.poll() is None
    print("HTTP smoke OK")
finally:
    if server.poll() is None:
        server.terminate()
        server.wait(timeout=10)
