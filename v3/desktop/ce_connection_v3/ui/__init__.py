"""AOA v3 UI; importing this package starts no application or USB activity."""


def run_app() -> int:
    from .window import run_app as run
    return run()
