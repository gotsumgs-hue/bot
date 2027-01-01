"""Read-only link to your Polymarket US account: balance and open positions.

Nothing here can place, change or cancel an order. Only the two addresses in READ are
ever requested, and only with GET. The key file lives in your user folder, outside this
project, so it can't be committed or zipped up with it.

Run  python -m bot.account  to connect, or  python -m bot.account --remove  to disconnect."""
import argparse
import base64
import binascii
import getpass
import hashlib
import json
import os
import re
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import feeds

BASE = "https://api.polymarket.us"
READ = {"balances": "/v1/account/balances", "positions": "/v1/portfolio/positions"}
KEY_FILE = Path(os.environ.get("TRADE_GARAGE_KEY_FILE") or Path.home() / ".trade-garage" / "polymarket-us.json")


class AccountError(Exception):
    """Something the user can act on."""


class NotActive(AccountError):
    """Polymarket US doesn't know this Key ID (yet)."""


# ---------- Ed25519 signing (RFC 8032), so that nothing has to be installed.
# Written for clarity, not for hiding timing from other programs on a shared server.
P = 2 ** 255 - 19
L = 2 ** 252 + 27742317777372353535851937790883648493
D = -121665 * pow(121666, P - 2, P) % P


def _add(a, b):
    A, B = (a[1] - a[0]) * (b[1] - b[0]) % P, (a[1] + a[0]) * (b[1] + b[0]) % P
    C, E = 2 * a[3] * b[3] * D % P, 2 * a[2] * b[2] % P
    e, f, g, h = B - A, E - C, E + C, B + A
    return e * f % P, g * h % P, f * g % P, e * h % P


def _mul(s, q):
    r = (0, 1, 1, 0)
    while s:
        if s & 1:
            r = _add(r, q)
        q, s = _add(q, q), s >> 1
    return r


_BY = 4 * pow(5, P - 2, P) % P
_BX = 15112221349535400772501151409588531511454012693041857206046113283949847762202
B = (_BX, _BY, 1, _BX * _BY % P)


def _pack(q):
    z = pow(q[2], P - 2, P)
    return ((q[1] * z % P) | ((q[0] * z % P & 1) << 255)).to_bytes(32, "little")


def public_half(seed):
    a = (int.from_bytes(hashlib.sha512(seed).digest()[:32], "little") & ((1 << 254) - 8)) | (1 << 254)
    return _pack(_mul(a, B))


def sign(seed, msg):
    h = hashlib.sha512(seed).digest()
    a = (int.from_bytes(h[:32], "little") & ((1 << 254) - 8)) | (1 << 254)
    num = lambda *x: int.from_bytes(hashlib.sha512(b"".join(x)).digest(), "little") % L
    pub, r = _pack(_mul(a, B)), num(h[32:], msg)
    R = _pack(_mul(r, B))
    return R + ((r + num(R, pub, msg) * a) % L).to_bytes(32, "little")


# ---------- talking to Polymarket US
def clean(key_id, secret):
    """Checks the pasted text before anything is sent or saved. Never echoes the secret."""
    key_id, secret = ("".join(c for c in s if c.isprintable() and not c.isspace()) for s in (key_id, secret))
    if not re.fullmatch(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", key_id):
        raise AccountError("That doesn't look like a Key ID. It should look like 1a2b3c4d-1234-1234-1234-1a2b3c4d5e6f.")
    try:
        raw = base64.b64decode(secret, validate=True)
    except (binascii.Error, ValueError):
        raw = b""
    if len(raw) not in (32, 64):
        raise AccountError("That doesn't look like a whole Secret Key. Copy it again with the copy button.")
    if len(raw) == 64 and public_half(raw[:32]) != raw[32:]:          # a full key contains its own check
        raise AccountError("The Secret Key has a wrong character in it. Copy it again with the copy button.")
    return key_id, secret


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):          # never carry the signed headers to another address
        return None


_open = urllib.request.build_opener(_NoRedirect).open


def fetch(key, what, now=feeds.now):
    path, stamp = READ[what], str(int(now() * 1000))
    sig = sign(base64.b64decode(key["secret"])[:32], f"{stamp}GET{path}".encode())
    req = urllib.request.Request(BASE + path, headers={
        "User-Agent": "Mozilla/5.0 (paper-trading-client)", "Accept": "application/json",
        "X-PM-Access-Key": key["key_id"], "X-PM-Timestamp": stamp, "X-PM-Signature": base64.b64encode(sig).decode()})
    try:
        with _open(req, timeout=10) as r:
            return json.load(r)
    except urllib.error.HTTPError as x:
        said = x.read(200).decode("utf-8", "replace").strip().lower() if x.code == 401 else ""
        if "not found" in said:
            raise NotActive("Polymarket US doesn't recognise this key yet. If it's listed at polymarket.us/developer, check that your identity "
                            "is approved in the app, then ask their support. The bot keeps trying") from None
        why = {401: "Polymarket US says the time on the request is wrong. Try again in a minute" if "timestamp" in said else
                    "Polymarket US didn't accept this key. Check that the Key ID and Secret Key are from the same key",
               403: "Polymarket US refused access. Check in its app that your account is approved, and that you're somewhere it allows",
               429: "Polymarket US asked us to slow down. Trying again shortly"}.get(x.code, f"Polymarket US answered with error {x.code}")
        raise AccountError(why) from None
    except (urllib.error.URLError, OSError, ValueError) as x:
        raise AccountError(f"Couldn't reach Polymarket US ({getattr(x, 'reason', x)})") from None


def _num(v):
    try:
        return float(v["value"] if isinstance(v, dict) else v)
    except (TypeError, ValueError, KeyError):
        return None


def summary(bal, pos):
    usd = next((b for b in bal.get("balances") or [] if b.get("currency", "USD") == "USD"), {})
    rows = []
    for slug, p in (pos.get("positions") or {}).items():
        n = _num(p.get("netPositionDecimal") or p.get("netPosition"))
        if n:
            m = p.get("marketMetadata") or {}
            rows.append({"slug": slug, "title": m.get("title") or slug, "outcome": m.get("outcome") or "", "qty": n,
                         "cost": _num(p.get("cost")), "value": _num(p.get("cashValue"))})
    return {"cash": _num(usd.get("currentBalance")), "buying_power": _num(usd.get("buyingPower")), "positions": rows,
            "more": pos.get("eof") is False}


def load():
    try:
        k = json.loads(KEY_FILE.read_text(encoding="utf-8"))
        key_id, secret = clean(k["key_id"], k["secret"])
        return {"key_id": key_id, "secret": secret}
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError, AttributeError, AccountError):
        raise AccountError("The saved key can't be read. Run connect-polymarket.bat again") from None


def save(key):
    KEY_FILE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = KEY_FILE.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        json.dump(key, f)
    tmp.replace(KEY_FILE)


class Account:
    """Keeps the latest balance for the dashboard. Runs on its own thread, so a slow
    or broken account connection can never hold up the trading loop."""

    def __init__(self):
        self.state = {"state": "none"}

    def refresh(self):
        try:
            key = load()
            if not key:
                self.state = {"state": "none"}
                return
            self.state = {"state": "ok", "at": feeds.now(), **summary(fetch(key, "balances"), fetch(key, "positions"))}
        except AccountError as x:
            self.state = {**self.state, "state": "error", "message": str(x)}

    def run(self, every=30):
        stamp, due = None, 0
        while True:
            try:
                now = KEY_FILE.stat().st_mtime_ns if KEY_FILE.exists() else None
                if now != stamp or time.time() >= due:        # notices a new key within seconds
                    stamp, due = now, time.time() + every
                    self.refresh()
            except Exception as x:
                self.state = {"state": "error", "message": f"Account check failed ({type(x).__name__})"}
            time.sleep(3)


def clipboard():
    """What was last copied, on Windows. Empty if it can't be read."""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", "Get-Clipboard -Raw"],
                           capture_output=True, timeout=20, stdin=subprocess.DEVNULL)
        return r.stdout.decode("utf-8", "replace").strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def ask_key_id():
    while True:
        text = "".join(input("  Key ID: ").split())
        try:
            return clean(text, "A" * 43 + "=")[0]        # a stand-in secret: only the ID is checked here
        except AccountError as x:
            print(f"\n  {x}\n", flush=True)


def ask_secret(key_id):
    """Takes the Secret Key from the clipboard, or pasted. Asks again until it is whole,
    because the page shows it only once. Says what was wrong without showing any of it."""
    print("\n  Now the Secret Key. You don't need to paste it:"
          "\n    - On the Polymarket page, press the copy button next to SECRET KEY."
          "\n    - Come back to this window and press Enter.\n", flush=True)
    while True:
        typed = getpass.getpass("  Press Enter once it's copied: ")
        why = ""
        for text in (typed, clipboard()):
            text = "".join(c for c in text if c.isprintable() and not c.isspace())
            if not text:
                continue
            try:
                return clean(key_id, text)[1]
            except AccountError as x:
                why = ("The Key ID is what's copied right now, not the Secret Key" if text.lower() == key_id.lower() else
                       str(x).rstrip(".") if "wrong character" in str(x) else
                       f"What's copied isn't a whole Secret Key: it has {len(text)} characters, and a Secret Key has 88")
        print(f"\n  {why or 'Nothing is copied yet'}."
              "\n  Press the copy button next to SECRET KEY, then press Enter here. Keep that page open.\n", flush=True)


def connect(key, tries=24, wait=5):
    """A new key may not work until its page is finished, so give it two minutes."""
    for i in range(tries):
        try:
            return summary(fetch(key, "balances"), fetch(key, "positions"))
        except NotActive:
            if i == tries - 1:
                raise
            if i == 0:
                print("\n  Polymarket US doesn't know this key yet. If its page is still open, press"
                      "\n  \"I've saved my secret key\" now. Checking again for two minutes...", flush=True)
            time.sleep(wait)


def main():
    ap = argparse.ArgumentParser(description="Connect your Polymarket US account (read-only)")
    ap.add_argument("--remove", action="store_true", help="delete the saved key from this computer")
    if ap.parse_args().remove:
        KEY_FILE.unlink(missing_ok=True)
        print("Removed from this computer. To cancel the key itself, delete it at polymarket.us/developer.")
        return
    print("\n  Connect Polymarket US (the bot will only read your balance and positions)\n"
          "\n  1. In the Polymarket US app, make sure your identity is approved."
          "\n  2. Open https://polymarket.us/developer and sign in the same way as in the app."
          "\n  3. Create a key. The Secret Key is shown only once, so keep that page open until this window says Connected."
          "\n\n  Right-click in this window to paste the Key ID. Never share the Secret Key or a screenshot of it.\n")
    try:
        key_id = ask_key_id()
        key = {"key_id": key_id, "secret": ask_secret(key_id)}
        print("\n  Secret Key received. Checking it with Polymarket US...", flush=True)
        try:
            feeds.sync_clock()                       # the signature is refused if the time is wrong
        except RuntimeError:
            pass
        try:
            s = connect(key)
        except NotActive:
            save(key)                                # the secret is shown only once, so don't make them start over
            print("\n  Not connected yet. Polymarket US still doesn't recognise this key."
                  f"\n  It's saved on this computer only, in {KEY_FILE}"
                  "\n  While the bot is running it keeps trying, and the dashboard will say CONNECTED once the key is accepted."
                  "\n  If you delete the key on Polymarket's page, run this again with the new one.")
            return
        save(key)
    except AccountError as x:
        raise SystemExit(f"\n  Not connected. {x}.\n  Nothing was saved.".replace("..", "."))
    except (KeyboardInterrupt, EOFError):
        raise SystemExit("\n  Stopped. Nothing was saved.")
    cash = "not shown" if s["cash"] is None else f"${s['cash']:,.2f}"
    print(f"\n  Connected. Balance: {cash}. Open positions: {len(s['positions'])}."
          f"\n  Saved in {KEY_FILE}\n  The dashboard will show it in a few seconds. Trades are still paper money.")


if __name__ == "__main__":
    main()
