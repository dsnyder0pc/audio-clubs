#!/usr/bin/env python3
"""Get a Gmail API refresh token for the club's sending account (gmail.send only).

Run on your own computer, not the server. Uses only the standard library.

    python3 gmail_token.py CLIENT_ID CLIENT_SECRET [--paste]

It opens Google's consent page in your browser. Sign in as the sending
account and allow "Send email on your behalf".

Over SSH, with no desktop, add --paste: it prints the address to open in a
browser on any computer. After you allow access, that browser shows "can't
connect". Copy the address from its address bar and paste it back here.

The script then prints four lines to put in the server's env file:

    MAIL_BACKEND=gmail
    GMAIL_CLIENT_ID=...
    GMAIL_CLIENT_SECRET=...
    GMAIL_REFRESH_TOKEN=...

The OAuth client must be a "Desktop app" client, and the Google Cloud app must
be published "In production" (tokens for apps left in "Testing" expire in 7 days).
"""
import hashlib
import base64
import http.server
import json
import secrets
import sys
import urllib.parse
import urllib.request
import webbrowser

SCOPE = "https://www.googleapis.com/auth/gmail.send"


def main():
    args = [a for a in sys.argv[1:] if a != "--paste"]
    paste = "--paste" in sys.argv[1:]
    if len(args) != 2:
        sys.exit(__doc__)
    client_id, client_secret = args
    state = secrets.token_urlsafe(16)
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    got = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if q.get("state", [""])[0] != state:
                self.send_response(400); self.end_headers(); return
            got.update({k: v[0] for k, v in q.items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"Done. You can close this tab and go back to the terminal.")

        def log_message(self, *a):
            pass

    server = None if paste else http.server.HTTPServer(("127.0.0.1", 0), Handler)
    redirect = "http://127.0.0.1:8977/" if paste else f"http://127.0.0.1:{server.server_port}/"
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": client_id, "redirect_uri": redirect, "response_type": "code",
        "scope": SCOPE, "access_type": "offline", "prompt": "consent", "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256",
    })
    if paste:
        print("Open this address in a browser on any computer:\n\n" + url + "\n")
        print('After you allow access, the browser says it "can\'t connect" or "refused to connect".')
        print("That's expected. Copy the whole address from its address bar and paste it here.\n")
        back = input("Address: ").strip()
        q = urllib.parse.parse_qs(urllib.parse.urlparse(back).query)
        if q.get("state", [""])[0] != state:
            sys.exit("That address doesn't match this request. Run the script again and use the new address.")
        got.update({k: v[0] for k, v in q.items()})
    else:
        print("Opening your browser. If it doesn't open, visit:\n" + url)
        webbrowser.open(url)
        while "code" not in got and "error" not in got:
            server.handle_request()
    if "error" in got:
        sys.exit("Google said: " + got["error"])

    body = urllib.parse.urlencode({
        "code": got["code"], "client_id": client_id, "client_secret": client_secret,
        "redirect_uri": redirect, "grant_type": "authorization_code", "code_verifier": verifier,
    }).encode()
    with urllib.request.urlopen("https://oauth2.googleapis.com/token", body) as r:
        tok = json.load(r)
    if "refresh_token" not in tok:
        sys.exit("No refresh token came back. Remove the app's access at myaccount.google.com/permissions and try again.")
    if SCOPE not in tok.get("scope", "").split():
        sys.exit("The gmail.send permission wasn't granted.")
    print("\nAdd these to the server's env file, then restart the service:\n")
    print("MAIL_BACKEND=gmail")
    print(f"GMAIL_CLIENT_ID={client_id}")
    print(f"GMAIL_CLIENT_SECRET={client_secret}")
    print(f"GMAIL_REFRESH_TOKEN={tok['refresh_token']}")


if __name__ == "__main__":
    main()
