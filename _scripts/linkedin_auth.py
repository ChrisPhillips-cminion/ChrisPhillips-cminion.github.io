#!/usr/bin/env python3
"""Get a LinkedIn member access token for the blog share workflow.

Opens your browser to ask for consent, catches the OAuth redirect on a
local server, and prints the access token (plus your member URN) to paste
into the GitHub secrets LINKEDIN_ACCESS_TOKEN and LINKEDIN_AUTHOR_URN.

One-time app setup (detail in _scripts/LINKEDIN.md):

  1. Create an app at https://www.linkedin.com/developers/apps
  2. Add the products "Share on LinkedIn" and
     "Sign In with LinkedIn using OpenID Connect"
  3. Under Auth, add the redirect URL:  http://localhost:8916/callback

Then run:

  LINKEDIN_CLIENT_ID=... LINKEDIN_CLIENT_SECRET=... \\
      python3 _scripts/linkedin_auth.py

or put those two values in _scripts/.env (gitignored) and just run the
script. Scopes requested: openid profile w_member_social.

Member tokens last about 60 days: when the share workflow starts failing
with 401, rerun this and update the LINKEDIN_ACCESS_TOKEN secret.
"""

from __future__ import annotations

import http.server
import json
import secrets
import subprocess
import sys
import threading
import urllib.parse
import urllib.request
from pathlib import Path

PORT = 8916
REDIRECT_URI = f"http://localhost:{PORT}/callback"
AUTH_URL = "https://www.linkedin.com/oauth/v2/authorization"
TOKEN_URL = "https://www.linkedin.com/oauth/v2/accessToken"
USERINFO_URL = "https://api.linkedin.com/v2/userinfo"
SCOPES = "openid profile w_member_social"

ENV_PATH = Path(__file__).resolve().parent / ".env"


def load_env() -> dict[str, str]:
    values = {}
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                values[key.strip()] = value.strip()
    return values


def open_browser(url: str) -> None:
    for command in (["open"], ["xdg-open"], ["firefox"]):
        try:
            subprocess.run([*command, url], check=True, timeout=5)
            return
        except (FileNotFoundError, subprocess.SubprocessError):
            continue
    print(f"Open this URL in your browser:\n\n  {url}\n")


def exchange_code(code: str, client_id: str, client_secret: str) -> dict:
    data = urllib.parse.urlencode(
        {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": REDIRECT_URI,
            "client_id": client_id,
            "client_secret": client_secret,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        TOKEN_URL, data=data, headers={"Content-Type": "application/x-www-form-urlencoded"}
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> None:
    env = load_env()
    client_id = env.get("LINKEDIN_CLIENT_ID") or ""
    client_secret = env.get("LINKEDIN_CLIENT_SECRET") or ""
    if not client_id or not client_secret:
        sys.exit(
            "Set LINKEDIN_CLIENT_ID and LINKEDIN_CLIENT_SECRET (env vars or "
            "_scripts/.env). See _scripts/LINKEDIN.md."
        )

    state = secrets.token_urlsafe(16)
    auth_url = AUTH_URL + "?" + urllib.parse.urlencode(
        {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": REDIRECT_URI,
            "state": state,
            "scope": SCOPES,
        }
    )

    result: dict = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 - http.server naming
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if self.path.startswith("/callback") and "code" in query:
                result["code"] = query["code"][0]
                result["state"] = query.get("state", [""])[0]
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(b"<h2>Token received - you can close this tab.</h2>")
            else:
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b"unexpected request")

        def log_message(self, *_args) -> None:  # silence the default logging
            pass

    server = http.server.HTTPServer(("localhost", PORT), Handler)
    thread = threading.Thread(target=server.handle_request, daemon=True)
    thread.start()

    print(f"Requesting scopes: {SCOPES}")
    open_browser(auth_url)
    print("Waiting for the redirect on http://localhost:%d/callback ..." % PORT)
    thread.join(timeout=300)
    server.server_close()

    if not result.get("code"):
        sys.exit("No authorization code received (timed out or denied).")
    if result.get("state") != state:
        sys.exit("OAuth state mismatch - possible CSRF; aborting.")

    tokens = exchange_code(result["code"], client_id, client_secret)
    access_token = tokens.get("access_token", "")
    expires_in = tokens.get("expires_in", "?")
    if not access_token:
        sys.exit(f"Token exchange failed: {json.dumps(tokens)}")

    sub = ""
    try:
        req = urllib.request.Request(
            USERINFO_URL, headers={"Authorization": f"Bearer {access_token}"}
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            sub = json.loads(resp.read().decode("utf-8")).get("sub", "")
    except Exception as err:  # noqa: BLE001 - informational only
        print(f"(could not fetch /v2/userinfo: {err})")

    print("\nSuccess. Add these as GitHub repository secrets:\n")
    print(f"  LINKEDIN_ACCESS_TOKEN = {access_token}")
    if sub:
        print(f"  LINKEDIN_AUTHOR_URN   = urn:li:person:{sub}   (optional)")
    print(f"\nToken expires in {expires_in} seconds (~{int(expires_in) / 86400:.0f} days).")
    print("Rerun this script and update the secret when it expires.")


if __name__ == "__main__":
    main()
