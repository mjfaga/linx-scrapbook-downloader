#!/usr/bin/env python3
"""
LINX Camps scrapbook downloader.

Downloads every photo and video from your LINX parent scrapbook and files them by
year / camp week / camper:

    LINX Scrapbook/
      2026/
        <Camper> - 2026.07.06 - <Camp Group>/
          image_sb2_....jpg
          talent_show_h38319646.mp4

Safe to re-run: it only downloads what you don't already have.

Requires: Python 3.8+ (standard library only). macOS or Windows/Linux.

Usage:
    python3 linx_download.py                      # read your login from Chrome (macOS)
    python3 linx_download.py --cookie ABC123...   # paste a session cookie instead
    python3 linx_download.py --out ~/Pictures/LINX
    python3 linx_download.py --dry-run            # show what it would download

See README.md for setup.
"""

import argparse
import glob
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

HOST = "https://www.linxcamps.com"
SCRAPBOOK_URL = HOST + "/scrapbook"
AJAX_URL = HOST + "/scrapbook2/ajax/ajax_load_posts.php"
UA = "Mozilla/5.0"
PER_PAGE = 50


def log(msg):
    print(msg, flush=True)


def die(msg):
    print("\nERROR: " + msg + "\n", file=sys.stderr)
    sys.exit(1)


# --------------------------------------------------------------------------
# Auth: read the linxcamps session cookie out of Chrome (macOS only)
# --------------------------------------------------------------------------

def chrome_cookie():
    """Return the linxcamps PHPSESSID from Chrome, or None."""
    if sys.platform != "darwin":
        return None
    dbs = glob.glob(os.path.expanduser(
        "~/Library/Application Support/Google/Chrome/*/Cookies"))
    if not dbs:
        return None
    dbs.sort(key=lambda p: ("Default" not in p, p))

    key = None
    for db in dbs:
        tmp = None
        try:
            # Copy first: Chrome holds the live DB open.
            fd, tmp = tempfile.mkstemp(suffix=".sqlite")
            os.close(fd)
            shutil.copy2(db, tmp)
            con = sqlite3.connect(tmp)
            rows = con.execute(
                "SELECT encrypted_value FROM cookies "
                "WHERE host_key LIKE '%linxcamps.com%' AND name='PHPSESSID'"
            ).fetchall()
            con.close()
            if not rows:
                continue
            if key is None:
                key = _chrome_key()
                if key is None:
                    return None
            for (enc,) in rows:
                val = _chrome_decrypt(enc, key)
                if val:
                    return val.strip()
        except Exception:
            continue
        finally:
            if tmp and os.path.exists(tmp):
                os.unlink(tmp)
    return None


def _chrome_key():
    """Derive Chrome's cookie encryption key from the macOS Keychain."""
    try:
        pw = subprocess.check_output(
            ["/usr/bin/security", "find-generic-password", "-w",
             "-s", "Chrome Safe Storage", "-a", "Chrome"],
            stderr=subprocess.DEVNULL).strip()
    except Exception:
        return None
    return hashlib.pbkdf2_hmac("sha1", pw, b"saltysalt", 1003, 16)


def _chrome_decrypt(enc, key):
    if not enc:
        return None
    if enc[:3] != b"v10":
        try:
            return enc.decode()
        except Exception:
            return None
    p = subprocess.run(
        ["/usr/bin/openssl", "enc", "-aes-128-cbc", "-d",
         "-K", key.hex(), "-iv", (b" " * 16).hex(), "-nopad"],
        input=enc[3:], capture_output=True)
    data = p.stdout
    if not data:
        return None
    pad = data[-1]
    if 1 <= pad <= 16:
        data = data[:-pad]
    # Some Chrome builds prefix a 32-byte domain hash.
    for cand in (data, data[32:]):
        try:
            s = cand.decode("utf-8")
            if s and all(32 <= ord(c) < 127 for c in s):
                return s
        except Exception:
            pass
    return None


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------

def _request(url, cookie=None, data=None, extra_headers=None):
    headers = {"User-Agent": UA}
    # Only ever send the session cookie to linxcamps (never to Vimeo's CDN).
    if cookie and url.startswith(HOST):
        headers["Cookie"] = "PHPSESSID=%s" % cookie
    if extra_headers:
        headers.update(extra_headers)
    return urllib.request.Request(url, data=data, headers=headers)


def fetch_text(url, cookie=None):
    with urllib.request.urlopen(_request(url, cookie), timeout=60) as r:
        return r.read().decode("utf-8", "ignore"), r.url


def ajax_posts(cookie, account_id, child_id, last_id, last_time):
    body = urllib.parse.urlencode({
        "lastEntryId": last_id,
        "lastEntryTime": last_time,
        "postsPerLoad": PER_PAGE,
        "accountId": account_id,
        "child_id": child_id,
        "group_id": 0,
        "session_id": 0,
        "year": 0,
        "post_type": "",
    }).encode()
    req = _request(AJAX_URL, cookie, data=body, extra_headers={
        "Content-Type": "application/x-www-form-urlencoded",
        "X-Requested-With": "XMLHttpRequest",
    })
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read().decode("utf-8", "ignore")
    try:
        return json.loads(raw)
    except ValueError:
        # A dead session returns the login page instead of JSON.
        raise RuntimeError("session rejected (not logged in?)")


# --------------------------------------------------------------------------
# Discovery — everything below is read from YOUR account, nothing hardcoded
# --------------------------------------------------------------------------

def discover(cookie):
    """Return (account_id, {child_id: 'Full Name'}) for the logged-in account."""
    try:
        html, final_url = fetch_text(SCRAPBOOK_URL, cookie)
    except Exception as e:
        die("Couldn't reach the scrapbook: %s" % e)

    if "login.php" in final_url or "parentView_filterBar_child" not in html:
        die("That session isn't logged in.\n"
            "  - Open https://www.linxcamps.com/scrapbook in Chrome and sign in, then re-run.\n"
            "  - Or pass a fresh cookie with --cookie (see README).")

    m = re.search(r"accountId\s*=\s*(\d+)", html)
    if not m:
        die("Couldn't find your account id on the scrapbook page.")
    account_id = m.group(1)

    sel = re.search(r'id="parentView_filterBar_child".*?</select>', html, re.S)
    children = {}
    if sel:
        for val, name in re.findall(
                r'<option[^>]*value="(\d+)"[^>]*>\s*([^<]+?)\s*</option>', sel.group(0)):
            if val != "0":
                children[val] = re.sub(r"\s+", " ", name).strip()
    if not children:
        die("Couldn't find any campers on your account.")
    return account_id, children


def display_names(children):
    """Prefer first names for folders; fall back to full names on collision."""
    firsts = {}
    for cid, full in children.items():
        firsts.setdefault(full.split()[0], []).append(cid)
    out = {}
    for cid, full in children.items():
        first = full.split()[0]
        out[full] = full if len(firsts[first]) > 1 else first
    return out


# --------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------

POSTBOX_RE = re.compile(r'id="postBox_(\d+)"')


def paginate(cookie, account_id, child_id=0):
    last_id, last_time = 999999999, "2030-01-01 00:00:00"
    chunks = []
    for _ in range(400):
        j = ajax_posts(cookie, account_id, child_id, last_id, last_time)
        html = j.get("posts") or ""
        if not html.strip():
            break
        chunks.append(html)
        n = len(POSTBOX_RE.findall(html))
        nid, ntime = j.get("lastEntryId", last_id), j.get("lastEntryTime", last_time)
        if (nid, ntime) == (last_id, last_time):
            break
        last_id, last_time = nid, ntime
        if n < PER_PAGE:
            break
    return "".join(chunks)


def parse_posts(html):
    marks = [(m.start(), m.group(1)) for m in POSTBOX_RE.finditer(html)]
    posts = []
    for i, (start, pid) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(html)
        chunk = html[start:end]

        lm = re.search(r'parentView_post_header_text"\s*>(.*?)</span>', chunk, re.S)
        label = re.sub(r"\s+", " ", lm.group(1)).strip() if lm else ""

        dm = re.search(r'\bon\b\s*<span class="bold">\s*([^<]+?)\s*</span>', chunk)
        date = dm.group(1).strip() if dm else ""

        images, seen = [], set()
        for href in re.findall(r'href="(/scrapbook/media/images/image_[^"]+?\.jpg)"', chunk):
            if href not in seen:
                seen.add(href)
                images.append(href)

        vids = [v.replace("&amp;", "&") for v in re.findall(
            r'href="(https://player\.vimeo\.com/progressive_redirect/download/[^"]+)"', chunk)]
        hd = next((v for v in vids if "%28720p%29" in v or "(720p)" in v), None)

        posts.append({"id": pid, "label": label, "date": date,
                      "images": images, "video": hd})
    return posts


def monday_of(datestr):
    """'July 10, 2026' -> '2026.07.06' (Monday of that camp week)."""
    try:
        d = datetime.strptime(datestr, "%B %d, %Y").date()
    except ValueError:
        return None
    m = d - timedelta(days=d.weekday())
    return "%04d.%02d.%02d" % (m.year, m.month, m.day)


def build_maps(cookie, account_id, children, names):
    """group -> camper, and (camper, week) -> group.

    A group post is labelled with the group name, not the camper — so we ask the
    site for each child's posts separately to learn whose group it was.
    """
    group_to_camper, week_group = {}, {}
    for cid, full in children.items():
        for p in parse_posts(paginate(cookie, account_id, cid)):
            label = p["label"]
            if not label or label in children.values():
                continue
            group_to_camper.setdefault(label, set()).add(names[full])
            wk = monday_of(p["date"])
            if wk:
                week_group[(names[full], wk)] = label
    return group_to_camper, week_group


def sanitize(name):
    return re.sub(r'[/:\x00-\x1f]', "_", name).strip()


def video_filename(url, post_id):
    m = re.search(r"/([^/?]+\.mp4)", url)
    raw = urllib.parse.unquote(m.group(1))[:-4] if m else "video_%s" % post_id
    raw = raw.replace(" (720p)", "").replace("(720p)", "").strip()
    raw = re.sub(r"[^A-Za-z0-9._ -]", "_", raw).strip() or ("video_%s" % post_id)
    return "%s_h%s.mp4" % (raw, post_id)


# --------------------------------------------------------------------------
# Download
# --------------------------------------------------------------------------

def download(url, dest, cookie=None, min_size=2000):
    tmp = dest + ".part"
    try:
        with urllib.request.urlopen(_request(url, cookie), timeout=600) as r, \
                open(tmp, "wb") as f:
            shutil.copyfileobj(r, f)
        if os.path.getsize(tmp) < min_size:
            raise RuntimeError("file too small (%d bytes)" % os.path.getsize(tmp))
        os.replace(tmp, dest)
        return True
    except Exception as e:
        if os.path.exists(tmp):
            os.unlink(tmp)
        log("      ! failed: %s" % e)
        return False


def already_have_video(out_root, post_id):
    return bool(glob.glob(os.path.join(out_root, "*", "*", "*_h%s.mp4" % post_id)))


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(
        description="Download your LINX Camps scrapbook photos and videos.")
    ap.add_argument("--cookie", help="PHPSESSID value (see README). Default: read from Chrome.")
    ap.add_argument("--out", default="~/Downloads/LINX Scrapbook",
                    help="Where to save (default: ~/Downloads/LINX Scrapbook)")
    ap.add_argument("--dry-run", action="store_true",
                    help="List what would be downloaded, don't download it")
    args = ap.parse_args()

    out_root = os.path.expanduser(args.out)

    cookie = args.cookie
    if not cookie:
        log("Reading your LINX login from Chrome...")
        cookie = chrome_cookie()
        if not cookie:
            die("Couldn't read your login from Chrome.\n"
                "  1. Open https://www.linxcamps.com/scrapbook in Chrome and sign in.\n"
                "  2. Re-run this script.\n"
                "  If you don't use Chrome (or you're on Windows), grab the cookie manually\n"
                "  and pass --cookie ... — see the README.")

    account_id, children = discover(cookie)
    names = display_names(children)
    log("Account %s — campers: %s" % (account_id, ", ".join(sorted(names.values()))))

    log("Working out which camp weeks belong to which camper...")
    group_to_camper, week_group = build_maps(cookie, account_id, children, names)

    log("Scanning the whole scrapbook...")
    posts = parse_posts(paginate(cookie, account_id, 0))
    log("Found %d posts.\n" % len(posts))

    n_photo = n_video = n_skip = 0
    for p in posts:
        week = monday_of(p["date"])
        if not week:
            continue

        label = p["label"]
        if label in children.values():           # solo post: labelled with camper name
            camper = names[label]
            group = week_group.get((camper, week)) or "Solo"
        else:                                     # group post: labelled with group name
            campers = group_to_camper.get(label)
            if not campers:
                if p["images"] or p["video"]:
                    log("  ? skipping post %s — can't tell whose group %r is" % (p["id"], label))
                continue
            camper = sorted(campers)[0]
            group = label

        folder = os.path.join(out_root, week.split(".")[0],
                              "%s - %s - %s" % (camper, week, sanitize(group)))

        for img in p["images"]:
            dest = os.path.join(folder, img.split("/")[-1])
            if os.path.exists(dest):
                n_skip += 1
                continue
            if args.dry_run:
                log("  would download  %s" % os.path.relpath(dest, out_root))
                n_photo += 1
                continue
            os.makedirs(folder, exist_ok=True)
            if download(HOST + img, dest, cookie):
                n_photo += 1
                log("  photo  %s" % os.path.relpath(dest, out_root))

        if p["video"]:
            if already_have_video(out_root, p["id"]):
                n_skip += 1
                continue
            dest = os.path.join(folder, video_filename(p["video"], p["id"]))
            if args.dry_run:
                log("  would download  %s" % os.path.relpath(dest, out_root))
                n_video += 1
                continue
            os.makedirs(folder, exist_ok=True)
            if download(p["video"], dest, min_size=10000):
                n_video += 1
                log("  video  %s" % os.path.relpath(dest, out_root))

    log("")
    if args.dry_run:
        log("Dry run: would download %d photo(s) and %d video(s). "
            "%d already on disk." % (n_photo, n_video, n_skip))
    else:
        log("Done: %d new photo(s), %d new video(s). %d already had."
            % (n_photo, n_video, n_skip))
        log("Saved to: %s" % out_root)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("\nStopped. Re-run any time — it picks up where it left off.")
        sys.exit(130)
    except RuntimeError as e:
        die("%s\nYour session may have expired — reload the scrapbook in Chrome and re-run." % e)
