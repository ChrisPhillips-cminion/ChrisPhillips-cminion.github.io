# Sharing posts to LinkedIn

Every article is shared to LinkedIn one day after it goes live.

- `post_to_linkedin.py` finds articles dated yesterday that are live (not
  drafts), not already shared, and not opted out, then posts each as the
  authenticated member with the title, description, URL and a link preview.
- `.github/workflows/linkedin-posts.yml` runs it daily at 08:00 UTC
  (articles go live at 06:00 UTC via `publish-scheduled.yml`) and commits
  the share log back to the repo.
- `linkedin_log.json` records what has been shared so nothing goes out twice.
- `linkedin_auth.py` generates the access token when you need a new one.

## One-time setup

1. **Create a LinkedIn app** at <https://www.linkedin.com/developers/apps>
   (any name; link it to a page you admin, e.g. a company/blog page).
2. **Add products**: "Share on LinkedIn" (gives the `w_member_social`
   scope) and "Sign In with LinkedIn using OpenID Connect" (gives `openid`,
   used to look up your member URN).
3. **Add the redirect URL** under the app's Auth tab, exactly:
   `http://localhost:8916/callback`
4. **Generate a token**:

   ```bash
   LINKEDIN_CLIENT_ID=... LINKEDIN_CLIENT_SECRET=... \
       python3 _scripts/linkedin_auth.py
   ```

   Or put `LINKEDIN_CLIENT_ID` / `LINKEDIN_CLIENT_SECRET` in
   `_scripts/.env` (gitignored) and run the script. It opens a browser,
   you approve, and it prints the token plus your member URN.

5. **Add repo secrets** (Settings → Secrets and variables → Actions):
   - `LINKEDIN_ACCESS_TOKEN` — required
   - `LINKEDIN_AUTHOR_URN` — optional (`urn:li:person:...`), skips the
     userinfo lookup at post time

Until `LINKEDIN_ACCESS_TOKEN` exists the workflow skips with a notice
rather than failing.

## Day-to-day

Nothing to do. A day after each article goes live it is shared, and the
log is committed as "Update LinkedIn share log".

- **Opt an article out**: add `linkedin: false` to its front matter.
- **Change the share text**: edit `SHARE_TEMPLATE` in `post_to_linkedin.py`.
  Placeholders: `{title}`, `{description}`, `{url}`, `{hashtags}` (first
  five tags).
- **Replay a missed day**: run the workflow manually from the Actions tab
  with a date, or locally:

  ```bash
  LINKEDIN_ACCESS_TOKEN=... python3 _scripts/post_to_linkedin.py \
      --date 2026-12-09 --apply
  ```

- **Preview without posting**: `python3 _scripts/post_to_linkedin.py`
  (dry run; prints the share text and URL).

## Token expiry

Member tokens last about 60 days. When the workflow starts failing with a
401, rerun `linkedin_auth.py` and update the `LINKEDIN_ACCESS_TOKEN`
secret. Consider setting a calendar reminder; there is no refresh token
for this flow.
