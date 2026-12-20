"""Delegate compatibility CLI execution without changing process or argument behavior."""

import runpy


def run_cli(module: str) -> None:
    """Run a canonical module as the current process's entry point."""
    runpy.run_module(module, run_name="__main__", alter_sys=True)
