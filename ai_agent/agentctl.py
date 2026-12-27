"""Command-line control: submit, pending, approve, deny, result, log."""
import argparse
import json
import sys

from . import core


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def list_pending():
    items = sorted(core.PENDING.glob("*.json"))
    if not items:
        print("no pending approvals")
    for path in items:
        item = load(path)
        print(f"{item['id']}  {item['command']}   ({item.get('reason', '')})")


def approve(item_id):
    path = core.PENDING / f"{item_id}.json"
    if not path.exists():
        sys.exit(f"no pending item {item_id}")
    item = load(path)
    item["approved"] = True
    core.write_json(core.INBOX / path.name, item)  # the service picks it up again
    path.unlink()
    core.audit("approved", id=item_id, command=item["command"])
    print(f"approved {item_id}")


def deny(item_id):
    path = core.PENDING / f"{item_id}.json"
    if not path.exists():
        sys.exit(f"no pending item {item_id}")
    item = load(path)
    item.update(status="denied", reason="denied by user", finished=core.now())
    core.write_json(core.DONE / path.name, item)
    path.unlink()
    core.audit("denied_by_user", id=item_id, command=item["command"])
    print(f"denied {item_id}")


def show_result(item_id):
    path = core.DONE / f"{item_id}.json"
    if not path.exists():
        print(f"no finished item {item_id} yet")
        return
    print(json.dumps(load(path), ensure_ascii=False, indent=2))


def tail_log(count):
    if not core.AUDIT.exists():
        print("log is empty")
        return
    for line in core.AUDIT.read_text(encoding="utf-8").splitlines()[-count:]:
        print(line)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="agentctl")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_submit = sub.add_parser("submit", help="queue a command")
    p_submit.add_argument("command")
    sub.add_parser("pending", help="show commands waiting for approval")
    p_approve = sub.add_parser("approve", help="approve a pending command")
    p_approve.add_argument("id")
    p_deny = sub.add_parser("deny", help="deny a pending command")
    p_deny.add_argument("id")
    p_result = sub.add_parser("result", help="show the result of a finished command")
    p_result.add_argument("id")
    p_log = sub.add_parser("log", help="show the last audit events")
    p_log.add_argument("-n", type=int, default=20)

    args = parser.parse_args(argv)
    if args.cmd == "submit":
        item = core.submit(args.command)
        print(f"queued {item['id']}")
    elif args.cmd == "pending":
        list_pending()
    elif args.cmd == "approve":
        approve(args.id)
    elif args.cmd == "deny":
        deny(args.id)
    elif args.cmd == "result":
        show_result(args.id)
    elif args.cmd == "log":
        tail_log(args.n)


if __name__ == "__main__":
    main()
