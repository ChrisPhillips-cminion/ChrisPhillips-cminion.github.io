#!/usr/bin/env python3
"""Share yesterday's published blog posts to LinkedIn.

Each morning the publishing workflow promotes the day's scheduled articles
(06:00 UTC). This script runs the day after and shares every article whose
filename date matches the target date (default: yesterday) to LinkedIn as
the authenticated member, with the title, description, URL and a link
preview card built from the article front matter.

Rules:

* articles still carrying ``draft:`` (``true`` or ``hidden``) are skipped,
* articles recorded in ``_scripts/linkedin_log.json`` are never shared twice,
* an article can opt out with ``linkedin: false`` in its front matter,
* with no LINKEDIN_ACCESS_TOKEN configured the script skips gracefully
  (exit 0) so the daily workflow stays green before setup is finished.

Dry run by default: prints the share text and target URL. Pass --apply to
post for real. Pass --date YYYY-MM-DD to replay a missed day.

Environment:

  LINKEDIN_ACCESS_TOKEN   member token with the w_member_social scope (required to post)
  LINKEDIN_AUTHOR_URN     e.g. urn:li:person:AbC123; fetched via /v2/userinfo when unset
  LINKEDIN_API_VERSION    LinkedIn-Version header; defaults to the current month
  SITE_URL                overrides the url: setting from _config.yml

Setup instructions live in _scripts/LINKEDIN.md.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from post_utils import get_field, is_draft, norm_date, parse_name, read_post

SCRIPT_DIR = Path(__file__).resolve().parent
LOG_PATH = SCRIPT_DIR / "linkedin_log.json"
CONFIG_PATH = SCRIPT_DIR.parent / "_config.yml"

API_BASE = "https://api.linkedin.com"
MAX_COMMENTARY = 2800  # LinkedIn's hard limit is 3000; keep headroom
MAX_HASHTAGS = 5

# What the share text looks like. Placeholders: {title} {description} {url}
# {hashtags}. Edit freely; the URL also goes into the preview card.
SHARE_TEMPLATE = """{title}

{description}

{url}

{hashtags}"""


def parse_list(value: str | None) -> list[str]:
    """Parse ``APIConnect`` or ``[DataPower, APIConnect]`` into a list."""
    value = (value or "").strip()
    if value.startswith("[") and value.endswith("]"):
        value = value[1:-1]
    return [item.strip().strip("'\"") for item in value.split(",") if item.strip()]


def slugify(text: str) -> str:
    """Jekyll's default slugify: lowercase, non-alphanumerics to hyphens."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def site_base() -> str:
    """Site url + baseurl from _config.yml (SITE_URL env overrides)."""
    url = os.environ.get("SITE_URL", "").strip().rstrip("/")
    baseurl = ""
    if not url and CONFIG_PATH.exists():
        for line in CONFIG_PATH.read_text(encoding="utf-8").splitlines():
            if line.startswith("url:"):
                url = line.split(":", 1)[1].strip().strip("'\"").rstrip("/")
            elif line.startswith("baseurl:"):
                baseurl = line.split(":", 1)[1].strip().strip("'\"").rstrip("/")
    return url + baseurl


def post_url(base: str, file_date: date, slug: str, categories: list[str]) -> str:
    """Build the live permalink: /category/.../YYYY/MM/DD/slug.html."""
    parts = [slugify(c) for c in categories if c]
    parts += [file_date.strftime("%Y/%m/%d"), slug]
    return f"{base}/{'/'.join(parts)}.html"


def load_log() -> dict:
    if LOG_PATH.exists():
        return json.loads(LOG_PATH.read_text(encoding="utf-8"))
    return {}


def save_log(log: dict) -> None:
    LOG_PATH.write_text(
        json.dumps(log, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def api(method: str, path: str, token: str, payload=None, version: str | None = None):
    """Call the LinkedIn API; returns (status, lowercase-headers, body)."""
    headers = {"Authorization": f"Bearer {token}"}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    if version:
        headers["LinkedIn-Version"] = version
    if path.startswith("/rest/"):
        headers["X-Restli-Protocol-Version"] = "2.0.0"
    req = urllib.request.Request(
        API_BASE + path,
        data=json.dumps(payload).encode("utf-8") if payload is not None else None,
        headers=headers,
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read().decode("utf-8")
            lowered = {k.lower(): v for k, v in resp.headers.items()}
            return resp.status, lowered, json.loads(body) if body.strip() else {}
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8", "replace")
        try:
            parsed = json.loads(body) if body.strip() else {}
        except json.JSONDecodeError:
            parsed = {"raw": body}
        lowered = {k.lower(): v for k, v in err.headers.items()}
        return err.code, lowered, parsed


def author_urn(token: str) -> str:
    """The member URN to post as; LINKEDIN_AUTHOR_URN overrides lookup."""
    override = os.environ.get("LINKEDIN_AUTHOR_URN", "").strip()
    if override:
        return override
    status, _, body = api("GET", "/v2/userinfo", token)
    sub = body.get("sub") if status == 200 else None
    if not sub:
        sys.exit(
            f"Could not determine your LinkedIn member URN (/v2/userinfo -> {status}). "
            "Set the LINKEDIN_AUTHOR_URN secret, e.g. urn:li:person:AbC123. "
            "See _scripts/LINKEDIN.md."
        )
    return f"urn:li:person:{sub}"


def share_post(token: str, urn: str, version: str, title: str,
               description: str, url: str, commentary: str) -> str:
    """Create the post; returns the LinkedIn post URN."""
    payload = {
        "author": urn,
        "commentary": commentary[:MAX_COMMENTARY],
        "visibility": "PUBLIC",
        "distribution": {
            "feedDistribution": "MAIN_FEED",
            "targetEntities": [],
            "thirdPartyDistributionChannels": [],
        },
        "lifecycleState": "PUBLISHED",
        "isReshareDisabledByAuthor": False,
        "content": {
            "article": {
                "source": url,
                "title": title[:200],
                "description": description[:256],
            }
        },
    }
    status, headers, body = api("POST", "/rest/posts", token, payload, version)
    if status not in (200, 201):
        hint = ""
        if status in (401, 403):
            hint = (
                "\nHint: the token may have expired (member tokens last about "
                "60 days). Regenerate it with _scripts/linkedin_auth.py and "
                "update the LINKEDIN_ACCESS_TOKEN secret."
            )
        sys.exit(f"LinkedIn API returned {status}: {json.dumps(body)}{hint}")
    return headers.get("x-restli-urn") or headers.get("x-restid") or body.get("id", "")


def compose_share(title: str, description: str, url: str, tags: list[str]) -> str:
    hashtags = " ".join(
        f"#{re.sub(r'[^A-Za-z0-9]', '', tag)}"
        for tag in tags[:MAX_HASHTAGS]
        if re.sub(r"[^A-Za-z0-9]", "", tag)
    )
    return SHARE_TEMPLATE.format(
        title=title, description=description, url=url, hashtags=hashtags
    ).strip()


def find_posts(posts_dir: str, target: date, log: dict) -> list[dict]:
    """Articles dated `target` that are live and not yet shared."""
    found = []
    for path in sorted(glob.glob(os.path.join(posts_dir, "*.md"))):
        name = os.path.basename(path)
        parsed = parse_name(name)
        if parsed is None or norm_date(parsed[0]) != norm_date(target):
            continue
        try:
            fm, _body = read_post(path)
        except ValueError:
            continue
        if is_draft(fm):
            print(f"skip (still draft): {name}")
            continue
        if (get_field(fm, "linkedin") or "").strip().lower() in {"false", "no"}:
            print(f"skip (linkedin: false): {name}")
            continue
        if name[:-3] in log:
            print(f"skip (already shared): {name}")
            continue
        found.append(
            {
                "name": name[:-3],
                "file_date": parsed[0],
                "slug": parsed[1],
                "title": get_field(fm, "title") or parsed[1],
                "description": get_field(fm, "description") or "",
                "categories": parse_list(get_field(fm, "categories")),
                "tags": parse_list(get_field(fm, "tags")),
            }
        )
    return found


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--apply", action="store_true", help="post to LinkedIn for real")
    parser.add_argument(
        "--date", help="share posts published on this date (default: yesterday)"
    )
    parser.add_argument("--posts", default="_posts")
    args = parser.parse_args()

    target = date.fromisoformat(args.date) if args.date else date.today() - timedelta(days=1)
    log = load_log()
    posts = find_posts(args.posts, target, log)

    if not posts:
        print(f"nothing to share for {norm_date(target)}")
        return

    token = os.environ.get("LINKEDIN_ACCESS_TOKEN", "").strip()
    version = (
        os.environ.get("LINKEDIN_API_VERSION", "").strip()
        or date.today().strftime("%Y%m")
    )
    base = site_base()

    if args.apply and not token:
        print("LINKEDIN_ACCESS_TOKEN is not set - skipping. See _scripts/LINKEDIN.md.")
        return

    urn = author_urn(token) if args.apply else ""

    for index, post in enumerate(posts):
        url = post_url(base, post["file_date"], post["slug"], post["categories"])
        text = compose_share(post["title"], post["description"], url, post["tags"])

        print(f"\n=== {post['name']} ===")
        print(f"target: {url}")
        print(text)

        if not args.apply:
            print("(dry run; pass --apply to post)")
            continue

        post_urn = share_post(
            token, urn, version, post["title"], post["description"], url, text
        )
        log[post["name"]] = {
            "url": url,
            "post_urn": post_urn,
            "linkedin_url": f"https://www.linkedin.com/feed/update/{post_urn}"
            if post_urn
            else "",
            "shared_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        save_log(log)
        print(f"shared: {log[post['name']]['linkedin_url'] or post_urn}")
        if index < len(posts) - 1:
            time.sleep(2)  # be polite when a day has multiple articles


if __name__ == "__main__":
    main()
