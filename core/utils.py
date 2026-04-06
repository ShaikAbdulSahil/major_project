from datetime import datetime, timezone
from collections import deque

MAX_LOG_ENTRIES = 1000
_recent_logs = deque(maxlen=MAX_LOG_ENTRIES)

def log(message):
    entry = f"[{datetime.now(timezone.utc).isoformat()}] {message}"
    _recent_logs.append(entry)
    print(entry)


def get_recent_logs(limit: int = 200):
    if limit <= 0:
        return []
    return list(_recent_logs)[-limit:]




## `schemas/__init__.py`


# This file can be empty.
# Its presence tells Python that 'schemas' is a package.
