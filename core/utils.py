from datetime import datetime, timezone

def log(message):
    print(f"[{datetime.now(timezone.utc).isoformat()}] {message}")




## `schemas/__init__.py`


# This file can be empty.
# Its presence tells Python that 'schemas' is a package.
