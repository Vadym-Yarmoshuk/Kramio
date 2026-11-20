from collections.abc import Callable
from dataclasses import dataclass

NOTIFICATIONS_QUEUE = "commerce.notifications"


@dataclass(frozen=True)
class Handler:
    name: str
    event_type: str
    queue: str
    func: Callable


_BY_EVENT: dict[str, list[Handler]] = {}
_BY_NAME: dict[str, Handler] = {}


def subscribe(event_type, *, name, queue):
    """Register a function as a handler. It must be safe to run more than once."""

    def decorator(func):
        if name in _BY_NAME:
            raise ValueError(f"Event handler {name!r} is already registered.")
        handler = Handler(name=name, event_type=event_type, queue=queue, func=func)
        _BY_NAME[name] = handler
        _BY_EVENT.setdefault(event_type, []).append(handler)
        return func

    return decorator


def handlers_for(event_type):
    return list(_BY_EVENT.get(event_type, ()))


def get_handler(name):
    return _BY_NAME[name]
