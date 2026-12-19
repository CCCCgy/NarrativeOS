"""Loopback-only public demo, no desktop integrations."""
import os
from fastapi import FastAPI, Request
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from sample_story import CHAPTERS, BLOCKS
from tools.runtime_paths import HOME,require_runtime_path

PORT=18765
HOST=f"127.0.0.1:{PORT}"


def create_app():
    from live_api import attach
    app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    @app.middleware("http")
    async def local(request:Request,call_next):
        if request.headers.get("host")!=HOST or request.headers.get("origin","http://"+HOST)!="http://"+HOST:
            return Response(status_code=403)
        response=await call_next(request)
        response.headers["Cache-Control"]="no-store"
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["X-Frame-Options"]="DENY"
        return response
    @app.get("/api/health")
    def health():
        return {"status":"ok","sample":"wudu"}
    attach(app,BLOCKS)
    app.mount("/",StaticFiles(directory=require_runtime_path(HOME/"web"/"dist"),html=True))
    return app


if __name__=="__main__":
    import uvicorn
    uvicorn.run(create_app(),host="127.0.0.1",port=PORT,access_log=False)
