"""Bootstrap in isolated storage. Requires Python 3.11+ and Node 22+ for first build."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import webbrowser
import time
from urllib.request import build_opener, ProxyHandler

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"backend"))
from tools.runtime_paths import HOME, TEMP, VALIDATION, require_runtime_path as safe

URL="http://127.0.0.1:18765"
PY=safe(HOME/"env"/("Scripts/python.exe" if os.name=="nt" else "bin/python"))
WEB=safe(HOME/"web")
ENV=dict(os.environ)
for key in ("DEEPSEEK_API_KEY","PYTHONPATH","PYTHONHOME","NODE_OPTIONS","VIRTUAL_ENV"):
    ENV.pop(key,None)


def prepare():
    if sys.version_info<(3,11):
        raise SystemExit("Python 3.11+ required")
    for d in (HOME,TEMP,VALIDATION,HOME/"npm-cache",WEB):
        safe(d).mkdir(exist_ok=True,parents=True)
    ENV.update(TMP=str(TEMP),TEMP=str(TEMP),TMPDIR=str(TEMP),NARRATIVEOS_HOME=str(HOME),
               npm_config_cache=str(HOME/"npm-cache"),PYTHONDONTWRITEBYTECODE="1",
               PIP_DISABLE_PIP_VERSION_CHECK="1",npm_config_update_notifier="false")


def run(*args,cwd=ROOT):
    subprocess.run(list(map(str,args)),cwd=cwd,check=True,env=ENV)


def stamp(name,files,action,artifact):
    digest=hashlib.sha256()
    for p in files:
        digest.update(str(p.relative_to(ROOT)).encode())
        digest.update(p.read_bytes())
    target=safe(HOME/name)
    if not artifact.is_file() or not target.is_file() or target.read_text()!=digest.hexdigest():
        action()
        target.write_text(digest.hexdigest(),encoding="ascii")


def install():
    requirements=ROOT/"requirements.txt"
    def python_deps():
        if not PY.is_file():
            run(sys.executable,"-I","-B","-m","venv","--copies",safe(HOME/"env"))
        run(PY,"-I","-B","-m","pip","install","--isolated","--no-cache-dir",
            "--disable-pip-version-check","--only-binary=:all:","-r",requirements)
        run(PY,"-I","-B","-m","pip","check")
    stamp("python.sha",[requirements],python_deps,PY)


def build():
    src=ROOT/"frontend"
    files=sorted(p for p in src.rglob("*") if p.is_file() and "node_modules" not in p.parts and
                 (p.suffix in {".js",".vue",".css",".mjs",".html"} or p.name in {"package.json","package-lock.json"}))
    def compile_web():
        npm=shutil.which("npm.cmd" if os.name=="nt" else "npm")
        if not npm:
            raise SystemExit("Install Node.js 22+ with npm")
        for f in files:
            dest=safe(WEB/f.relative_to(src))
            dest.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(f,dest)
        run(npm,"ci","--ignore-scripts","--no-audit","--no-fund",cwd=WEB)
        run(npm,"run","build",cwd=WEB)
    stamp("frontend.sha",files,compile_web,safe(WEB/"dist/index.html"))


def serve(browser,online):
    env=ENV.copy()
    if online:
        if not os.environ.get("DEEPSEEK_API_KEY","").strip():
            raise SystemExit("Set DEEPSEEK_API_KEY in the server shell for --online")
        env["DEEPSEEK_API_KEY"]=os.environ["DEEPSEEK_API_KEY"]
    process=subprocess.Popen([str(PY),"-B","-X","utf8","backend/web.py"],cwd=ROOT,env=env)
    try:
        opener=build_opener(ProxyHandler({}))
        for _ in range(80):
            if process.poll() is not None:
                raise SystemExit("Startup failed. Check port 18765.")
            time.sleep(.25)
            try:
                with opener.open(URL+"/api/health",timeout=1) as r:
                    if r.status==200:
                        break
            except OSError:
                pass
        else:
            raise SystemExit("Health check timed out")
        print("NarrativeOS ready:",URL,flush=True)
        if browser:
            webbrowser.open(URL)
        raise SystemExit(process.wait())
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("command",choices=["start","test","build","eval"],nargs="?",default="start")
    parser.add_argument("--online",action="store_true")
    parser.add_argument("--no-browser",action="store_true")
    args=parser.parse_args()
    prepare()
    install()
    if args.command=="eval":
        run(PY,"-B","-X","utf8","eval/perspective.py")
    elif args.command=="test":
        run(PY,"-B","-X","utf8","-m","unittest","discover","-s","tests","-p","test_*.py","-v")
    else:
        build()
        if args.command=="start":
            serve(not args.no_browser,args.online)
