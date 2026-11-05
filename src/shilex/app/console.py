"""Minimal text console over the same gateway the desktop UI uses (dev tool)."""

from __future__ import annotations

import sys
from functools import partial

from shilex.app.gateway import CommandGateway
from shilex.app.runtime import CoreRuntime
from shilex.core.events import Event

HELP = "Type a message. Commands: /listen, /stop, /yes <id>, /no <id>, /diag, /quit"


def _print_event(event: Event) -> None:
    p = event.to_json_dict()["payload"]
    if event.type == "transcript.updated" and p["final"]:
        print(f"\n[{p['role']}] {p['text']}")
    elif event.type == "task.updated" and p["change"] in ("created", "state"):
        task = p["task"]
        print(f"  · task {task['title']!r}: {task['state']}")
    elif event.type == "confirmation.requested":
        req = p["request"]
        print(f"  ! CONFIRM {req['preview']['title']} -> /yes {req['id']}  or  /no {req['id']}")
    elif event.type in ("connection.state_changed", "notice", "assistant.state_changed"):
        print(f"  ({event.type}) {p}")


def run_console(runtime: CoreRuntime) -> int:
    runtime.start()
    runtime.subscribe(_print_event)
    print(HELP)
    try:
        for line in sys.stdin:
            text = line.strip()
            if not text:
                continue
            if text == "/quit":
                break
            if text == "/listen":
                runtime.submit(lambda g: g.toggle_listening())
            elif text == "/stop":
                runtime.submit(lambda g: g.interrupt())
            elif text.startswith(("/yes ", "/no ")):
                cmd, _, rid = text.partition(" ")
                approve = cmd == "/yes"
                runtime.submit(
                    partial(CommandGateway.resolve_confirmation, request_id=rid, approve=approve)
                )
            elif text == "/diag":
                report = runtime.submit(lambda g: g.run_diagnostics()).result(30)
                print(report.to_text())
            else:
                runtime.submit(partial(CommandGateway.send_text, text=text))
    except KeyboardInterrupt:
        pass
    finally:
        runtime.stop()
    return 0
