"""Shared helpers for editing Jekyll post front matter.

Front matter is treated as an ordered list of ``key: value`` lines so we can
add / replace / remove individual keys without disturbing the rest of the file
(descriptions, tags, titles etc. are left exactly as written).
"""

from __future__ import annotations

import re
from datetime import date

DATE_PREFIX = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})-(.+)$")


def read_post(path: str) -> tuple[list[str], list[str]]:
    """Return (front_matter_lines, body_lines) for a post file."""
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError(f"no front matter: {path}")
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        raise ValueError(f"unterminated front matter: {path}")
    return lines[1:end], lines[end + 1 :]


def write_post(path: str, fm: list[str], body: list[str]) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(["---", *fm, "---", *body]) + "\n")


def _key_pattern(key: str) -> re.Pattern[str]:
    return re.compile(rf"^{re.escape(key)}\s*:")


def get_field(fm: list[str], key: str) -> str | None:
    pat = _key_pattern(key)
    for line in fm:
        if pat.match(line):
            value = line.split(":", 1)[1].strip()
            return value.strip().strip('"').strip("'")
    return None


def has_field(fm: list[str], key: str) -> bool:
    return any(_key_pattern(key).match(line) for line in fm)


def set_field(fm: list[str], key: str, value: str) -> None:
    """Set ``key: value``, collapsing any duplicate occurrences to one."""
    pat = _key_pattern(key)
    first = next((i for i, line in enumerate(fm) if pat.match(line)), None)
    if first is None:
        fm.append(f"{key}: {value}")
        return
    fm[first] = f"{key}: {value}"
    for i in reversed(range(first + 1, len(fm))):
        if pat.match(fm[i]):
            del fm[i]


def remove_field(fm: list[str], key: str) -> None:
    pat = _key_pattern(key)
    fm[:] = [line for line in fm if not pat.match(line)]


def parse_name(filename: str) -> tuple[date, str] | None:
    """Parse ``YYYY-M-D-slug.md`` (non-padded tolerated) -> (date, slug)."""
    base = filename[:-3] if filename.endswith(".md") else filename
    match = DATE_PREFIX.match(base)
    if not match:
        return None
    year, month, day, slug = match.groups()
    try:
        parsed = date(int(year), int(month), int(day))
    except ValueError:
        return None
    return parsed, slug


def norm_date(value: date) -> str:
    return value.strftime("%Y-%m-%d")


def time_part(fm: list[str]) -> str:
    """Preserve an existing HH:MM:SS on the date line, else midnight."""
    match = re.search(r"(\d{2}:\d{2}:\d{2})", get_field(fm, "date") or "")
    return match.group(1) if match else "00:00:00"


def is_draft(fm: list[str]) -> bool:
    value = get_field(fm, "draft")
    return value is not None and value.strip().lower() != "false"
