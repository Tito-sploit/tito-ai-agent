"""Background loop: takes items from the inbox and applies the policy."""
import json
import shlex
import time
import traceback

from . import core, desktop


def finish(path, item, status, **extra):
    item.update(status=status, finished=core.now(), **extra)
    core.write_json(core.DONE / path.name, item)
    path.unlink(missing_ok=True)
    core.audit(status, id=item["id"], command=item["command"], **extra)


def handle(path):
    item = json.loads(path.read_text(encoding="utf-8"))
    command = item["command"]
    decision, reason = core.classify(command)

    if decision == "deny":
        return finish(path, item, "denied", reason=reason)

    if decision == "confirm" and not item.get("approved"):
        item["reason"] = reason
        core.write_json(core.PENDING / path.name, item)
        path.unlink(missing_ok=True)
        core.audit("awaiting_approval", id=item["id"], command=command, reason=reason)
        return

    argv = shlex.split(command)
    if argv[0] == "desktop":
        result = desktop.dispatch(argv[1:])
    else:
        result = core.run(command)
    finish(path, item, "done", result=result)


def main():
    core.audit("service_started")
    while True:
        for path in sorted(core.INBOX.glob("*.json")):
            try:
                handle(path)
            except Exception as exc:  # the loop must survive any bad item
                core.audit("error", file=path.name, error=str(exc),
                           trace=traceback.format_exc(limit=3))
                try:
                    path.rename(core.DONE / path.name)
                except OSError:
                    pass
        time.sleep(2)


if __name__ == "__main__":
    main()
