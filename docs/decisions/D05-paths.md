# D5. Each app has its own path on one domain

- **Status:** decided (dsnyder, 2026-12-08) and built.

## What holds

- **One domain, a path per app:**

  | Path | App |
  | --- | --- |
  | `/` and the other public pages | Communications: the public site |
  | `/members/` | Members app |
  | `/sc/` | SC app |
  | `/api/` | the shared backend |

- **Until the April 2027 cutover** azavclub.com stays on GoDaddy, so the apps run on a subdomain of azavclub.com with the same paths. At cutover the subdomain redirects (301) path for path to azavclub.com. Installed apps are tied to their address, so members reinstall once then; fingerprint and face sign-ins carry over because the passkey domain is already `azavclub.com`. Sign-in links in old emails stop working after the move, but they expire within 7 days anyway.
- **Old links keep working:** the page at `/` forwards app hashes (`#link:`, `#card`, `#meetings`, `#join` and so on) and `?next=` to `/members/`, and Nginx sends `/c/TOKEN` card codes to `/members/#card`.
- **Every link and redirect the server makes** uses `settings.MEMBERS_URL` and `MEMBERS_PATH`; never hard-code `/`.
- **Keep `/privacy.html` at the root:** Google's OAuth consent screen has that address on file.

## Why

- **The home page as plain content:** static pages are indexed well by search engines; an app isn't.
- **A path per app:** each installed app covers only its own path, so Android always knows which app opens a link. With the Members app at `/`, its scope covered `/sc/` too.
- **One domain:** one sign-in and one passkey domain for all three, and the address shows which app you're in (D3).

## Where it applies

`members/manifest.webmanifest` and `sc/manifest.webmanifest` (scopes); `settings.MEMBERS_URL` and `MEMBERS_PATH`; the forwarding script in `server/club/website.py`; `deploy.sh`; `ops/templates/nginx-https.conf`; `MembersPathTests` in `server/club/tests/test_membership.py`.
