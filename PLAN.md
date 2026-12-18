# CTT Exodus — MVP Plan

Locked in 2026-12-19 (Americo: "lock it in! we shall make it!").
Question asked: *what software would hurt Apple hard?*
Answer: not another app inside the garden — **the exit door**.
Apple's profit engine is retention: services revenue rides on people
feeling unable to leave. Every painless, well-publicised escape lowers
switching costs, which is the one number Cupertino cannot patch.

## Positioning

- **Name:** CTT Exodus — Apple Escape Kit. Tagline: "Your data. Your
  phone. No landlord."
- **Promise:** one offline tool that turns Apple's own data export into
  open formats + an escape-readiness score + a migration checklist.
- **Why us:** SimoesCTT already ships offline, no-account tools
  (PocketLedger, EPUB Reader, Freedom File Manager). Same doctrine.
- **Legal line (hard):** user's own exported data only. No DRM
  circumvention, no iMessage/FaceTime protocol impersonation, no
  encrypted-backup cracking, no credential scraping. Nominative
  trademark use only, "not affiliated with Apple" everywhere.

## MVP v0.1.0 — built in this pack

- [x] Scan Apple export folder or `.zip` (path-traversal safe)
- [x] Contacts `.vcf`, Calendar `.ics` → JSON/CSV, de-duplicated
- [x] Messages `chat.db`/`sms.db` read-only → JSONL (sec/ns dates,
      attributedBody fallback)
- [x] Health `export.xml` streamed → summary (records, workouts, range)
- [x] Safari bookmarks plist/HTML → JSON
- [x] Apple Passwords CSV → Bitwarden CSV (0600, never in report)
- [x] Media inventory, HEIC count, optional duplicate hashing/copy
- [x] iPhone backup `Manifest.db` domain inventory
- [x] Escape-readiness score, still-trapped list, migration checklist
- [x] Self-contained HTML report, zero network code, stdlib only
- [x] Demo-data generator + unit tests

## Roadmap

### v0.2 — make the escape land on the new phone
- Android import pack: contacts/calendar/messages in formats Android
  importers accept; SMS Backup & Restore XML export.
- HEIC→JPEG batch conversion (via system tools when present), Live
  Photo pairing (.heic + .mov), photo date/EXIF repair.
- KeePassXC CSV alongside Bitwarden; passkey re-registration checklist
  generated per account found in the password export.

### v0.3 — the viral layer
- Shareable "I am 87% liberated" report card image for X/social
  (software marketing only; no personal data in the card).
- Free scan, paid full migration pack — the score is the hook.
- Guided mode: step-by-step privacy.apple.com request walkthrough.

### v0.4 — replace the trapped services
- Universal local sharing (AirDrop replacement, LAN, no account).
- Health dashboard that reads the liberated export (Watch data lives on
  after the Watch is sold).
- Find-My exit guide + tracker alternatives; HomeKit→Matter audit.

### Later / only if lawful and wanted
- Mac app bundle + Android companion viewer for the liberated archive.
- Family escape: merge multiple members' exports, shared-photo dedupe.

## Money

- Free: scan + report + checklist (audience builder, X demo).
- Paid on Payhip/Stripe like the rest of the catalogue: **US$9.99**
  Exodus, **US$19.99** Exodus Pro (Android import pack, HEIC conversion,
  guided migration) once v0.2 lands. Bundle candidate with Freedom File
  Manager + PocketLedger ("No Landlord Bundle").
- First $50 of genuine Payhip sales also unlocks Marketplace review —
  Exodus is a flagship candidate to drive that traffic.

## Launch checklist (parent/Americo decisions)

1. Approve name/price; create GitHub repo `SimoesCTT/ctt-exodus`.
2. Payhip listing with report-card screenshots from demo data.
3. X launch: benchmark-style post — "scanned a 3-year iPhone export in
   N seconds, 100% offline, 87% liberated" + Grok challenge on lock-in.
4. AI Lounge project page (GitHub link, software only).
5. Never claim iMessage bridging or Apple affiliation.
