"""Portable runtime boundary. Set NARRATIVEOS_HOME to a dedicated absolute directory."""
import os
from pathlib import Path

SOURCE_ROOT=Path(__file__).resolve().parents[2]
HOME=Path(os.environ.get("NARRATIVEOS_HOME",str(SOURCE_ROOT/".runtime")))
if not HOME.is_absolute() or HOME.resolve()!=HOME or HOME==HOME.parent or HOME==SOURCE_ROOT:
    raise ValueError("Use an absolute, non-redirected dedicated runtime directory")


def require_runtime_path(value):
    path=Path(value)
    if (".." in path.parts or not path.is_relative_to(HOME) or path.resolve()!=path
            or HOME.resolve()!=HOME or path.is_symlink() or getattr(path,"is_junction",lambda:False)()):
        raise ValueError("Unexpected path outside local state")
    return path


VALIDATION=require_runtime_path(HOME/"state")
TEMP=require_runtime_path(HOME/"temp")
EVIDENCE=require_runtime_path(HOME/"test-output")
