"""Thin, defensive wrappers over the macOS Accessibility (AX) API.

Synchronous on purpose: call from a worker thread (asyncio.to_thread).
Every traversal is bounded so a huge UI tree can't hang the caller.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

MAX_NODES = 6000

RETURN_KEYCODE = 36


@dataclass(frozen=True)
class Node:
    element: Any
    role: str
    value: str
    description: str


def is_trusted(prompt: bool = False) -> bool:
    import ApplicationServices as AS

    if prompt:
        options = {AS.kAXTrustedCheckOptionPrompt: True}
        return bool(AS.AXIsProcessTrustedWithOptions(options))
    return bool(AS.AXIsProcessTrusted())


def app_element(pid: int) -> Any:
    import ApplicationServices as AS

    return AS.AXUIElementCreateApplication(pid)


def attr(element: Any, name: str) -> Any:
    import ApplicationServices as AS

    err, value = AS.AXUIElementCopyAttributeValue(element, name, None)
    return value if err == 0 else None


def set_attr(element: Any, name: str, value: Any) -> bool:
    import ApplicationServices as AS

    return bool(AS.AXUIElementSetAttributeValue(element, name, value) == 0)


def node(element: Any) -> Node:
    value = attr(element, "AXValue")
    return Node(
        element=element,
        role=str(attr(element, "AXRole") or ""),
        value=value if isinstance(value, str) else "",
        description=str(attr(element, "AXDescription") or ""),
    )


def walk(root: Any, max_nodes: int = MAX_NODES) -> Iterator[Node]:
    """Breadth-first over the AX tree, bounded by ``max_nodes``."""
    queue, seen = [root], 0
    while queue and seen < max_nodes:
        element = queue.pop(0)
        seen += 1
        yield node(element)
        children = attr(element, "AXChildren") or []
        queue.extend(children)


def walk_in_order(root: Any, max_nodes: int = MAX_NODES) -> Iterator[Node]:
    """Depth-first, in reading order (top to bottom), bounded by ``max_nodes``."""
    stack, seen = [root], 0
    while stack and seen < max_nodes:
        element = stack.pop()
        seen += 1
        yield node(element)
        stack.extend(reversed(attr(element, "AXChildren") or []))


def find(root: Any, predicate: Callable[[Node], bool], max_nodes: int = MAX_NODES) -> Node | None:
    for item in walk(root, max_nodes):
        if predicate(item):
            return item
    return None


def focused(app: Any) -> Node | None:
    element = attr(app, "AXFocusedUIElement")
    return node(element) if element is not None else None


def post_key_to_pid(pid: int, keycode: int) -> None:
    """Send a key press only to the given process (never to the frontmost app)."""
    import Quartz

    for down in (True, False):
        event = Quartz.CGEventCreateKeyboardEvent(None, keycode, down)
        Quartz.CGEventPostToPid(pid, event)
        time.sleep(0.02)


EDITABLE_ROLES = frozenset({"AXTextArea", "AXTextField"})
