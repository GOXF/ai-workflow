"""No shell, no network. One local Rust decision with a bounded timeout."""
import json
import os
from pathlib import Path
import subprocess

from .store import encode

ROOT = Path(__file__).resolve().parents[1]


def decide(op, **facts):
    target = Path(os.environ.get("CARGO_TARGET_DIR", ROOT / "target"))
    binary = target / "release" / ("runnorm-core.exe" if os.name == "nt" else "runnorm-core")
    if not binary.is_file():
        raise RuntimeError("build with cargo build --release --locked -p runnorm-core")
    packet = encode(dict(op=op, **facts)).encode() + b"\n"
    proc = subprocess.run([str(binary.resolve())], input=packet, capture_output=True, timeout=10, check=True)
    result = json.loads(proc.stdout)
    if "error" in result:
        raise ValueError(result["error"])
    return result
