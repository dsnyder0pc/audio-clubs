# D5. Each app has its own path on one domain

- **Status:** decided (dsnyder, 2026-12-08) and implemented in the proof of concept.
- **Decision:** the three apps share one domain and each gets its own path:

  | Path | App |
  | --- | --- |
  | `/` and the other public pages | Communications: the public site |
  | `/members/` | Members app |
  | `/sc/` | SC app |
  | `/api/` | the shared backend |

- **Why:**
  - The home page can be plain static content that search engines index well, instead of an app.
  - Each installed app covers only its own path, so Android always knows which app opens a link. With the Members app at `/`, its scope covered `/sc/` too.
  - One domain keeps one sign-in and one passkey domain (`azavclub.com`) for all three, and the address shows which app you're in (D3).
- **Until the April 2027 cutover:** azavclub.com stays on GoDaddy, so the apps launch on a subdomain of azavclub.com with the same paths. At cutover the subdomain 301s path for path to azavclub.com. Installed apps are tied to their address, so members reinstall once then; passkeys carry over because the RP ID is already `azavclub.com`. Sign-in links in old emails stop working after the move, but they expire within 7 days anyway.
- **Old links:** the placeholder page at `/` forwards app hashes (`#link:`, `#card`, `#join` and so on) and `?next=` to `/members/`, and Nginx sends `/c/TOKEN` card codes to `/members/#card`, so codes already printed or saved keep working.
- **Where it applies:** `members/index.html` and `members/manifest.webmanifest` (scope `/members/`); `settings.MEMBERS_URL` and `MEMBERS_PATH` for every link and redirect the server makes; `deploy.sh`; `ops/templates/nginx-https.conf`; `MembersPathTests` in `server/club/tests/test_membership.py`. Keep `/privacy.html` at the root: Google's OAuth consent screen has that address on file.
