"""The quarterly maintenance report (the `maintenance` skill): what needs a person's decision.

Read-only. It changes nothing here or on a server. Run it with the app's Python from the repo root:

  python tools/maint_report.py                       # packages, Python, Django, the QR libraries
  python tools/maint_report.py --deprecations        # also run the tests and list deprecation warnings (2 minutes)
  python tools/maint_report.py --host HOST --url URL # also a server's updates, reboot and certificate (ssh, read-only)

It asks PyPI, npm and endoflife.date for version numbers, sending only package names.
"""
import argparse
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

try:
    from packaging.specifiers import SpecifierSet
    from packaging.version import Version
except ImportError:  # pip carries its own copy
    from pip._vendor.packaging.specifiers import SpecifierSet
    from pip._vendor.packaging.version import Version

ROOT = Path(__file__).resolve().parent.parent
SOON_DAYS = 365  # a release that stops getting fixes within a year needs planning now
notes = []  # (level, text): level is "act", "plan" or "ok"


def say(level, text):
    notes.append((level, text))


def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "azavclub-maintenance-report"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)


def eol(product, cycle):
    """(latest release in this cycle, end-of-life date or None) from endoflife.date."""
    for c in get_json(f"https://endoflife.date/api/{product}.json"):
        if str(c["cycle"]) == cycle:
            e = c.get("eol")
            return c.get("latest"), (date.fromisoformat(e) if isinstance(e, str) else None)
    return None, None


def eol_note(name, cycle, current, product):
    latest, end = eol(product, cycle)
    if end is None and latest is None:
        say("plan", f"{name} {cycle}: endoflife.date doesn't know this release; check by hand.")
        return
    left = (end - date.today()).days if end else None
    when = f"gets fixes until {end:%B %Y}" if end else "has no end date yet"
    if left is not None and left < 0:
        say("act", f"{name} {cycle} stopped getting security fixes on {end}. Move to a supported release.")
    elif left is not None and left < SOON_DAYS:
        say("plan", f"{name} {cycle} {when}, within a year. Plan the move.")
    else:
        say("ok", f"{name} {cycle} {when}.")
    if current and latest and Version(latest) > Version(current):
        say("act", f"{name} {latest} is out (we're on {current}): a patch release, usually security fixes.")


def requirements():
    """Each line of server/requirements.in: (name, range). The ranges say what we intend."""
    out = []
    for line in (ROOT / "server/requirements.in").read_text().splitlines():
        line = line.split("#")[0].strip()
        if line:
            m = re.match(r"([A-Za-z0-9_.-]+)\s*([^;]*)", line)
            out.append((m.group(1), m.group(2).strip()))
    return out


def norm(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def pinned():
    """{name: version} from server/requirements.txt: exactly what every computer and server installs."""
    text = (ROOT / "server/requirements.txt").read_text()
    return {norm(n): v for n, v in re.findall(r"^([A-Za-z0-9_.-]+)==([^\s;\\]+)", text, re.M)}


def check_packages():
    pins, behind = pinned(), []
    for name, spec in requirements():
        try:
            releases = get_json(f"https://pypi.org/pypi/{name}/json")["releases"]
        except Exception as e:
            say("plan", f"{name}: couldn't ask PyPI ({e.__class__.__name__}).")
            continue
        versions = sorted(Version(v) for v, files in releases.items()
                          if files and not all(f.get("yanked") for f in files) and not Version(v).is_prerelease)
        latest = versions[-1]
        in_range = max((v for v in versions if v in SpecifierSet(spec)), default=None) if spec else latest
        pin = pins.get(norm(name))
        if pin and in_range and Version(pin) < in_range:
            behind.append(f"{name} {pin} to {in_range}")
        if spec and latest not in SpecifierSet(spec):
            # Planning, not urgent: pip-audit (below) says when the version we're held to has a hole,
            # as Pillow 12 did in 2026.
            say("plan", f"{name} {latest} is out, but requirements.in allows only {spec}. Read its changelog "
                        f"and plan the upgrade; it's urgent only if pip-audit lists {name} below.")
    if behind:
        say("plan", "The refresh (the maintenance skill) would take these, within our ranges: " + ", ".join(behind)
            + ". Packages these pull in are refreshed too.")
    else:
        say("ok", "Every package is pinned at the newest release our ranges allow.")


def check_audit():
    try:
        r = subprocess.run([sys.executable, "-m", "pip_audit", "--require-hashes", "--disable-pip",
                            "-r", str(ROOT / "server/requirements.txt")], capture_output=True, text=True, timeout=600)
    except Exception as e:
        say("plan", f"pip-audit didn't run ({e.__class__.__name__}). Install it: pip install pip-audit")
        return
    if "No module named pip_audit" in r.stderr:
        say("plan", "pip-audit isn't installed for this Python. Install it: pip install pip-audit")
    elif r.returncode == 0:
        say("ok", "pip-audit: no known vulnerabilities in the pinned packages, which are what the servers run.")
    else:
        found = [l for l in r.stdout.splitlines() if re.match(r"\S+\s+\S+\s+(CVE|GHSA|PYSEC)-", l)]
        say("act", f"pip-audit found {len(found)} known vulnerabilities in the pinned packages. Fix now "
                   "(the maintenance skill, A known vulnerability):\n" + "\n".join("    " + l for l in found[:30]))


def check_vendor():
    for f in sorted((ROOT / "vendor").glob("*.js")):
        m = re.match(r"(.+?)-(\d+\.\d+\.\d+)", f.name)
        if not m:
            continue
        name, have = m.group(1), m.group(2)
        try:
            latest = get_json(f"https://registry.npmjs.org/{name.lower()}/latest")["version"]
        except Exception:
            say("plan", f"vendor/{f.name}: npm doesn't know {name}; check its project page by hand.")
            continue
        if Version(latest) > Version(have):
            say("act", f"vendor/{f.name}: {latest} is out. Read what changed, replace the file, run tools/qa_camera.py.")
        else:
            say("ok", f"vendor/{f.name} is the newest ({have}).")


def check_deprecations():
    env = {**os.environ, "DB_ENGINE": "sqlite", "DJANGO_DEBUG": "1", "POC": "1", "SITE_URL": "http://localhost:8765",
           "PYTHONWARNINGS": "always::DeprecationWarning,always::PendingDeprecationWarning"}
    r = subprocess.run([sys.executable, "manage.py", "test", "club"], cwd=ROOT / "server", env=env,
                       capture_output=True, text=True, timeout=1200)
    warn = sorted({l.strip() for l in r.stderr.splitlines() if "DeprecationWarning" in l})
    ours = [w for w in warn if "/site-packages/" not in w]
    if r.returncode != 0:
        say("act", "The tests failed while looking for deprecation warnings. Fix that first.")
    if ours:
        say("act", f"{len(ours)} deprecation warnings from our code (fix before the next major upgrade):\n"
            + "\n".join("    " + w[:200] for w in ours[:20]))
    if len(warn) > len(ours):
        say("plan", f"{len(warn) - len(ours)} deprecation warnings inside libraries: usually fixed by upgrading them.")
    if not warn:
        say("ok", "No deprecation warnings while the tests ran.")


def check_server(host, url):
    sh = lambda cmd: subprocess.run(["ssh", "-o", "ConnectTimeout=10", host, cmd], capture_output=True, text=True, timeout=120).stdout.strip()
    release = sh(". /etc/os-release && echo $VERSION_ID")
    if release:
        eol_note("Ubuntu", release, None, "ubuntu")
    pending = sh("apt list --upgradable 2>/dev/null | grep -c / || true")
    say("plan" if pending not in ("", "0") else "ok", f"{host}: {pending or 0} system packages waiting to update "
        "(unattended upgrades take the security ones each night).")
    pro = sh("pro status --format json 2>/dev/null")
    try:
        d = json.loads(pro)
        on = {s["name"] for s in d.get("services", []) if s.get("status") == "enabled"}
        missing = sorted({"esm-infra", "esm-apps", "livepatch"} - on)
        if not d.get("attached"):
            say("act", f"{host} isn't attached to Ubuntu Pro: no extended security fixes or Livepatch. "
                       "Put the club's token in /etc/azavclub/ubuntu-pro.token and run ops/provision.sh.")
        elif missing:
            say("act", f"{host}: Ubuntu Pro is attached, but {', '.join(missing)} is off. sudo pro enable {' '.join(missing)}")
        else:
            say("ok", f"{host}: Ubuntu Pro's esm-infra, esm-apps and Livepatch are on.")
    except ValueError:
        say("plan", f"{host}: couldn't read Ubuntu Pro's status (pro status).")
    if sh("test -f /var/run/reboot-required && echo yes") == "yes":
        say("act", f"{host} needs a reboot to finish updates. Pick a quiet hour; the apps are down for about a minute.")
    pyver = (ROOT / "ops/python-version").read_text().strip()
    running = sh("for v in /srv/azavclub/venv /srv/azavclub/*/venv; do [ -x $v/bin/python ] && $v/bin/python -V; done 2>/dev/null")
    if running and pyver not in running:
        say("act", f"{host} runs {running.splitlines()[0]}, but ops/python-version says {pyver}. Run provision.sh, then deploy.")
    pins = pinned()
    for venv in sh("ls -d /srv/azavclub/venv /srv/azavclub/*/venv 2>/dev/null").split():
        have = dict(re.findall(r"^([A-Za-z0-9_.-]+)==(\S+)", sh(f"{venv}/bin/pip freeze 2>/dev/null"), re.M))
        have = {norm(n): v for n, v in have.items()}
        off = [f"{n} {have.get(n, 'missing')} (pinned {v})" for n, v in sorted(pins.items()) if have.get(n) != v]
        if off:
            say("act", f"{host}:{venv} doesn't match requirements.txt: {', '.join(off[:10])}. Deploy to bring it in line.")
        elif have:
            say("ok", f"{host}:{venv} runs exactly the pinned packages.")
    if url:
        host_name = re.sub(r"^https?://", "", url).split("/")[0]
        ctx = ssl.create_default_context()
        with socket.create_connection((host_name, 443), timeout=10) as s, ctx.wrap_socket(s, server_hostname=host_name) as t:
            ends = datetime.strptime(t.getpeercert()["notAfter"], "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
        days = (ends - datetime.now(timezone.utc)).days
        say("act" if days < 20 else "ok", f"The certificate runs out in {days} days"
            + (" and Certbot renews at 30: check its timer (systemctl list-timers certbot*)." if days < 20 else "."))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--deprecations", action="store_true")
    ap.add_argument("--host")
    ap.add_argument("--url")
    a = ap.parse_args()
    pyver = (ROOT / "ops/python-version").read_text().strip()
    eol_note("Python", ".".join(pyver.split(".")[:2]), pyver, "python")
    django = next((s for n, s in requirements() if norm(n) == "django"), "")
    cycle = re.search(r">=\s*(\d+\.\d+)", django)
    if cycle:
        eol_note("Django", cycle.group(1), None, "django")
    check_packages()
    check_audit()
    check_vendor()
    if a.deprecations:
        check_deprecations()
    if a.host:
        check_server(a.host, a.url)
    print(f"# Maintenance report, {date.today():%B %d, %Y}\n")
    for level, title in [("act", "Needs action"), ("plan", "Plan for, or check by hand"), ("ok", "Fine")]:
        items = [t for l, t in notes if l == level]
        print(f"## {title}\n")
        print("\n".join(f"- {t}" for t in items) if items else "- Nothing.")
        print()
    return 1 if any(l == "act" for l, _ in notes) else 0


if __name__ == "__main__":
    sys.exit(main())
