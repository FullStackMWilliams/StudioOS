"""Small parsers for usage values explicitly emitted by provider CLIs."""

import re

_CODEX_TOTAL = re.compile(r"(?im)^tokens\s+used\s*$\s*^\s*([0-9][0-9,]*)\s*$")


def parse_codex_summary(output):
    """Return Codex's reported aggregate token count, or None if ambiguous.

    The CLI summary currently provides only an aggregate. This adapter leaves
    input/output counts unknown rather than attempting to infer a split.
    """
    matches = _CODEX_TOTAL.findall(output)
    if len(matches) != 1:
        return None
    digits = matches[0].replace(",", "")
    if not digits.isdigit():
        return None
    return {"total": int(digits), "input": None, "output": None}
