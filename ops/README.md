# Running and moving the servers

Scripts and a runbook for setting up an AZAVClub server, backing it up, and moving a site from one server to another. The plan (revised 2026-12-09) is one move, straight from the borrowed blog server to a droplet in the club's own DigitalOcean account, with no interim droplet in between. See "The plan" below. The same steps cover later moves too.

The rule: **everything a server needs is either in this repo or in the backup bundle.** A new server is built from the scripts, then filled from a bundle. Nothing is copied by hand, so a move is something you can rehearse.

## What's here

| File | Runs on | Does |
| --- | --- | --- |
| `provision.sh` | the server | Sets up Ubuntu 22.04 or 24.04 for one site: packages, firewall, swap, security updates, MariaDB, the database and its user, folders, Nginx, uWSGI, systemd, certificate, nightly backups. Safe to run again. `--configs-only` just re-renders the config files. |
| `backup.sh` | the server | Makes a bundle: database dump, settings file, uploaded files, a data fingerprint and, with `--certs`, the TLS certificate. Installed as `azavclub-backup`. |
| `restore.sh` | the server | Loads a bundle into a site and checks every table and the audit log against the bundle's fingerprint. `--test` does a restore test into a throwaway database instead. Installed as `azavclub-restore`. |
| `migrate.sh` | your computer | Runs a move in steps: `provision`, `rehearse`, `cutover`, `finish`, `rollback`. |
| `verify.sh` | your computer | Checks a site from outside: certificate, pages, API, redirects, headers. `--ip` checks a new server before DNS points at it. |
| `testers.sh` | your computer | Adds testers to a test site by name: puts each one's club email in `MAIL_ONLY_TO` without showing it (or, with `--email`, an address for someone with no club record yet), backs up the settings file and restarts the service. `--list` shows the testers' names. Reads `server/deploy.sh`'s settings from `ops/testers.local`. Refuses a site with no `MAIL_ONLY_TO`, since that site emails everyone. |
| `build-map.sh` | your computer | Builds the Arizona drive-time map with OSRM's official container and our car profile, `osrm-car.lua` (full posted speed on freeways and highways, OSRM's usual 80% on city streets; owner, 2026-12-13) (needs podman and a few GB of memory, which the server lacks) and copies it to the server. Rebuild every few months for new roads. |
| `templates/` | | Nginx, uWSGI, systemd, MariaDB, backup timer, pending-payment timer and drive-time (`osrm.service`) files, with `@SITE@`-style placeholders. |
| `migrate.local.example` | | The settings `migrate.sh` reads. Copy it to `ops/NAME.local` (git ignores `*.local`). |

The backend's own deploy script is `server/deploy.sh`; the pages deploy with `deploy.sh` at the top of the repo. `migrate.sh` calls both.

## Server layout

One server can hold several sites (for example `staging` and `prod`). For a site named `SITE`:

| What | Where |
| --- | --- |
| Settings and secrets | `/etc/azavclub/SITE.env` (root:azavclub, 640) |
| uWSGI | `/etc/azavclub/SITE.uwsgi.ini`, socket `/run/azavclub-SITE/uwsgi.sock` |
| Code, Python, pages, uploads | `/srv/azavclub/SITE/app`, `venv`, `www`, `media` |
| The app's Python | `/opt/pyenv/versions/VERSION`, built with pyenv; the version is in `ops/python-version`. The system Python is never used, and uWSGI is installed into `venv`. |
| Database | `azavclub_SITE`, user `azavclub_SITE@localhost` |
| Services | `azavclub-SITE.service`, `azavclub-backup-SITE.timer`, `azavclub-pending-SITE.timer` (every 5 minutes; settles payments PayPal never answered about, and in Arizona daytime finishes bank payments it was holding; `journalctl -u azavclub-pending-SITE` shows each run), `azavclub-newsletter-SITE.timer` (every 15 minutes) `azavclub-reminders-SITE.timer` (renewal reminder emails, each morning at 9:30 Arizona time) and `azavclub-handoffs-SITE.timer` (reminders about dues on their way to the Treasurer, each morning at 7:00, D29) |
| Nginx | `/etc/nginx/sites-available/azavclub-SITE` |
| Maintenance switch | `/var/lib/azavclub/SITE.maintenance`: while it exists, the API answers "moving to a new server, try again in a few minutes" |
| Nightly backups | `/var/backups/azavclub/` (encrypted, last 14 kept) |
| Drive times | `/srv/azavclub-map` (the Arizona map, about 1.2 GB, shared by every site; not in backups, since `build-map.sh` remakes it) and `azavclub-osrm.service` (OSRM in a podman container, listening on `127.0.0.1:5000` only). Without it, drive times fall back to straight-line estimates. |

The proof of concept on the blog server predates this layout (`/srv/azavclub/app`, `/srv/azavclub/venv`, `/etc/azavclub/poc.env`, pages and the drive-time map in the owner's home folder). `backup.sh` takes `--env`, `--app` and `--venv` for that reason. The new servers use the standard layout.

## Decide before the first move

- **The subdomain.** Until the April cutover, the apps run on a subdomain of azavclub.com (`DESIGN.md` D5), for example `members.azavclub.com`. Production and staging each need one (staging could be `staging.azavclub.com`). Not chosen yet.
- **The domain and `RP_ID`.** Fingerprint and face sign-ins are tied to the `RP_ID` setting. Moving to a new server under the same domain keeps them; changing it ends them, and everyone signs in by email once and sets them up again. That's fine for testers and not for real members:
  - **Production's `RP_ID` is `azavclub.com`,** not its subdomain (CLAUDE.md), so members' sign-ins survive the April move to azavclub.com itself. `provision.sh` writes `RP_ID=DOMAIN`, so change it before anyone uses production.
  - **Staging keeps its own subdomain** as `RP_ID` (the default). If both used `azavclub.com`, a tester's phone would offer a staging sign-in on production, where it fails.
- **A Reserved IP.** In DigitalOcean, assign a Reserved IP to the droplet and point DNS at that. A later droplet swap within the same account then needs no DNS change: move the Reserved IP instead. (Reserved IPs can't move between accounts, so the move to the club's account still changes DNS once.)
- **Lower the DNS TTL** to 300 seconds a day before a cutover, so the switch takes minutes, not hours.

## The plan (revised 2026-12-09)

An interim droplet in the owner's account was considered and dropped: a rehearsal on the club's droplet tests the scripts just as well, and staging lives there anyway. So:

1. **The owner creates the club's DigitalOcean account** (see "The club's droplet" below). This gates everything else; aim for about Dec 20 so production is ready by Dec 31.
2. **One droplet in the club's account holds two sites:**
   - **staging**: the proof of concept moved from the blog server with its data (real members loaded from the spreadsheet, testers, the PayPal sandbox, `POC=1`), on its new azavclub.com subdomain. This is where development and SC trials happen from now on.
   - **prod**: built fresh and empty. Real members join and renew there. It never receives the proof of concept's data.
3. **The blog server's copy** forwards to staging for two weeks, then is retired.
4. **April 2027:** the apps move from the subdomain to azavclub.com itself (`DESIGN.md` D5). That is a Nginx and DNS change on the same droplet, not a server move.

## Moving a site: the steps

These steps move any site from one server to another. Their first use is the proof of concept from the blog server to the club's droplet as `staging`, with the differences listed under "The club's droplet".

### 1. Create the droplet

In DigitalOcean (for the move above, in the club's team): Ubuntu 24.04 LTS, the size in CLAUDE.md, your SSH key, weekly backups on, and **Monitoring** on (DigitalOcean's agent, for the memory and disk graphs and alerts, as on the blog server). Then, as root on the droplet, make your own admin login and close root and password logins:

```sh
adduser --disabled-password --gecos '' YOURNAME
usermod -aG sudo YOURNAME
echo 'YOURNAME ALL=(ALL) NOPASSWD:ALL' >/etc/sudoers.d/90-YOURNAME && chmod 440 /etc/sudoers.d/90-YOURNAME
install -d -m 700 -o YOURNAME -g YOURNAME /home/YOURNAME/.ssh
install -m 600 -o YOURNAME -g YOURNAME /root/.ssh/authorized_keys /home/YOURNAME/.ssh/
```

From a **second** terminal, check `ssh YOURNAME@IP sudo true` works. Only then:

```sh
printf 'PermitRootLogin no\nPasswordAuthentication no\n' >/etc/ssh/sshd_config.d/90-azavclub.conf
sshd -t && systemctl reload ssh
```

Add a `Host` entry for it to `~/.ssh/config` on your computer.

**Ubuntu Pro**, for extended security fixes and Livepatch (kernel fixes without a reboot), as on the blog server. Sign in at ubuntu.com/pro **as the club** (its Gmail address, not a personal account, so the subscription stays with the club when maintainers change), copy the token, and put it on the droplet, root only:

```sh
sudo install -d -m 750 /etc/azavclub
sudo sh -c 'umask 077; cat >/etc/azavclub/ubuntu-pro.token'   # paste the token, then Ctrl-D
```

`provision.sh` (step 3) attaches it and turns on esm-infra, esm-apps and Livepatch, and unattended upgrades take fixes from both extended channels. Without the file it says so and carries on. Check Canonical's terms for the free subscription fit the club's use before relying on it.

### 2. Fill in the move's settings

`ops/from-blog.local` already describes the blog server. Copy it to a new file, such as `ops/to-club.local`, and set `DST_HOST` to the new droplet's SSH name. For the move to the club's droplet, also set `DST_SITE=staging`, `DOMAIN` to the staging subdomain, `DOMAIN_CHANGE=1` and `CERT_EMAIL`.

### 3. Set up the new server

```sh
ops/migrate.sh ops/to-club.local provision
```

It ends without a certificate, since DNS still points at the old server; the cutover copies the certificate over.

Then give it the drive-time map, and run the provisioning again so it starts the routing engine:

```sh
ssh NEWHOST 'sudo install -d -o $USER /srv/azavclub-map'
MAP_DEST=NEWHOST:/srv/azavclub-map ops/build-map.sh
ssh NEWHOST 'sudo /path/to/ops/provision.sh --site SITE --domain DOMAIN --configs-only'
```

After the data moves, run `python manage.py geocode_members` once on the new server, in case any address lookups were missed. Lookups are paced (one a second), so it takes about a minute per 50 members. Addresses still not found show to officers on the SC Members tab.

### 4. Rehearse

```sh
ops/migrate.sh ops/to-club.local rehearse
```

The old server keeps running. The new one gets the code, the pages and a full copy of the data and certificate, then `verify.sh` checks it through its IP address. Rehearse as often as you like. Each run replaces the copy.

**Trying the new server before DNS:** on a computer, add a line to the hosts file (`/etc/hosts`, or `C:\Windows\System32\drivers\etc\hosts` on Windows), such as `203.0.113.7 app.example.org` with the site's real domain. Open the site, sign in, scan a card, then remove the line. Phones can't do this easily; use a computer. Sign-in emails sent from the rehearsal are real, and their links lead to whichever server DNS points at.

### 5. Cut over

Pick a quiet time.

```sh
ops/migrate.sh ops/to-club.local cutover
```

1. It deploys to the new server.
2. It turns on the old server's maintenance switch and stops its app. Members see "moving to a new server", and nothing can change while the copy is made.
3. It streams a fresh bundle across.
4. It checks every table and the audit log against the old server's fingerprint, then checks the new site through its IP.

If anything fails, it stops with the old server still paused: fix it and run `cutover` again, or run `rollback`.

### 6. Switch DNS, then finish

Point the domain's A record at the new server's IP (or Reserved IP) wherever the domain's DNS is managed. Remove or update any AAAA record. Then:

```sh
ops/migrate.sh ops/to-club.local finish
```

It waits for DNS to point at the new server, confirms the certificate will renew there, and checks the site.

### 7. After the move

- On a phone: sign in with fingerprint or face, and once by email code.
- In the SC app, check that Settings shows club email as Connected, and the audit log's chain checks out.
- If the domain changed: update PayPal's return and webhook addresses in the PayPal developer dashboard.
- Set up nightly backups on the new server (below) and do a restore test.
- Point `ops/testers.local` at staging (`DEPLOY_HOST`, and `SERVICE=azavclub-staging`, `ENV_FILE=/etc/azavclub/staging.env`, `APP=/srv/azavclub/staging/app`, `VENV=/srv/azavclub/staging/venv`), then check `ops/testers.sh --list`.
- Two weeks later, retire the old copy (below).

### Rolling back

Before DNS changes, `ops/migrate.sh CONFIG rollback` starts the old server again and turns off its maintenance switch. After DNS changes, members may have made changes on the new server. Moving back is then a move like any other, with the two servers swapped in a new config file.

## The club's droplet: staging and production

The steps above, with these differences:

1. **The account** (owner's plan, 2026-12-15). The owner creates the DigitalOcean account under the **club's** Gmail address, so the club owns it from day one and nothing has to move between accounts later. Billing goes to the owner's own card until the SC agrees unanimously on the cutover date; then the Treasurer or the President changes the payment method to the club's card. Before then:
   - Turn on two-factor sign-in with a method two officers can reach, not only the owner's phone, and keep the recovery codes with the club's other passwords.
   - Invite a second officer to the team (DigitalOcean's Teams), so the club isn't locked out if one person is unavailable. The owner also needs the club's Gmail, PayPal and GoDaddy access later in December (asked of the Treasurer on 2026-12-15).
2. **The droplet.** Build it in that account (steps 1 and 3 above), with a Reserved IP and weekly backups on.
3. **Staging's DNS first.** The staging subdomain is new, so nothing uses it yet. Add its A record at GoDaddy (where azavclub.com's DNS is) pointing at the Reserved IP **before** provisioning. Then `provision` gets a real certificate straight away, and a rehearsal can be tried on a phone, with no hosts-file trick. The certificate in the bundle is for the old domain and is ignored. The rest of azavclub.com stays on GoDaddy until April, so no nameserver change.
4. **Moving the data.** `rehearse`, then `cutover` and `finish` with `ops/to-club.local`. With `DOMAIN_CHANGE=1`, the restore accepts the new domain. Fingerprint and face sign-ins made on the old domain stop working: testers sign in once by email code and set them up again. Staging keeps its subdomain as `RP_ID`.
   - The restore keeps the new server's database login, `SITE_URL` and `RP_ID`, and takes every other setting from the bundle. Staging therefore keeps the test Gmail account, the PayPal sandbox and `POC=1`, which is what staging should have.
   - In the PayPal developer dashboard, update the sandbox app's return and webhook addresses to the staging subdomain.
5. **The old address.** For the two weeks before retirement, have the blog server's Nginx answer the old domain with a 301 to the staging subdomain, path for path (`return 301 https://STAGING$request_uri;`), instead of the maintenance message. Browsers keep the `#link:` part of a sign-in link across a 301, so links already emailed still work.
6. **Production, built fresh.** On the same droplet, add the production subdomain's A record, then:
   ```sh
   sudo ops/provision.sh --site prod --domain PROD_DOMAIN --email ADMIN_EMAIL
   ```
   No restore: production starts without the test site's database. It gets the test site's members, and only their names, contact details, interests, portraits and sharing choices (decided 2026-12-09, portraits and one-to-one sharing 2026-12-21, `DESIGN.md` D15), then the dues records from the club's latest membership spreadsheet. Check-ins, payments, renewals, roles and test accounts from the test site stay behind (`manage.py test_accounts` keeps the list: an app join on the test site is a test; a household member a real member added is real unless it looks made up, and those are flagged for the owner). `provision.sh` leaves `POC` out for `prod`, so no test tools. Never give anyone the Site admin role there (`grant_role admin`): without `POC` it no longer shows the test tools, but it still opens every officer screen, and no one can end it from the app. Give each officer their real role instead. Before anyone uses it, edit `/etc/azavclub/prod.env`:
   - `RP_ID=azavclub.com`
   - `MAIL_FROM="AZAVClub <azavclub@gmail.com>"`, `CLUB_EMAIL=azavclub@gmail.com` and a Gmail token made from the **club's** Google account (`server/tools/gmail_token.py`; the four `GMAIL_` and `MAIL_` lines)
   - `PAYPAL_MODE=live` with live credentials from the **club's** PayPal Business account, where the club has added you as a limited-role user, and its return and webhook addresses set to the production subdomain. Check that the club's account accepts PayPal Subscriptions, then run `manage.py paypal_plan` and put the plan id it prints in `PAYPAL_PLAN_ID` (auto-renew, `DESIGN.md` D11). Before turning Subscriptions on, make granting Lifetime or Industry turn auto-renew off and cancel the member's PayPal subscription: today it only records the choice, so nobody is charged, but once Subscriptions is live a member made Lifetime or Industry would keep paying (QA, 2026-12-16)
   - `DUES` as the SC approves, `NEXT_MEETING`, and `ZOOM_CHAT` with `ZOOM_CHAT_URL` (the club's Zoom link with its password; private, members only, `DESIGN.md` D37)
   - `NEWSLETTER_START` as the first month the app sends the newsletter (such as `2027-01`), so the editor and officers get reminders on production only (`DESIGN.md` D16). Give the editor the Newsletter editor role, and tell them to stop sending from their own Gmail from that month.
   - `RENEWAL_REMINDERS=off` until the dues records are loaded and the SC is ready for members to get renewal reminder emails (`DESIGN.md` D11); then remove the line and restart. The first morning after, everyone within 30 days of their date gets one. **Don't leave this one behind** (owner, 2026-12-21): reminders have never run by themselves on the test site, so production is the first time. Check that the timer is there (`systemctl list-timers azavclub-reminders-prod.timer`), and read `journalctl -u azavclub-reminders-prod` after its first morning.
   - **Copy the members from staging**, before the dues and before anyone gets a role (`DESIGN.md` D15; what moves and what doesn't is at the top of `server/club/members_copy.py`). Deploy the same version to both sites first. Run these in a terminal: if staging has anyone the tool can't tell is real, it asks about each one (real, test, or stop) and remembers. As root on the droplet:
     ```sh
     run() { site=$1; shift; systemd-run --quiet --wait --pipe -p User=azavclub -p EnvironmentFile=/etc/azavclub/$site.env \
       -p WorkingDirectory=/srv/azavclub/$site/app/server /srv/azavclub/$site/venv/bin/python manage.py "$@"; }
     set -o pipefail
     run staging test_accounts                                   # who's marked what; mark any with --test or --keep EMAIL
     run staging export_members --check                          # the numbers; add --names to see who to look at
     run staging export_members | run prod import_members -      # a dry run
     run staging export_members | run prod import_members - --apply
     ```
     The pipe leaves no file of members' details behind. Nobody is emailed, and running it again only adds people who aren't there yet. Keep the `--check --names` list: people taken off the roster on staging come back with the dues if the workbook still lists them, and each Lifetime and Industry member needs checking afterward. Erase staging's real members only after production has been checked.
   - Load the dues records: copy the club's latest membership workbook to the server, run `manage.py import_roster SHEET` and read the report, then again with `--apply` (`DESIGN.md` D15). Delete the copy afterward. Run it again whenever the club sends a newer sheet, until the app is the club's only record.
   - Restart (`sudo systemctl restart azavclub-prod`), deploy with `migrate.sh`'s settings or `server/deploy.sh` and `deploy.sh` pointed at `prod`, then give the officers their roles with `manage.py grant_role`. Set up nightly backups and do a restore test (below) before the first real payment.
   - Before members use production, take the test-only code out of the apps (owner, 2026-12-15): the Pretend PayPal panel in the Members app, the Proof of concept card in SC Settings (Pretend payments and Emails the app sent) with its `sc/poc/` endpoints, the Preview a role card, and the Site admin role. `PAYPAL_MODE=live` and no `POC` already keep them unreachable; removing them is so nothing fake ships at all.
7. **Retire the blog server's copy** two weeks after the move (below). Keep the apt packages installed for it.

## Backups

### Nightly backups

Each server encrypts its backups to a public key, so the server can't read its own backups. Keep the private key on your computer, plus a printed or offline copy that an officer holds.

On your computer, once:

```sh
gpg --quick-gen-key 'AZAVClub backups' rsa4096 encrypt never
gpg --armor --export 'AZAVClub backups' > azavclub-backup-public.asc
```

On each server:

```sh
scp azavclub-backup-public.asc SERVER:/tmp/
ssh SERVER 'sudo install -m 644 /tmp/azavclub-backup-public.asc /etc/azavclub/backup-recipient.asc && rm /tmp/azavclub-backup-public.asc'
ops/migrate.sh CONFIG provision      # or: sudo ./provision.sh ... --configs-only; turns the timer on
```

Backups then land in `/var/backups/azavclub/` every night around 03:30, and the last 14 are kept. **Still to do:** copy them off the server nightly (for example with rclone to the club's Google Drive, as CLAUDE.md plans). Weekly DigitalOcean droplet backups cover the server itself in the meantime.

### Restore test

Do one after every move, after any change to the database models, and once a month:

```sh
scp SERVER:/var/backups/azavclub/azavclub-SITE-LATEST.tar.gz.gpg .
gpg -d azavclub-SITE-LATEST.tar.gz.gpg | ssh SERVER sudo azavclub-restore --test --site SITE
```

It loads the bundle into a temporary database with a temporary read-only login, compares every table's row count and newest id and the audit log's hash chain with the bundle's fingerprint, then drops both. It should end with `Match: ... chain intact.` The live site isn't touched.

Without a nightly backup yet, make a bundle on the spot and test it in one line:

```sh
ssh SERVER 'sudo azavclub-backup --site SITE | sudo azavclub-restore --test --site SITE'
```

## Retiring the proof of concept on the blog server

The proof of concept started on the owner's personal server ("blog"), which hosts other sites. After the move to the club's droplet, take it off that server in one of two ways. Either way, **leave the apt packages installed**: nginx, uwsgi, uwsgi-plugin-python3, python3-venv, python3-dev, libmariadb-dev, pkg-config, build-essential. The owner uses them for other projects. The app's own Python there is in `/opt/pyenv` (added 2026-12-18) and can go with the rest; the owner's own `~/.pyenv` is separate. Below, `OLD_DOMAIN` is the site's address on the blog server.

### Disable it (reversible)

Do this as soon as the cutover is finished. The cutover already stopped the app and turned on the maintenance switch. This keeps it from starting again after a reboot:

```sh
sudo systemctl disable --now azavclub-poc
```

Once DNS points elsewhere, the blog server can't renew the certificate, so certbot would start sending failure notices. Stop it from trying:

```sh
sudo certbot delete --cert-name OLD_DOMAIN
```

Everything else stays where it is. To undo, while DNS still points at the blog server: `sudo systemctl enable --now azavclub-poc`, then `sudo rm /var/lib/azavclub/poc.maintenance`, then get a certificate again with `sudo certbot --nginx -d OLD_DOMAIN`.

### Remove it (backs out everything added for the proof of concept)

After two quiet weeks on the new server. This deletes the test data, so first keep an encrypted final bundle:

```sh
D=$(ssh blog mktemp -d) && rsync -a ops/ blog:$D/
ssh blog "sudo $D/backup.sh --env /etc/azavclub/poc.env --app /srv/azavclub/app --venv /srv/azavclub/venv; rm -rf $D" \
  | gpg -e -r 'AZAVClub backups' > final-blog.tar.gz.gpg
```

Then, on the blog server, remove each piece that was added:

```sh
# The app service and its timers
sudo systemctl disable --now azavclub-poc azavclub-pending-poc.timer azavclub-newsletter-poc.timer azavclub-reminders-poc.timer azavclub-handoffs-poc.timer
sudo rm -f /etc/systemd/system/azavclub-poc.service /etc/systemd/system/azavclub-{pending,newsletter,reminders,handoffs}-poc.{service,timer}

# Drive times: the routing engine, its container image and the map (podman itself stays installed)
sudo systemctl disable --now azavclub-osrm
sudo rm -f /etc/systemd/system/azavclub-osrm.service && sudo systemctl daemon-reload
sudo podman rmi ghcr.io/project-osrm/osrm-backend@sha256:6081dfad011a4fa3be237374cc3db30af95199177983a8bb30c0e9da554f1a9e
rm -rf ~/www/ts/azavclub-map

# Nginx: the site, its rate limit, and the backups of the site file
sudo rm -f /etc/nginx/sites-enabled/azavclub /etc/nginx/sites-available/azavclub \
  /etc/nginx/conf.d/azavclub-ratelimit.conf /etc/nginx/azavclub.site.bak-*
sudo nginx -t && sudo systemctl reload nginx

# Certificate (if not already deleted when disabling)
sudo certbot delete --cert-name OLD_DOMAIN

# The test database and its login. Never touch the older "azavclub" database.
sudo mysql -e "DROP DATABASE IF EXISTS azavclub_poc; DROP USER IF EXISTS 'azavclub_poc'@'localhost'"

# Settings and secrets (including uWSGI's), code, Python environment, maintenance switch, static pages
sudo rm -rf /etc/azavclub /srv/azavclub /var/lib/azavclub ~/azavclub

# The system user
sudo userdel azavclub
```

Finally, delete the domain's DNS record if nothing else uses it, and check that the owner's other sites still answer.

## Keeping the scripts current

These scripts only work if they keep up with the app. When you:

- **Add a setting:** add it to the new-file block in `provision.sh` with a safe default, and to `server/azav/settings.py`. Restores carry existing settings across automatically.
- **Add files the app writes**, such as newsletter PDFs and member portraits (`media/portraits`, which only the app can read): keep them under `/srv/azavclub/SITE/media`. It's already backed up, restored and writable by the app.
- **Add a model:** nothing to change. `data_check` and the restore comparison pick up every table. Run a restore test after deploying.
- **Change the Python version:** edit `ops/python-version`, run `provision.sh` on each server (it builds the new Python; about 30 minutes on a 1 GB server), then deploy. `server/deploy.sh` sees the new version and builds a fresh `venv`, keeping the old one beside it as `venv.old-DATE` for rolling back by hand.
- **Change Nginx, uWSGI or systemd:** edit `templates/`, then run `provision.sh --configs-only` on each server. Never hand-edit the files on a server; the next run would undo it.
- **Change the server's Ubuntu version:** build a new server and move to it, rather than upgrading in place.

Test any script change with a rehearsal or a restore test before relying on it.

## Keeping it maintained

Security fixes and retired features in the packages and services the apps use don't stop after launch. Part of keeping up runs by itself; the rest is a person's job each quarter (January, April, July, October), with the `maintenance` skill.

**By itself:**

- **Each Monday and on every push,** GitHub runs the server tests and `pip-audit` (`.github/workflows/checks.yml`). A failed Monday run emails the repository's owner: usually a newly found hole in a package we use.
- **Pinned packages.** `server/requirements.in` says what the app needs, as ranges (Django 5.2 LTS, Pillow 13 and so on). `server/requirements.txt` is generated from it with `pip-compile` and pins every package, including the ones those pull in, to an exact version and checksum. Every computer, GitHub's Checks and every server install exactly that list (`deploy.sh` uses `--require-hashes`), so what was tested is what runs, and a new server gets the same versions as the old one. Never edit `requirements.txt` by hand: change `requirements.in`, then run `cd server && pip-compile --generate-hashes --strip-extras requirements.in`. The Checks fail if the two files disagree.
- **Dependabot** (`.github/dependabot.yml`) opens a pull request for a Python package only when one of our pinned versions has a known vulnerability, and one for GitHub's own actions monthly. It never merges or deploys anything. Ordinary updates come in the quarterly refresh (the `maintenance` skill), so they're tested together, and new major versions wait for the quarterly review. Its security pull requests need "Dependabot alerts" and "Dependabot security updates" on in the repository's settings (they are).
- **Every change to what runs on a server goes one path:** the server tests (the Checks run them on every pull request), the `qa-test` skill's browser scripts, the test site (staging after the move), the owner tries it, then production. An urgent security fix goes the same path within a day, and skips nothing.
- **The nightly check** (`azavclub-health-SITE.timer`, 5:45 Arizona time) emails the Site admin, plus anyone in `ALERT_EMAIL` in the site's env file, only when something needs a look: a broken audit-log chain, club email down or failing, many wrong sign-in codes or sign-in requests for strangers, a payment PayPal hasn't answered about in an hour, a bank payment held over 10 days, a known security hole in an installed Python package (from PyPI, which is sent only package names and versions; every night once a fix exists, once if there's none yet), a failed `azavclub-*` job, 3 or more server errors in a day, under 10% disk free, or a certificate under 14 days. To see what it would say without sending anything (paths as on the blog server):

  ```sh
  sudo systemd-run --quiet --wait --pipe -p User=azavclub -p SupplementaryGroups=systemd-journal \
    -p EnvironmentFile=/etc/azavclub/SITE.env -p WorkingDirectory=/srv/azavclub/app/server \
    /srv/azavclub/venv/bin/python manage.py health_check --unit azavclub-SITE --dry-run
  ```

  `--always` instead sends the email even when all is well, to check it arrives. If it can't send, the job fails, so `systemctl --failed` shows it.
- **On each server,** unattended upgrades install Ubuntu's security fixes nightly, including Ubuntu Pro's extended channels (esm-infra, esm-apps), Livepatch patches the running kernel, and Certbot renews the certificate. Some kernel fixes still need a reboot; the quarterly report says when.

**Each quarter, by a person:** `python tools/maint_report.py --deprecations --host HOST --url https://SITE` for each server, then the `maintenance` skill: what to upgrade, the outside services' changelogs (PayPal, the Gmail API, Nominatim, the Census geocoder, OSRM), reboots, and Python, Django and Ubuntu end-of-life dates. The report is read-only.

## Before production

- **Least-privilege database logins.** The app's login has full rights to its own database. CLAUDE.md requires that it can only INSERT and SELECT on the audit table. Do this with a separate login for migrations, used only by `server/deploy.sh`.
- **Off-site copies** of the nightly backups (see Backups).
- **MariaDB upgrades.** After a major MariaDB upgrade, run `sudo mariadb-upgrade`. The blog server had skipped it after 10.3 to 10.6, which broke `mysqldump --routines` until the owner ran it on 2026-12-08. `backup.sh` skips stored routines anyway, since the app has none.
- **The club's real email address.** The test site sends from, and members write to, the testing Gmail account: `MAIL_FROM="AZAVClub <azavclub.testing@gmail.com>"` and `CLUB_EMAIL=azavclub.testing@gmail.com` in `/etc/azavclub/poc.env` (set 2026-12-09). The real site uses the club's own account: set both to `azavclub@gmail.com` in the production settings file, and make the Gmail API token for that account (`server/tools/gmail_token.py`). Staging can keep the testing account.
- **The next meeting.** `NEXT_MEETING` is one sentence on the Join page, for example `NEXT_MEETING="Our next meeting is the general meeting on Wednesday, January 27."`. Update it after each meeting and restart the app, or clear it so the line is left out. The Communications app will take this over.

## The planned production stack

- **Server:** a DigitalOcean droplet running Nginx, uWSGI on the app's own Python (pyenv, `ops/python-version`; never the system's) and MariaDB, matching the owner's existing "blog" server. Certificates from Certbot.
  - Size (decided 2026-12-04): Ubuntu 24.04 LTS, 1 vCPU, 2 GB RAM, 30 GB NVMe, about $0.028/hr ($20.45/month). Memory matters more than CPU at this scale. Resize up if needed; CPU and RAM can grow later, but the disk can't shrink.
  - Fitting in 2 GB: run OSRM with `osrm-routed --mmap`, so the Arizona map is read from disk rather than held in RAM. Keep the MariaDB buffer pool small (about 256 MB). Add a 2 GB swap file as a safety net. Production and staging share the box.
  - Backups: DO weekly droplet backups, keeping 4 weeks, at $0.04/GiB-month of retained data (about $1 to $2/month at under 10 GB used). Nightly encrypted `mysqldump`s are only a few MB each, so they can go to the club's Google Drive at no cost. Restore-test both.
- **Framework:** Django, for its migrations, sessions and CSRF protection. The proof of concept is built on it (`APPS.md`).
- **DNS:** until the April cutover, the apps run on a subdomain of azavclub.com with the same paths (`/members/`, `/sc/`, `/api/`); see `DESIGN.md` D5. The domain is registered at GoDaddy, and the subdomain is either delegated to DigitalOcean DNS with NS records or pointed at the droplet with a single A record.
- **Hardening:**
  - SSH keys only, `ufw`, unattended upgrades.
  - MariaDB listens on localhost only, and uWSGI talks to Nginx over a unix socket.
  - The app runs under its own systemd service and user.
  - Nginx rate-limits the "email me a link" endpoint.
  - Encrypted nightly `mysqldump` backups stored off the droplet, with regular restore tests.
- **Staging:** a second site on the same droplet with its own database, the PayPal sandbox and a test mailbox. Use it before any real member data goes in.
- **Payments: the club's existing PayPal Business account.**
  - A REST app with separate sandbox and live credentials.
  - A yearly subscription plan for auto-renew, on by default with an honest opt-out. A one-time payment for members who opt out.
  - Dues aren't decided. They are $35 today. The SC discussed $40 or $45 the week of 2026-11-30 without deciding. Take the amount from config, never hard-code it. The prototype uses $35.00 until the SC approves a change.
  - Webhooks, with their signatures verified, update memberships.
  - Store only PayPal's IDs, never card data.
  - The club owns the credentials. Add developers as limited-role users instead of sharing the main login.
- **Email: the club's Gmail account through the Gmail API** (HTTPS, `gmail.send` scope only). DigitalOcean blocks SMTP ports.
  - Publish the Google Cloud app as "In production"; tokens for apps left in "Testing" expire every 7 days.
  - A Gmail password change revokes the token. The SC app should show a clear "Club email is disconnected" state.
  - Put sending behind one small interface, so switching to Postmark or SES is only a config change.


## The April cutover checklist

When the Communications app takes over azavclub.com from GoDaddy (roadmap in `CLAUDE.md`):

- Today's newsletter and writeup PDFs are hosted on GoDaddy's file server (`img1.wsimg.com`) and die with the account. Download and rehost them all before cancelling.
- Keep the current page paths (`/join`, `/calendar`, `/upcoming-events`, `/past-events`, `/steering-committee`, `/2026-newsletters`, `/2026-event-reviews` and so on) or 301 them, so search results and bookmarks keep working.
- Set `SITE_LIVE=1` in the production settings file when the site is served at azavclub.com, not before, then restart and run `build_site`: it removes the test-copy banner and `noindex`, and stops Past events pointing to the old site. Both stay as long as the site lives on a test address (owner, 2026-12-15).
- Load the old site's events, reviews and newsletters with `load_site_content` (`APPS.md`), from the owner's archive, so nothing links to GoDaddy's file server.
- **Local resources** (owner, 2026-12-20): `/community-1` becomes a Local resources page on the new site (dealers, vinyl retailers, repair work and useful links), with the no-endorsement line at the top, and `/community-1` is 301'd to it. Nothing is carried over unchecked: the old listings date from about 2020, so the editor (D39) confirms each one is still in business, current and happy to be listed, and opinions about named people are left out. Its 2020 interview write-ups go with past events; its mission and FAQ already have homes. Must be live before GoDaddy is cancelled, or the club loses it.
- Pages still to decide: `/gallery`, `/music`, `/for-sale`, `/archives-2020-2021`.
- **Cancel the website plan, never the domain** (decided by the owner, 2026-12-15). azavclub.com stays registered at GoDaddy (paid through June 2028), with its DNS there too (`ns65`/`ns66.domaincontrol.com`). Letting either go takes down the site, the apps and every member's fingerprint or face sign-in (`RP_ID=azavclub.com`). So "shutting down GoDaddy" on the cutover day means cancelling the Websites + Marketing plan and any other paid add-ons, and keeping the GoDaddy account with only the domain in it.
  - At cutover, change the `@` and `www` A records at GoDaddy to the droplet's Reserved IP. Leave the `google-site-verification` TXT record alone.
  - Turn on the domain's auto-renew with the club's card on file, and keep two officers able to sign in to the GoDaddy account.
  - A transfer (Namecheap, which the owner knows, would be the pick) was considered and isn't needed. Revisit only if GoDaddy's renewal price before June 2028 is far above Namecheap's.
- As of 2026-12-15 azavclub.com has no mail records, so there are no GoDaddy mailboxes or forwarding to move. Check again before cancelling, and get the itemized bill.
- The old site was archived on 2026-12-15 (every page as HTML, a screenshot and a PDF, plus all 86 PDFs and 150 images, with a manifest), on the owner's computer outside the repo. The rehosted PDFs come from that copy.
