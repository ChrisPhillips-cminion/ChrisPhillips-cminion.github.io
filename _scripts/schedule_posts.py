#!/usr/bin/env python3
"""Apply a publish schedule to drafts.

Reads ``advent_schedule.json`` (a list of ``{"file": ..., "date": ...}``) and,
for each entry:

* renames the file so its date prefix equals the publish date,
* sets the front-matter ``date`` to the same date,
* adds ``scheduled: <date>`` and ``draft: true``,
* adds ``sitemap: false`` so it stays out of sitemap.xml until published,
* rewrites any ``{% post_url <old-slug> %}`` and
  ``{% link _posts/<old-file>.md %}`` references to the new name.

Nothing goes live here: the daily promoter removes ``draft`` once the
``scheduled`` date arrives.

Dry-run by default. Pass ``--apply`` to write.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re

from post_utils import (
    norm_date,
    parse_name,
    read_post,
    set_field,
    time_part,
    write_post,
)


def update_post_url_refs(posts_dir: str, renames: dict[str, str]) -> int:
    alts = "|".join(map(re.escape, renames))
    post_url_pat = re.compile(r"\{%\s*post_url\s+(" + alts + r")\s*%\}")
    link_pat = re.compile(r"(\{%\s*link\s+_posts/)(" + alts + r")(\.md[^%]*%\})")
    touched = 0
    for path in glob.glob(os.path.join(posts_dir, "*.md")):
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        new_text = post_url_pat.sub(
            lambda m: "{% post_url " + renames[m.group(1)] + " %}", text
        )
        new_text = link_pat.sub(
            lambda m: m.group(1) + renames[m.group(2)] + m.group(3), new_text
        )
        if new_text != text:
            touched += 1
            print(f"   update references in {os.path.basename(path)}")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(new_text)
    return touched


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="write changes")
    parser.add_argument("--posts", default="_posts")
    parser.add_argument(
        "--schedule", default=os.path.join(os.path.dirname(__file__), "advent_schedule.json")
    )
    args = parser.parse_args()

    with open(args.schedule, encoding="utf-8") as fh:
        schedule = json.load(fh)

    def find_by_slug(posts_dir: str, slug: str) -> str | None:
        for candidate in glob.glob(os.path.join(posts_dir, "*.md")):
            parsed_candidate = parse_name(os.path.basename(candidate))
            if parsed_candidate and parsed_candidate[1] == slug:
                return candidate
        return None

    renames: dict[str, str] = {}
    missing = []
    for item in schedule:
        old_name = item["file"]
        parsed = parse_name(old_name)
        if parsed is None:
            missing.append(old_name)
            continue
        slug = parsed[1]
        # Files are renamed to their publish date, so the name in the
        # schedule goes stale after the first run. Fall back to the slug.
        path = os.path.join(args.posts, old_name)
        if not os.path.exists(path):
            path = find_by_slug(args.posts, slug)
            if path is None:
                missing.append(old_name)
                continue
        cur_name = os.path.basename(path)
        publish_date = item["date"]
        new_name = f"{publish_date}-{slug}.md"

        fm, body = read_post(path)
        set_field(fm, "date", f"{publish_date} {time_part(fm)}")
        set_field(fm, "scheduled", publish_date)
        set_field(fm, "draft", "true")
        set_field(fm, "sitemap", "false")

        print(f"{cur_name}\n   -> {new_name}  (scheduled {publish_date})")
        if new_name != cur_name:
            renames[cur_name[:-3]] = new_name[:-3]

        if args.apply:
            write_post(path, fm, body)
            if new_name != cur_name:
                os.rename(path, os.path.join(args.posts, new_name))

    if missing:
        print("\nMISSING / bad filenames:")
        for name in missing:
            print(f"   {name}")

    if renames:
        print("\npost_url references:")
        if args.apply:
            update_post_url_refs(args.posts, renames)
        else:
            for old, new in renames.items():
                print(f"   {old} -> {new}")

    if not args.apply:
        print("\n(dry run; pass --apply to write)")


if __name__ == "__main__":
    main()
