"""Starts the bot, keeps it up to date from GitHub, and opens it in your browser.

Every two minutes it asks GitHub whether a newer version has been published (GitHub runs the
tests first). If so it waits for open trades to finish, 15 minutes at most, swaps the program
files, restarts the bot, and the open page reloads.
Your trades (data/), logs and config/guardrails.json are never touched. If the new version
doesn't start, the old one is put back.

    python launch.py --no-update      run without updating"""
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import webbrowser
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = "gotsumgs-hue/bot"
# frontend/ is source only and may hold your own edits; start.bat can't be replaced while it runs.
DIRS, FILES = ("bot", "web", "tools", "tests"), ("launch.py", "README.md", "VERSION", "connect-polymarket.bat", "start-demo.bat")
EVERY, WAIT = 120, 900


class BadUpdate(Exception):
    pass


def get(url, accept="*/*", limit=30_000_000):
    req = urllib.request.Request(url, headers={"User-Agent": "trade-garage-updater", "Accept": accept})
    with urllib.request.urlopen(req, timeout=20) as r:
        b = r.read(limit + 1)
    if len(b) > limit:
        raise BadUpdate("the download is too big")
    return b


def newest():
    """The number of the newest published build."""
    try:
        return number(json.loads(get(f"https://api.github.com/repos/{REPO}/releases/latest", "application/vnd.github+json"))["tag_name"])
    except (ValueError, KeyError, TypeError):
        raise BadUpdate("GitHub sent an unexpected answer") from None


def number(tag):
    if not re.fullmatch(r"build-\d+", tag.strip()):
        raise ValueError(tag)
    return int(tag.strip()[6:])


def installed():
    try:
        return number((ROOT / "VERSION").read_text())
    except (OSError, ValueError):
        return 0


def install(data, root=ROOT):
    """Check the download completely, then swap it in. Returns a function that undoes it."""
    work = Path(tempfile.mkdtemp(prefix="trade-garage-"))
    try:
        new, old = work / "new", work / "old"
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                for i in z.infolist():
                    parts = Path(i.filename.replace("\\", "/")).parts[1:]          # drop GitHub's top folder
                    if ".." in parts or any(":" in p for p in parts):
                        raise BadUpdate("the download has unsafe file names")
                    if parts and not i.is_dir():
                        f = new.joinpath(*parts)
                        f.parent.mkdir(parents=True, exist_ok=True)
                        f.write_bytes(z.read(i))
        except (zipfile.BadZipFile, OSError) as x:
            raise BadUpdate(f"the download is damaged ({x})") from None
        if not (new / "bot" / "server.py").is_file() or not (new / "web" / "index.html").is_file():
            raise BadUpdate("the download is incomplete")
        for f in [*new.glob("bot/*.py"), *new.glob("*.py")]:
            try:
                compile(f.read_bytes(), str(f), "exec")
            except (SyntaxError, ValueError):
                raise BadUpdate(f"{f.name} has an error in it") from None
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise

    names = [n for n in (*DIRS, *FILES) if (new / n).exists()]

    def put(src):
        for n in names:
            dst = root / n
            shutil.rmtree(dst) if dst.is_dir() else dst.unlink(missing_ok=True)
            if (src / n).is_dir():
                shutil.copytree(src / n, dst)
            elif (src / n).exists():
                shutil.copy2(src / n, dst)

    old.mkdir()
    for n in names:
        if (root / n).is_dir():
            shutil.copytree(root / n, old / n, ignore=shutil.ignore_patterns("node_modules", "__pycache__"))
        elif (root / n).exists():
            shutil.copy2(root / n, old / n)
    try:
        put(new)
    except OSError as x:
        put(old)
        raise BadUpdate(f"couldn't replace the files ({x})") from None
    if (new / "config" / "guardrails.json").exists() and not (root / "config" / "guardrails.json").exists():
        shutil.copytree(new / "config", root / "config", dirs_exist_ok=True)
    return lambda: put(old)


class Bot:
    def __init__(self, args):
        self.args = args
        self.port = args[args.index("--port") + 1] if "--port" in args else "8600"
        self.url, self.p = f"http://127.0.0.1:{self.port}", None

    def ping(self):
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(self.url + "/api/ping", timeout=3) as r:
                return json.load(r)
        except (OSError, ValueError):
            return None

    def start(self):
        self.p = subprocess.Popen([sys.executable, "-m", "bot.server", "--no-browser", *self.args], cwd=ROOT)
        for _ in range(40):
            time.sleep(0.5)
            if self.p.poll() is not None:
                return False
            if self.ping():
                return True
        return False

    def stop(self):
        if self.p and self.p.poll() is None:
            self.p.terminate()                       # every trade is already on disk
            try:
                self.p.wait(10)
            except subprocess.TimeoutExpired:
                self.p.kill()
                self.p.wait()


def say(text):
    print(f"  {time.strftime('%H:%M')}  {text}", flush=True)


def main():
    args = sys.argv[1:]
    update = "--no-update" not in args and not (ROOT / ".git").exists()      # a git checkout updates with git
    bot = Bot([a for a in args if a != "--no-update"])
    try:
        if not bot.start():
            raise SystemExit("The bot didn't start. The message above says why.")
        webbrowser.open(bot.url)
        say("Automatic updates are " + ("on." if update else "off."))
        due, bad, found = 0, None, None
        while True:
            time.sleep(1)
            if bot.p.poll() is not None:
                say("The bot stopped. Starting it again in 10 seconds.")
                time.sleep(10)
                bot.start()
            if not update or time.time() < due:
                continue
            due = time.time() + EVERY
            try:
                if not found:
                    n = newest()
                    if n <= installed() or n == bad:
                        continue
                    found = n, time.time()
                    say("An update is ready. It installs when no trade is open, or in 15 minutes.")
                before = bot.ping() or {"open_trades": 0, "page_seen": 0}
                if before["open_trades"] and time.time() - found[1] < WAIT:
                    due = time.time() + 5            # the stops need a running bot, so let trades finish
                    continue
                bad, found = found[0], None          # bad until it has proved itself
                data = get(f"https://github.com/{REPO}/releases/download/build-{bad}/trade-garage-bot.zip")
                bot.stop()
                try:
                    undo = install(data)
                except BadUpdate:
                    bot.start()
                    raise
                if bot.start():
                    bad = None
                    say("Updated to the newest version.")
                else:
                    bot.stop()
                    undo()
                    say("The new version didn't start, so the old one is back.")
                    bot.start()
                # An open page reloads by itself. Open one only if nobody had it open.
                if before["page_seen"] > 90:
                    webbrowser.open(bot.url)
            except BadUpdate as x:
                say(f"Update skipped: {x}.")
            except OSError:
                bad = None                           # offline or GitHub is busy: try again next time
    except KeyboardInterrupt:
        pass
    finally:
        bot.stop()
        print("  Stopped. Everything is saved.")


if __name__ == "__main__":
    main()
