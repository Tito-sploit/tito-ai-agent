"""Core pieces: paths, command policy, runner, audit log, inbox helpers."""
import json
import os
import shlex
import subprocess
import time
import uuid
from pathlib import Path

BASE = Path(os.environ.get("AI_AGENT_HOME", Path.home() / ".local/share/ai-agent"))
INBOX = BASE / "inbox"      # items waiting to be processed
PENDING = BASE / "pending"  # items waiting for your approval
DONE = BASE / "done"        # finished, denied, or failed items
AUDIT = BASE / "audit.log"  # one JSON line per event

for _dir in (INBOX, PENDING, DONE):
    _dir.mkdir(parents=True, exist_ok=True)

# Read-only commands that run without asking.
SAFE_EXE = {
    "ls", "pwd", "whoami", "id", "date", "uname", "uptime",
    "df", "free", "echo", "cat", "head", "tail", "wc",
}

# Never run, even if you approve.
DENY_EXE = {"mkfs", "shutdown", "reboot", "poweroff", "halt"}
ROOT_TARGETS = {"/", "/*", "~", "~/", "~/*", "/home", "/etc", "/usr", "/bin", "/boot"}


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def classify(command: str):
    """Return (decision, reason). decision is 'allow', 'confirm' or 'deny'."""
    try:
        argv = shlex.split(command)
    except ValueError as exc:
        return "deny", f"bad syntax: {exc}"
    if not argv:
        return "deny", "empty command"

    exe = os.path.basename(argv[0])
    args = argv[1:]

    if exe in ("sudo", "doas"):
        inner = [arg for arg in args if not arg.startswith("-")]
        if not inner:
            return "confirm", "root privileges requested"
        decision, reason = classify(shlex.join(inner))
        if decision == "deny":
            return "deny", reason
        return "confirm", "runs with root privileges"

    if exe in DENY_EXE or exe.startswith("mkfs"):
        return "deny", f"{exe} is blocked"
    if exe == "desktop":
        return "allow", "window control through fixed wmctrl/xdotool calls"
    if exe == "rm" and any(arg in ROOT_TARGETS for arg in args):
        return "deny", "rm on a system or home root is blocked"
    if exe == "dd" and any(arg.startswith("of=/dev/") for arg in args):
        return "deny", "writing to a device is blocked"
    if exe in SAFE_EXE:
        return "allow", "read-only command"
    return "confirm", f"{exe} needs your approval"


def run(command: str, timeout: int = 120) -> dict:
    """Run a command without a shell, so pipes and injected syntax do nothing."""
    argv = shlex.split(command)
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        return {"returncode": proc.returncode,
                "stdout": proc.stdout[-4000:],
                "stderr": proc.stderr[-2000:]}
    except FileNotFoundError:
        return {"returncode": 127, "stdout": "", "stderr": f"command not found: {argv[0]}"}
    except subprocess.TimeoutExpired:
        return {"returncode": 124, "stdout": "", "stderr": f"timed out after {timeout}s"}


def audit(event: str, **data):
    entry = {"ts": now(), "event": event, **data}
    with AUDIT.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def write_json(path: Path, data: dict):
    """Write atomically so readers never see a half-written file."""
    tmp = path.with_name("." + path.name + ".part")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def submit(command: str) -> dict:
    item = {"id": uuid.uuid4().hex[:8], "command": command,
            "approved": False, "submitted": now()}
    write_json(INBOX / f"{item['id']}.json", item)
    audit("submitted", id=item["id"], command=command)
    return item
