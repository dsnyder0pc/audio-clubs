"""Run every browser QA script, each from its own fresh seed, and say which passed.

    python tools/qa_all.py                 # all of them
    python tools/qa_all.py signin share    # only these
    python tools/qa_all.py --keep DIR      # logs go here (default: a new temporary folder)

Five run at a time, the longest first, in about three minutes. Each gets its own local server, on a free port, with its own throwaway database of
made-up members and the roles it needs, and the server is stopped afterward. It never touches dev.sqlite3 or another
site. Use the Python that has Django and Playwright (.venv). Exits 1 if anything failed.
"""
import argparse, os, pathlib, shutil, socket, subprocess, sys, tempfile, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent
SERVER = ROOT / "server"
BOB = "robert.hennessey@example.com"
# What each script needs beyond the seed: roles to give, and arguments. A new qa_*.py runs with
# neither until it's listed here.
ROLES = {
    "audit_person": [("linda.park@example.com", "secretary"), ("hal.simmons@example.com", "treasurer")],
    "bigtext": [(BOB, "admin")],
    "camera": [("hal.simmons@example.com", "greeter")],
    "sc_review": [("gary.morales@example.com", "greeter"), ("linda.park@example.com", "welcome_caller"),
                  ("hal.simmons@example.com", "treasurer"), ("ray.lindqvist@example.com", "president")],
    "selfie": [("hal.simmons@example.com", "secretary")],
    "welcome": [("gary.morales@example.com", "greeter"), ("linda.park@example.com", "welcome_caller"),
                ("hal.simmons@example.com", "secretary")],
}
ARGS = {"bigtext": ["--as", BOB]}
LONGEST = ["welcome", "bigtext", "share"]  # started first, so nothing long is left for the end


def settings(db, media, base):
    """The local server's settings, with nothing inherited that could reach a real database, mail or PayPal."""
    keep = {k: v for k, v in os.environ.items() if not k.startswith(("DB_", "MAIL_", "PAYPAL_", "GMAIL_"))}
    return {**keep, "DB_ENGINE": "sqlite", "DB_NAME": str(db), "MEDIA_ROOT": str(media), "DJANGO_DEBUG": "1", "POC": "1",
            "SITE_URL": base, "QA_BASE": base, "GEOCODER": "off", "PYTHONWARNINGS": "ignore"}


def manage(env, *a):
    subprocess.run([sys.executable, "manage.py", *a], cwd=SERVER, env=env, check=True, capture_output=True, text=True)


def run(n, out, seed, timeout):
    """One script against its own server: (name, passed, lines to print)."""
    with socket.socket() as s:
        s.bind(("localhost", 0))
        port = s.getsockname()[1]
    base = f"http://localhost:{port}"
    db = out / f"{n}.sqlite3"
    media = out / f"{n}-media"
    shutil.copy(seed, db)
    shutil.copytree(out / "media", media, dirs_exist_ok=True)  # the public pages seed_demo built
    env = settings(db, media, base)
    for email, role in ROLES.get(n, []):
        manage(env, "grant_role", email, role)
    started = time.time()
    server_log = out / f"{n}.server.log"
    with open(server_log, "w") as log:
        srv = subprocess.Popen([sys.executable, "manage.py", "runserver", str(port), "--noreload"], cwd=SERVER, env=env,
                               stdout=log, stderr=subprocess.STDOUT)
        try:
            for _ in range(100):
                try:
                    urllib.request.urlopen(f"{base}/api/me", timeout=1)
                    break
                except OSError:
                    time.sleep(0.2)
            try:
                r = subprocess.run([sys.executable, str(ROOT / "tools" / f"qa_{n}.py"), *ARGS.get(n, [])], cwd=ROOT, env=env,
                                   capture_output=True, text=True, timeout=timeout)
                text, code = r.stdout + r.stderr, r.returncode
            except subprocess.TimeoutExpired as e:
                got = e.stdout or b""
                text = (got.decode(errors="replace") if isinstance(got, bytes) else got) + f"\nTimed out after {timeout} seconds"
                code = 1
        finally:
            srv.terminate()
            srv.wait()
    (out / f"{n}.log").write_text(text)
    errors = server_log.read_text().count("Traceback (most recent call last)")
    lines = text.splitlines()
    bad = [x for x in lines if x.startswith("FAIL")]
    good = sum(x.startswith("PASS") for x in lines)
    # Some scripts print FAIL without exiting 1, so both count, and so does a server error.
    ok = not code and not bad and not errors
    said = [f"{'ok    ' if ok else 'FAILED'} {n}: {good} passed, {len(bad)} failed, exit {code}, "
            f"{errors} server errors, {time.time() - started:.0f}s"]
    said += ["       " + x[:300] for x in (bad if bad or ok else lines[-6:])]
    return n, ok, said


def main():
    names = sorted(p.stem[3:] for p in (ROOT / "tools").glob("qa_*.py") if p.stem != "qa_all")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("only", nargs="*", metavar="NAME", help=f"any of: {', '.join(names)}")
    ap.add_argument("--keep", metavar="DIR")
    ap.add_argument("--jobs", type=int, default=5, help="how many run at once (default 5; 1 if a check looks timing-related)")
    ap.add_argument("--timeout", type=int, default=600, help="seconds allowed for each script")
    o = ap.parse_args()
    if set(o.only) - set(names):
        ap.error(f"no such script: {', '.join(sorted(set(o.only) - set(names)))}")
    out = pathlib.Path(o.keep or tempfile.mkdtemp(prefix="qa-"))
    out.mkdir(parents=True, exist_ok=True)
    seed = out / "seed.sqlite3"
    seed.unlink(missing_ok=True)
    env = settings(seed, out / "media", "http://localhost:8765")
    manage(env, "migrate", "-v0")
    manage(env, "seed_demo")
    failed = []
    with ThreadPoolExecutor(o.jobs) as pool:
        for n, ok, lines in pool.map(lambda n: run(n, out, seed, o.timeout), sorted(o.only or names, key=lambda n: LONGEST.index(n) if n in LONGEST else 9)):
            failed += [] if ok else [n]
            print("\n".join(lines), flush=True)
    print(f"\n{'All passed' if not failed else 'Failed: ' + ', '.join(failed)}. Logs: {out}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
