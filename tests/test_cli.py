"""CLI surface tests.

The help text is the first thing anyone runs, so it is worth a test: argparse
formats help with ``%`` interpolation, which means a single unescaped percent
sign in any help string raises ``ValueError: incomplete format`` and takes the
whole command down.
"""

import pytest

from whistle.cli import build_parser


def test_help_renders_without_error():
    with pytest.raises(SystemExit) as excinfo:
        build_parser().parse_args(["--help"])
    assert excinfo.value.code == 0


@pytest.mark.parametrize(
    "command",
    ["serve", "demo", "status", "sync", "gate", "watch", "ship", "pause",
     "guardrail", "bootstrap", "doctor", "prune"],
)
def test_subcommand_help_renders(command):
    with pytest.raises(SystemExit) as excinfo:
        build_parser().parse_args([command, "--help"])
    assert excinfo.value.code == 0


def test_every_help_string_has_escaped_percent():
    """Guard the whole parser, not just the commands we remembered to test."""
    parser = build_parser()
    for action in parser._actions:
        for sub in (getattr(action, "choices", None) or {}).values():
            for sub_action in sub._actions:
                text = sub_action.help or ""
                assert "%%" in text or "%" not in text, (
                    f"{sub.prog} {sub_action.dest} help has an unescaped '%': {text!r}"
                )
