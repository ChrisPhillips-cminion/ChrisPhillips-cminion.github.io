#!/usr/bin/env python3
"""Make the front-matter date agree with the date in the filename.

Every post in ``_posts/`` is named ``YYYY-MM-DD-slug.md``. Jekyll actually
builds URLs from the *front-matter* date, so a filename of ``2026-12-06-...``
with ``date: 2016-01-01`` publishes at ``/2016/01/01/...``. This script makes
the filename authoritative and rewrites the front-matter ``date`` to match.

It also adds ``sitemap: false`` to every unpublished draft. Drafts are already
excluded from the RSS feed (jekyll-feed skips ``draft: true``) but were still
being emitted into ``sitemap.xml`` at their 2016 URLs.

Dry-run by default. Pass ``--apply`` to write, and ``--rename`` to also
normalise non-padded dates / spaces in filenames.
"""

from __future__ import annotations

import argparse
import glob
import os
import re
from datetime import date

from post_utils import (
    get_field,
    norm_date,
    parse_name,
    read_post,
    set_field,
    time_part,
    write_post,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="write changes")
    parser.add_argument(
        "--rename",
        action="store_true",
        help="normalise non-padded dates and spaces in filenames",
    )
    parser.add_argument("--posts", default="_posts")
    args = parser.parse_args()

    changed = 0
    for path in sorted(glob.glob(os.path.join(args.posts, "*.md"))):
        filename = os.path.basename(path)
        parsed = parse_name(filename)
        if parsed is None:
            print(f"SKIP (no date prefix): {filename}")
            continue
        file_date, slug = parsed
        canonical = norm_date(file_date)

        try:
            fm, body = read_post(path)
        except ValueError as exc:
            print(f"SKIP ({exc})")
            continue

        # Only touch unpublished drafts. Published posts use the front-matter
        # date as their live URL, so rewriting it would break existing links.
        if (get_field(fm, "draft") or "").strip().lower() != "true":
            continue

        actions: list[str] = []

        old_date = get_field(fm, "date") or ""
        match = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", old_date)
        current = None
        if match:
            try:
                current = norm_date(date(*(int(g) for g in match.groups())))
            except ValueError:
                current = None

        # Only rewrite when the date itself differs; leave existing spacing and
        # time untouched so published posts are not needlessly reformatted.
        if current != canonical:
            if match:
                new_date = re.sub(
                    r"^\s*\d{4}-\d{1,2}-\d{1,2}", canonical, old_date
                )
            else:
                new_date = f"{canonical} {time_part(fm)}"
            actions.append(f"date: {old_date!r} -> {new_date!r}")
            set_field(fm, "date", new_date)

        if not get_field(fm, "sitemap"):
            actions.append("add sitemap: false")
            set_field(fm, "sitemap", "false")

        target_name = filename
        if args.rename:
            target_name = f"{canonical}-{slug.replace(' ', '-')}.md"

        if not actions and target_name == filename:
            continue

        changed += 1
        print(f"\n{filename}")
        for action in actions:
            print(f"   {action}")
        if target_name != filename:
            print(f"   rename -> {target_name}")

        if args.apply:
            write_post(path, fm, body)
            if target_name != filename:
                os.rename(path, os.path.join(args.posts, target_name))

    verb = "changed" if args.apply else "would change"
    print(f"\n{changed} post(s) {verb}")
    if not args.apply:
        print("(dry run; pass --apply to write)")


if __name__ == "__main__":
    main()
