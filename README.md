# CTT Exodus — Apple Escape Kit


<!-- payhip-funnel -->
> **▶ Get CTT Exodus Apple Escape Kit ready to use:** [Buy on Payhip — instant download](https://payhip.com/b/YzcUB?utm_source=github&utm_medium=readme&utm_campaign=ctt-exodus) · Support: amexsimoes@gmail.com
> Prefer building from source? This repo has you covered — see the install/build docs below.
<!-- /payhip-funnel -->

**Your data. Your phone. No landlord.**

Apple's moat is not the hardware — it is lock-in: your photos, messages,
passwords, health history and contacts held in formats and services that
make leaving painful. CTT Exodus is the crowbar: it takes the data Apple
is legally obliged to let you export and turns it into open formats you
own, with an honest report of what escaped and what is still trapped.

100% offline. Python 3.9+ standard library only. No account, no cloud,
no subscription, no telemetry. Your data never leaves your computer.

Not affiliated with Apple Inc. Apple, iCloud, iPhone and iMessage are
trademarks of Apple Inc., used descriptively only.

## Quick start

```sh
python3 exodus.py demo --out demo-input
python3 exodus.py scan demo-input --out exodus-out
# open exodus-out/report.html
```

## Real escape, step by step

1. Request your data at **privacy.apple.com** (or export from iCloud.com,
   Contacts, Calendar, Health, Safari, and the Passwords app), and/or copy
   a Mac `~/Library/Messages` folder or an unencrypted iPhone backup.
2. Put it all in one folder (or leave the Apple `.zip` as-is).
3. Run:
   ```sh
   python3 exodus.py scan ~/Downloads/apple-export.zip --out ~/exodus-out
   ```
   Add `--copy-media` to copy photos/videos into the output, and
   `--hash-media` to find exact duplicate media.
4. Read `report.html` (escape-readiness score) and
   `MIGRATION-CHECKLIST.md` (what to do before wiping the iPhone).

## What v0.1.0 liberates

| Silo | Input | Open output |
|---|---|---|
| Contacts | `.vcf` | `contacts.json` / `.csv` |
| Calendar | `.ics` | `events.json` / `.csv` |
| Messages | Mac `chat.db` / iOS `sms.db` (read-only) | `messages.jsonl` |
| Health | Health `export.xml` (streamed) | `health-summary.json` |
| Bookmarks | Safari `.plist` / exported HTML | `bookmarks.json` |
| Passwords | Apple Passwords CSV export | Bitwarden-format CSV, `chmod 600` |
| Photos/videos/audio | any folder | inventory, HEIC count, duplicates |
| Notes/documents | txt/md/pdf/office/iWork | inventory |
| iPhone backup | `Manifest.db` | domain inventory |

Plus: escape-readiness score, still-trapped list (iMessage identity,
AirDrop, Apple Watch, App Store purchases, passkeys, Find My, HomeKit),
and a before-you-wipe checklist.

Passwords are converted only from a CSV **you** exported, are never put
in the report, and the converted file is owner-read-only. Import it into
Bitwarden/KeePass, then delete it.

## What it deliberately does not do

No DRM circumvention, no iMessage protocol impersonation, no credential
scraping, no encrypted-backup cracking. It works on your own exported
data — which is exactly the point: the exit door is legal, it is just
hidden. Exodus puts a sign on it.

## Tests

```sh
python3 -m unittest discover -s tests -v
```

## Licence

CTT Exodus Source-Available Licence 1.0 (see `LICENSE`). Individual use
is free; Linux distributions may not package/redistribute it without
prior written permission. Reports/output you generate are yours.

Copyright (c) 2026 A. Simoes (SimoesCTT).
