"""Chinese desktop UI. Importing this package does not start Qt."""


def run_app() -> int:
    from .window import run_app as run
    return run()


__all__ = ["run_app"]
