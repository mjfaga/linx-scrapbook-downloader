# LINX Scrapbook Downloader

Downloads **all** the photos and videos from your LINX Camps parent scrapbook to your
computer, in full resolution, organized by year and camp week.

The scrapbook website only lets you save pictures one at a time. This grabs everything
in one go — including past summers.

You get folders like this:

```
LINX Scrapbook/
├── 2024/
│   └── Avery - 2024.06.24 - The Cardinals 3/
├── 2025/
│   ├── Avery - 2025.08.04 - Rookies Double Dare Squasher/
│   └── Jamie - 2025.08.04 - The Robins 2/
└── 2026/
    ├── Avery - 2026.07.06 - Rookies LINXTube/     ← photos + videos
    └── Jamie - 2026.07.06 - Jr Sports Camps (1st) 2/
```

Each folder is one camper's one week of camp. The date is the Monday of that week.
It figures out your kids' names, your account, and which group each kid was in
automatically — there's nothing to configure.

> **Unofficial.** Not affiliated with, endorsed by, or supported by LINX Camps. It signs
> in as you, and downloads only what your own scrapbook already shows you — the same
> pictures you can click through in the browser. Everything stays on your computer.

---

## What you need

- A **Mac** (easiest), or Windows/Linux — see [Windows](#windows-or-if-you-dont-use-chrome) below.
- **Python 3** — Macs already have it. Check by opening **Terminal** and running:
  ```bash
  python3 --version
  ```
  If that prints a version number (3.8 or higher), you're set. If it offers to install
  developer tools, click **Install** and wait, then try again.
- Your LINX login, in **Chrome**.

Nothing to install. No password is stored anywhere.

---

## Setup (Mac, ~2 minutes)

**1. Log into LINX in Chrome.**
Go to <https://www.linxcamps.com/scrapbook> in Chrome and sign in. You should see
"Hi, *yourname*!". Leave it logged in.

**2. Download this script.**
Put `linx_download.py` somewhere easy, like your Downloads folder.

**3. Run it.**
Open **Terminal** (press `Cmd+Space`, type "Terminal", hit Enter) and run:

```bash
cd ~/Downloads
python3 linx_download.py
```

That's it. It'll print what it's doing:

```
Reading your LINX login from Chrome...
Account 123456 — campers: Avery, Jamie
Working out which camp weeks belong to which camper...
Scanning the whole scrapbook...
Found 627 posts.

  photo  2026/Avery - 2026.07.06 - Rookies LINXTube/image_sb2_....jpg
  ...
Done: 593 new photo(s), 12 new video(s). 0 already had.
Saved to: /Users/you/Downloads/LINX Scrapbook
```

The first run takes a while — there can be a few GB of full-resolution photos. Videos
are downloaded in HD.

**The first time you run it, macOS may pop up a Keychain prompt** asking to access
"Chrome Safe Storage." That's the script reading your Chrome login. Click **Allow**
(or **Always Allow** so it doesn't ask again).

---

## Useful options

**See what it would download, without downloading:**
```bash
python3 linx_download.py --dry-run
```

**Save somewhere else:**
```bash
python3 linx_download.py --out ~/Pictures/Camp
```

**Run it again later.** Totally safe — it skips everything you already have and only
grabs what's new. Re-run it after each week of camp.

---

## Windows, or if you don't use Chrome

The script can't read your login automatically, so hand it the session cookie yourself:

1. Log into <https://www.linxcamps.com/scrapbook> in your browser.
2. Open developer tools: **F12** (Windows) or **Cmd+Option+I** (Mac).
3. Go to the **Application** tab (in Firefox: **Storage**). You may need the **»** arrow.
4. In the left sidebar: **Cookies → https://www.linxcamps.com**
5. Find the row named **`PHPSESSID`** and copy its **Value** — a long string of letters
   and numbers.
6. Run:
   ```bash
   python3 linx_download.py --cookie PASTE_THE_VALUE_HERE
   ```

That cookie is just your logged-in session. It expires on its own after about 12 hours.
If the script says your session expired, reload the scrapbook and grab a fresh one.

---

## Troubleshooting

**"Couldn't read your login from Chrome"**
Make sure you're logged into linxcamps.com **in Chrome** (not Safari/Arc/Firefox), then
re-run. If you use a different browser, use the `--cookie` method above.

**"That session isn't logged in"**
Your login expired. Reload <https://www.linxcamps.com/scrapbook> in Chrome, make sure
you see "Hi, *yourname*!", and re-run.

**"session rejected" partway through**
LINX sessions last ~12 hours. Reload the scrapbook in Chrome and re-run — it picks up
exactly where it stopped.

**It stopped / I closed the window**
No problem. Re-run it; it resumes and skips what you already have.

**A post got skipped: "can't tell whose group X is"**
Rare — usually a group post from a camp week the site doesn't link to a camper. Everything
else still downloads.

---

## Common questions

**Is this safe? Does it have my password?**
No. It never sees or stores your password. It borrows the "you're logged in" session
cookie your browser already has, exactly like your browser does when you click around the
scrapbook. Everything stays on your computer.

**Will it re-download everything each time?**
No — it checks what's already on disk and only fetches what's new.

**Does it only get my own kids?**
It downloads everything *your* scrapbook shows you, which is what LINX already shares with
you: your kids' solo posts plus their groups' posts. LINX notes that group pictures show
the whole group, not just your camper.

**Why are some folders named after a group instead of my kid?**
Folders are named `Camper - Week - Group`, so you always know whose week it was. Group
photos are filed under the kid who was in that group.
