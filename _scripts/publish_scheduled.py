#!/usr/bin/env python3
"""Publish drafts whose scheduled date has arrived.

A draft is promoted when it has ``draft: true`` *and* a ``scheduled: YYYY-MM-DD``
front-matter date that is today or earlier. Promotion means:

* remove ``draft`` (so it shows on the home page / author / category pages),
* remove ``scheduled``,
* remove ``sitemap: false`` (so it enters sitemap.xml),
* keep the front-matter ``date`` in sync with the filename.

The ``scheduled`` marker is what protects parked drafts (old stubs with past
dates) from being swept live: only posts you explicitly scheduled are touched.

Dry-run by default. Pass ``--apply`` to write. Pass ``--git`` to commit and push
the promoted posts (used by the GitHub Actions workflow).
"""

from __future__ import annotations

import argparse
import glob
import os
import subprocess
from datetime import date

from post_utils import (
    get_field,
    norm_date,
    parse_name,
    read_post,
    remove_field,
    set_field,
    time_part,
    write_post,
)


def git(*args: str) -> None:
    subprocess.run(["git", *args], check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="write changes")
    parser.add_argument("--git", action="store_true", help="commit and push changes")
    parser.add_argument("--posts", default="_posts")
    parser.add_argument(
        "--today",
        help="override today's date (YYYY-MM-DD) for testing / backfill",
    )
    args = parser.parse_args()

    today = date.fromisoformat(args.today) if args.today else date.today()

    promoted: list[str] = []
    skipped_mismatch: list[str] = []

    for path in sorted(glob.glob(os.path.join(args.posts, "*.md"))):
        try:
            fm, body = read_post(path)
        except ValueError:
            print(f"SKIP (no front matter): {os.path.basename(path)}")
            continue
        draft = get_field(fm, "draft")
        scheduled = get_field(fm, "scheduled")

        if str(draft).lower() != "true" or not scheduled:
            continue
        try:
            sched_date = date.fromisoformat(scheduled)
        except ValueError:
            print(f"WARN bad scheduled value {scheduled!r} in {os.path.basename(path)}")
            continue
        if sched_date > today:
            continue

        filename = os.path.basename(path)
        parsed = parse_name(filename)
        if parsed is not None and norm_date(parsed[0]) != scheduled:
            skipped_mismatch.append(filename)
            print(
                f"WARN filename date {norm_date(parsed[0])} != scheduled {scheduled}: {filename}"
            )

        title = get_field(fm, "title") or filename
        remove_field(fm, "draft")
        remove_field(fm, "scheduled")
        remove_field(fm, "sitemap")
        if parsed is not None:
            set_field(fm, "date", f"{norm_date(parsed[0])} {time_part(fm)}")

        promoted.append(title)
        print(f"promote {filename}  ({scheduled})")
        if args.apply:
            write_post(path, fm, body)

    if not promoted:
        print("nothing to publish")
        return

    if not args.apply:
        print(f"\n{len(promoted)} post(s) would be promoted")
        print("(dry run; pass --apply to write)")
        return

    print(f"\n{len(promoted)} post(s) promoted")

    if args.git:
        git("add", "-A")
        staged = subprocess.run(
            ["git", "diff", "--cached", "--quiet"]
        ).returncode
        if staged != 0:
            message = "Published: " + "; ".join(promoted)
            git("commit", "-m", message)
            # In GitHub Actions HEAD can be detached; push explicitly to the
            # workflow's branch. Locally, fall back to the configured upstream.
            branch = os.environ.get("GITHUB_REF_NAME")
            if branch:
                git("push", "origin", f"HEAD:{branch}")
            else:
                git("push")
        else:
            print("no changes to commit")

    if skipped_mismatch:
        print("\nre-date mismatches to fix manually:")
        for name in skipped_mismatch:
            print(f"   {name}")


if __name__ == "__main__":
    main()
