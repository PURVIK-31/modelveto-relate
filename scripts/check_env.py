"""ModelVeto environment check: reports tool availability and versions. Read-only; makes no network calls.

Usage (from repo root):  python scripts/check_env.py
Exit code 0 when every REQUIRED tool is present, 1 otherwise. Optional tools only produce warnings.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

REQUIRED = {
    "git": ["git", "--version"],
    "uv": ["uv", "--version"],
    "node": ["node", "--version"],
    "npm": ["npm", "--version"],
    "relate": ["relate", "--version"],
}
OPTIONAL = {
    "graphify": ["graphify", "--version"],
}
EXPECTED = {"relate": "1.5.0"}


def _candidates(name: str) -> list[str]:
    found = shutil.which(name)
    extra = []
    if name == "relate" and os.name == "nt":
        extra.append(str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "relate" / "relate.exe"))
    if name == "graphify":
        extra.append(str(Path.home() / ".local" / "bin" / ("graphify.exe" if os.name == "nt" else "graphify")))
    return [p for p in [found, *extra] if p and Path(p).exists()]


def _run(cmd: list[str]) -> str | None:
    paths = _candidates(cmd[0])
    if not paths:
        return None
    env = dict(os.environ, DO_NOT_TRACK="1", RELATE_TELEMETRY="0")
    try:
        out = subprocess.run([paths[0], *cmd[1:]], capture_output=True, text=True, timeout=20, env=env)
    except (OSError, subprocess.TimeoutExpired):
        return None
    text = (out.stdout or out.stderr).strip().splitlines()
    return text[0] if text else ""


def main() -> int:
    ok = True
    print(f"python (this interpreter): {sys.version.split()[0]}  [{sys.executable}]")
    for group, tools in (("required", REQUIRED), ("optional", OPTIONAL)):
        for name, cmd in tools.items():
            version = _run(cmd)
            if version is None:
                status = "MISSING" if group == "required" else "missing (optional)"
                ok = ok and group != "required"
            else:
                status = version
                want = EXPECTED.get(name)
                if want and want not in version:
                    status += f"  [WARN expected {want}]"
            print(f"{name:10s} {group:9s} {status}")
    repo = Path(__file__).resolve().parents[1]
    for rel in ("AGENTS.md", "backend/pyproject.toml", ".claude/skills/relate/SKILL.md", ".agents/skills/relate/SKILL.md"):
        print(f"file       {'present' if (repo / rel).exists() else 'MISSING':9s} {rel}")
    print("store      data/modelveto.rl", "present" if (repo / "data/modelveto.rl").exists() else "not generated yet")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
