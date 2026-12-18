#!/usr/bin/env python3
"""
CTT Exodus - Apple Escape Kit v0.1.0

Liberate your own data from Apple lock-in, offline.

Input : an Apple data export (folder or .zip from privacy.apple.com),
        an iCloud Drive / Photos / Contacts / Calendar export folder,
        a Mac ~/Library/Messages folder, an unencrypted iPhone backup
        folder, a Health export, an Apple Passwords CSV export, or any
        mixture of those in one folder.
Output: open formats (JSON / CSV / JSONL), a self-contained HTML report,
        a lock-in inventory, and a migration checklist for Android /
        Linux / Windows.

Design rules:
  * 100% offline. No network code at all. Your data never leaves the box.
  * Read-only on the input. SQLite databases are opened mode=ro.
  * Python 3.9+ standard library only. No pip install, no rent, no landlord.
  * Only your own exported data. No DRM circumvention, no protocol
    impersonation, no credential scraping. Passwords are converted only
    from a CSV you exported yourself, into a chmod-600 file, and are
    never written into the report.

Copyright (c) 2026 A. Simoes (SimoesCTT). Source-Available Licence 1.0.
Not affiliated with Apple Inc. "Apple", "iCloud", "iPhone", "iMessage"
are trademarks of Apple Inc., used here only descriptively.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import os
import plistlib
import re
import shutil
import sqlite3
import sys
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path
from xml.etree import ElementTree as ET

VERSION = "0.1.0"
APPLE_EPOCH = datetime(2001, 1, 1, tzinfo=timezone.utc)

MEDIA_EXTS = {
    ".jpg", ".jpeg", ".heic", ".heif", ".png", ".gif", ".tiff", ".webp",
    ".mov", ".mp4", ".m4v", ".m4a", ".mp3", ".aac", ".wav", ".aiff",
}
PHOTO_EXTS = {".jpg", ".jpeg", ".heic", ".heif", ".png", ".gif", ".tiff", ".webp"}
VIDEO_EXTS = {".mov", ".mp4", ".m4v"}
AUDIO_EXTS = {".m4a", ".mp3", ".aac", ".wav", ".aiff"}
DOC_EXTS = {".pdf", ".docx", ".xlsx", ".pptx", ".pages", ".numbers", ".key",
            ".odt", ".rtf", ".epub"}
NOTE_EXTS = {".txt", ".md"}

# Things Apple still traps even after a full data export. Honest list.
STILL_TRAPPED = [
    ("iMessage / FaceTime identity",
     "Your blue-bubble identity lives on Apple's servers. Deregister "
     "iMessage before switching SIMs or group chats will swallow texts."),
    ("AirDrop / AirPlay / Handoff",
     "Proprietary protocols. Use a cross-platform local-share tool instead."),
    ("Apple Watch",
     "Pairs only with iPhone. Health data escapes (this kit reads it); "
     "the watch itself does not."),
    ("App Store purchases & subscriptions",
     "Apps, films and in-app purchases do not transfer to Android. "
     "Cancel subscriptions inside Apple before you leave."),
    ("Passkeys in iCloud Keychain",
     "Passwords export to CSV; passkeys generally do not. Re-register "
     "passkeys on the new device account by account."),
    ("Find My network",
     "AirTags and Find My accessories need an Apple device to manage."),
    ("HomeKit accessories",
     "Some hubs/accessories are HomeKit-only. Check Matter support."),
]

ESCAPE_CATEGORIES = [
    "contacts", "calendar", "photos", "videos", "messages",
    "health", "bookmarks", "passwords", "notes", "documents",
]


# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------

def human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{n} B"
        n /= 1024
    return f"{n} B"


def read_text(path: Path) -> str:
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return path.read_text(encoding=enc)
        except (UnicodeDecodeError, OSError):
            continue
    return ""


def unfold(lines):
    """RFC 5545/6350 line unfolding (continuation lines start with space)."""
    out = []
    for line in lines:
        if line[:1] in (" ", "\t") and out:
            out[-1] += line[1:]
        else:
            out.append(line.rstrip("\r\n"))
    return out


def safe_extract_zip(zpath: Path, dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    root = dest.resolve()
    with zipfile.ZipFile(zpath) as zf:
        for member in zf.infolist():
            target = (root / member.filename).resolve()
            if root != target and root not in target.parents:
                continue  # path traversal attempt: skip, never write outside
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(member) as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)
    return dest


# --------------------------------------------------------------------------
# parsers: one per Apple silo
# --------------------------------------------------------------------------

def parse_vcf(path: Path):
    contacts, cur = [], None
    for line in unfold(read_text(path).splitlines()):
        if line.upper() == "BEGIN:VCARD":
            cur = {"name": "", "phones": [], "emails": [], "org": "",
                   "birthday": "", "source": path.name}
        elif line.upper() == "END:VCARD" and cur is not None:
            if cur["name"] or cur["phones"] or cur["emails"]:
                contacts.append(cur)
            cur = None
        elif cur is not None and ":" in line:
            key, _, value = line.partition(":")
            key = key.split(";")[0].upper()
            value = value.strip()
            if key == "FN":
                cur["name"] = value
            elif key == "TEL" and value:
                cur["phones"].append(value)
            elif key == "EMAIL" and value:
                cur["emails"].append(value)
            elif key == "ORG":
                cur["org"] = value.replace(";", " ").strip()
            elif key == "BDAY":
                cur["birthday"] = value
    return contacts


def parse_ics(path: Path):
    events, cur = [], None
    for line in unfold(read_text(path).splitlines()):
        if line.upper() == "BEGIN:VEVENT":
            cur = {"summary": "", "start": "", "end": "", "location": "",
                   "description": "", "uid": "", "source": path.name}
        elif line.upper() == "END:VEVENT" and cur is not None:
            events.append(cur)
            cur = None
        elif cur is not None and ":" in line:
            key, _, value = line.partition(":")
            key = key.split(";")[0].upper()
            value = value.strip().replace("\\n", "\n").replace("\\,", ",")
            mapping = {"SUMMARY": "summary", "DTSTART": "start",
                       "DTEND": "end", "LOCATION": "location",
                       "DESCRIPTION": "description", "UID": "uid"}
            if key in mapping:
                cur[mapping[key]] = value
    return events


def parse_health_xml(path: Path):
    """Stream a Health export.xml; never load the whole thing into RAM."""
    counts, sources = Counter(), Counter()
    workouts = 0
    earliest = latest = None
    try:
        for _event, elem in ET.iterparse(path, events=("end",)):
            if elem.tag == "Record":
                counts[elem.get("type", "unknown")] += 1
                sources[elem.get("sourceName", "unknown")] += 1
                d = elem.get("startDate", "")[:10]
                if d:
                    earliest = d if earliest is None or d < earliest else earliest
                    latest = d if latest is None or d > latest else latest
            elif elem.tag == "Workout":
                workouts += 1
            elem.clear()
    except ET.ParseError:
        return None
    if not counts and not workouts:
        return None
    return {"records": sum(counts.values()), "workouts": workouts,
            "by_type": dict(counts.most_common()),
            "sources": dict(sources.most_common(20)),
            "earliest": earliest, "latest": latest, "source": path.name}


def _walk_plist_bookmarks(node, out):
    if isinstance(node, dict):
        uri = node.get("URLString") or node.get("url")
        if isinstance(uri, str) and uri.startswith(("http://", "https://")):
            title = ""
            uri_dict = node.get("URIDictionary")
            if isinstance(uri_dict, dict):
                title = uri_dict.get("title", "") or ""
            out.append({"title": title or node.get("Title", "") or uri,
                        "url": uri})
        for value in node.values():
            _walk_plist_bookmarks(value, out)
    elif isinstance(node, list):
        for item in node:
            _walk_plist_bookmarks(item, out)


def parse_bookmarks(path: Path):
    out = []
    if path.suffix.lower() == ".plist":
        try:
            with open(path, "rb") as fh:
                _walk_plist_bookmarks(plistlib.load(fh), out)
        except Exception:
            return out
    else:  # Netscape bookmark HTML (Safari export)
        text = read_text(path)
        for href, title in re.findall(
                r'<A[^>]+HREF="([^"]+)"[^>]*>([^<]*)</A>', text, re.I):
            out.append({"title": html.unescape(title).strip() or href,
                        "url": html.unescape(href)})
    # de-duplicate, keep order
    seen, uniq = set(), []
    for b in out:
        if b["url"] not in seen:
            seen.add(b["url"])
            uniq.append(b)
    return uniq


def parse_passwords_csv(path: Path):
    """Apple Passwords / iCloud Keychain CSV export -> Bitwarden rows.

    Returns None if the CSV is not a password export. The caller writes
    the converted file with 0600 permissions and never puts secrets in
    the report.
    """
    try:
        with open(path, newline="", encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh)
            if not reader.fieldnames:
                return None
            fields = {f.strip().lower(): f for f in reader.fieldnames if f}
            if not ({"password"} & set(fields)) or \
               not ({"url", "website", "site"} & set(fields)):
                return None

            def get(row, *names):
                for n in names:
                    if n in fields:
                        return (row.get(fields[n]) or "").strip()
                return ""

            rows = []
            for row in reader:
                rows.append({
                    "folder": "", "favorite": "",
                    "type": "login",
                    "name": get(row, "title", "name") or get(row, "url"),
                    "notes": get(row, "notes", "note"),
                    "fields": "",
                    "reprompt": "",
                    "login_uri": get(row, "url", "website", "site"),
                    "login_username": get(row, "username", "user name",
                                          "login"),
                    "login_password": get(row, "password"),
                    "login_totp": get(row, "otpauth", "otp", "totp"),
                })
            return rows
    except (OSError, csv.Error, UnicodeDecodeError):
        return None


def _apple_date(value):
    """Messages DB dates: seconds or nanoseconds since 2001-01-01."""
    if value in (None, 0, ""):
        return ""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return str(value)
    if v > 1e17:      # nanoseconds
        v /= 1e9
    elif v > 1e14:    # microseconds (rare)
        v /= 1e6
    try:
        return (APPLE_EPOCH + timedelta(seconds=v)).isoformat()
    except (OverflowError, ValueError):
        return ""


def _blob_text(blob):
    """Best-effort text from attributedBody blobs (newer macOS/iOS)."""
    if not blob:
        return ""
    try:
        raw = bytes(blob).decode("utf-8", "ignore")
    except Exception:
        return ""
    # Printable runs, longest first; drop the usual class-name noise.
    runs = [r.strip() for r in re.findall(r"[\x20-\x7e\u00a0-\uffff]{4,}", raw)]
    noise = ("NSString", "NSMutable", "NSDictionary", "NSObject",
             "streamtyped", "bplist", "__kIM")
    runs = [r for r in runs if not any(n in r for n in noise)]
    return max(runs, key=len) if runs else ""


def parse_messages_db(path: Path):
    """Mac chat.db / iOS sms.db, opened read-only. None if not messages."""
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except sqlite3.Error:
        return None
    try:
        tables = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if "message" not in tables:
            return None
        cols = {r[1] for r in con.execute("PRAGMA table_info(message)")}
        if "text" not in cols and "attributedBody" not in cols:
            return None
        handles = {}
        if "handle" in tables:
            try:
                handles = {r[0]: r[1] for r in con.execute(
                    "SELECT ROWID, id FROM handle")}
            except sqlite3.Error:
                handles = {}
        select = ["ROWID"]
        for c in ("text", "date", "is_from_me", "handle_id",
                  "attributedBody", "service"):
            select.append(c if c in cols else f"NULL AS {c}")
        messages = []
        for row in con.execute(
                f"SELECT {', '.join(select)} FROM message ORDER BY date"):
            _rowid, text, date, is_from_me, handle_id, blob, service = row
            if not text:
                text = _blob_text(blob)
            messages.append({
                "date": _apple_date(date),
                "from_me": bool(is_from_me),
                "with": handles.get(handle_id, str(handle_id or "")),
                "service": service or "",
                "text": text or "",
            })
        return messages
    except sqlite3.Error:
        return None
    finally:
        con.close()


def parse_backup_manifest(path: Path):
    """Unencrypted iPhone backup Manifest.db inventory."""
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except sqlite3.Error:
        return None
    try:
        tables = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if "Files" not in tables:
            return None
        domains = Counter()
        total = 0
        for domain, _rel in con.execute(
                "SELECT domain, relativePath FROM Files"):
            domains[domain or "unknown"] += 1
            total += 1
        return {"files": total, "domains": dict(domains.most_common(30)),
                "source": path.name}
    except sqlite3.Error:
        return None
    finally:
        con.close()


# --------------------------------------------------------------------------
# scan
# --------------------------------------------------------------------------

def scan(input_path: Path, out_dir: Path, copy_media=False,
         hash_media=False) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    root = input_path
    if input_path.is_file() and input_path.suffix.lower() == ".zip":
        root = safe_extract_zip(input_path, out_dir / "_extracted")
    if not root.exists():
        raise SystemExit(f"input not found: {input_path}")

    contacts, events, bookmarks, messages = [], [], [], []
    health, backup, password_rows = None, None, None
    media, notes, documents = [], [], []
    total_bytes = 0
    file_count = 0

    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.name.startswith("._"):
            continue
        file_count += 1
        size = path.stat().st_size
        total_bytes += size
        ext = path.suffix.lower()
        name = path.name.lower()

        if ext == ".vcf":
            contacts.extend(parse_vcf(path))
        elif ext == ".ics":
            events.extend(parse_ics(path))
        elif name in ("export.xml",) or (
                ext == ".xml" and "health" in str(path).lower()):
            health = parse_health_xml(path) or health
        elif ext == ".plist" and "bookmark" in name:
            bookmarks.extend(parse_bookmarks(path))
        elif ext in (".html", ".htm") and "bookmark" in name:
            bookmarks.extend(parse_bookmarks(path))
        elif ext == ".csv" and password_rows is None:
            password_rows = parse_passwords_csv(path)
        elif name == "manifest.db":
            backup = parse_backup_manifest(path) or backup
        elif ext in (".db", ".sqlite") or name in (
                "chat.db", "sms.db",
                "3d0d7e5fb2ce288813306e4d4636310f047a3d28"):
            found = parse_messages_db(path)
            if found:
                messages.extend(found)
        elif ext in MEDIA_EXTS:
            media.append({"path": str(path.relative_to(root)),
                          "bytes": size, "ext": ext,
                          "kind": ("photo" if ext in PHOTO_EXTS else
                                   "video" if ext in VIDEO_EXTS else "audio")})
        elif ext in NOTE_EXTS:
            words = len(read_text(path).split())
            notes.append({"path": str(path.relative_to(root)),
                          "bytes": size, "words": words})
        elif ext in DOC_EXTS:
            documents.append({"path": str(path.relative_to(root)),
                              "bytes": size, "ext": ext})

    # de-duplicate contacts by name+first phone/email
    seen, uniq_contacts = set(), []
    for c in contacts:
        key = (c["name"].lower(),
               (c["phones"] or c["emails"] or [""])[0].lower())
        if key not in seen:
            seen.add(key)
            uniq_contacts.append(c)
    contacts = uniq_contacts

    dupes = []
    if hash_media and media:
        by_hash = defaultdict(list)
        for m in media:
            h = hashlib.sha256()
            with open(root / m["path"], "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
            by_hash[h.hexdigest()].append(m["path"])
        dupes = [v for v in by_hash.values() if len(v) > 1]

    if copy_media and media:
        dest_root = out_dir / "media"
        for m in media:
            dest = dest_root / m["path"]
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.exists():
                shutil.copy2(root / m["path"], dest)

    photos = [m for m in media if m["kind"] == "photo"]
    videos = [m for m in media if m["kind"] == "video"]
    heic = [m for m in media if m["ext"] in (".heic", ".heif")]
    dates = [m["date"] for m in messages if m["date"]]

    found = {
        "contacts": len(contacts), "calendar": len(events),
        "photos": len(photos), "videos": len(videos),
        "messages": len(messages),
        "health": (health or {}).get("records", 0),
        "bookmarks": len(bookmarks),
        "passwords": len(password_rows or []),
        "notes": len(notes), "documents": len(documents),
    }
    escaped = [c for c in ESCAPE_CATEGORIES if found[c] > 0]
    readiness = round(100 * len(escaped) / len(ESCAPE_CATEGORIES))

    report = {
        "tool": "CTT Exodus - Apple Escape Kit",
        "version": VERSION,
        "generated": datetime.now(timezone.utc).isoformat(),
        "input": str(input_path),
        "files_scanned": file_count,
        "bytes_scanned": total_bytes,
        "counts": found,
        "media_bytes": sum(m["bytes"] for m in media),
        "heic_photos_needing_conversion": len(heic),
        "duplicate_media_groups": len(dupes),
        "messages_date_range": [min(dates), max(dates)] if dates else [],
        "health": health,
        "iphone_backup": backup,
        "escape_readiness_percent": readiness,
        "escaped_categories": escaped,
        "missing_categories": [c for c in ESCAPE_CATEGORIES
                               if c not in escaped],
        "still_trapped": [{"item": a, "note": b} for a, b in STILL_TRAPPED],
        "offline": True,
    }

    _write_outputs(out_dir, report, contacts, events, bookmarks, messages,
                   media, notes, documents, password_rows, dupes)
    return report


def _write_outputs(out, report, contacts, events, bookmarks, messages,
                   media, notes, documents, password_rows, dupes):
    def dump(name, data):
        (out / name).write_text(
            json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    dump("report.json", report)
    dump("contacts.json", contacts)
    dump("events.json", events)
    dump("bookmarks.json", bookmarks)
    dump("inventory.json", {"media": media, "notes": notes,
                            "documents": documents,
                            "duplicate_groups": dupes})
    if report.get("health"):
        dump("health-summary.json", report["health"])

    with open(out / "contacts.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["name", "phones", "emails", "org", "birthday"])
        for c in contacts:
            w.writerow([c["name"], "; ".join(c["phones"]),
                        "; ".join(c["emails"]), c["org"], c["birthday"]])
    with open(out / "events.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["summary", "start", "end", "location", "description"])
        for e in events:
            w.writerow([e["summary"], e["start"], e["end"],
                        e["location"], e["description"]])
    with open(out / "messages.jsonl", "w", encoding="utf-8") as fh:
        for m in messages:
            fh.write(json.dumps(m, ensure_ascii=False) + "\n")

    if password_rows:
        pw_path = out / "passwords-bitwarden.csv"
        fields = ["folder", "favorite", "type", "name", "notes", "fields",
                  "reprompt", "login_uri", "login_username",
                  "login_password", "login_totp"]
        with open(pw_path, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=fields)
            w.writeheader()
            w.writerows(password_rows)
        try:
            os.chmod(pw_path, 0o600)
        except OSError:
            pass

    (out / "MIGRATION-CHECKLIST.md").write_text(
        _checklist(report), encoding="utf-8")
    (out / "report.html").write_text(_report_html(report), encoding="utf-8")


def _checklist(report) -> str:
    c = report["counts"]
    lines = [
        "# Your Apple Escape Checklist",
        "",
        f"Escape readiness: **{report['escape_readiness_percent']}%** "
        f"({len(report['escaped_categories'])}/"
        f"{len(ESCAPE_CATEGORIES)} categories liberated)",
        "",
        "## Liberated (open formats in this folder)",
        "",
    ]
    labels = {
        "contacts": f"{c['contacts']} contacts -> contacts.json / .csv "
                    "(import into Android, Thunderbird, Nextcloud)",
        "calendar": f"{c['calendar']} events -> events.json / .csv",
        "photos": f"{c['photos']} photos inventoried"
                  + (f" ({report['heic_photos_needing_conversion']} HEIC "
                     "need conversion for older Windows/Android)"
                     if report["heic_photos_needing_conversion"] else ""),
        "videos": f"{c['videos']} videos inventoried",
        "messages": f"{c['messages']} messages -> messages.jsonl",
        "health": f"{c['health']} health records -> health-summary.json",
        "bookmarks": f"{c['bookmarks']} bookmarks -> bookmarks.json",
        "passwords": f"{c['passwords']} passwords -> "
                     "passwords-bitwarden.csv (import, then DELETE it)",
        "notes": f"{c['notes']} notes inventoried",
        "documents": f"{c['documents']} documents inventoried",
    }
    for cat in report["escaped_categories"]:
        lines.append(f"- [x] {labels[cat]}")
    for cat in report["missing_categories"]:
        lines.append(f"- [ ] {cat}: not in this export - request it from "
                     "privacy.apple.com or export it from the app")
    lines += ["", "## Still trapped in Apple (plan around these)", ""]
    for item in report["still_trapped"]:
        lines.append(f"- **{item['item']}** - {item['note']}")
    lines += [
        "", "## Before you wipe / sell the iPhone", "",
        "1. Deregister iMessage (Settings > Messages off, or Apple's "
        "deregister page) so texts reach your new phone.",
        "2. Cancel App Store subscriptions; they do not transfer.",
        "3. Export passwords and re-register passkeys on the new device.",
        "4. Keep this folder backed up in two places. It is your data now, "
        "in formats no landlord controls.",
        "5. Sign out of iCloud and turn off Find My before selling.",
        "",
        "Generated offline by CTT Exodus. No data left this computer.",
    ]
    return "\n".join(lines) + "\n"


def _report_html(report) -> str:
    c = report["counts"]
    rows = "".join(
        f"<tr><td>{html.escape(k)}</td><td>{v:,}</td></tr>"
        for k, v in c.items())
    trapped = "".join(
        f"<li><b>{html.escape(t['item'])}</b> - {html.escape(t['note'])}</li>"
        for t in report["still_trapped"])
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>CTT Exodus - Apple Escape Report</title>
<style>body{{font-family:system-ui,sans-serif;max-width:760px;margin:2rem auto;
padding:0 1rem;line-height:1.5}}table{{border-collapse:collapse}}
td{{border:1px solid #ccc;padding:.35rem .8rem}}
.big{{font-size:3rem;font-weight:800}}</style></head><body>
<h1>Your Apple Escape Report</h1>
<p class="big">{report['escape_readiness_percent']}% liberated</p>
<p>{report['files_scanned']:,} files scanned
({human_size(report['bytes_scanned'])}), entirely offline.
Media: {human_size(report['media_bytes'])}.
HEIC photos needing conversion: {report['heic_photos_needing_conversion']:,}.</p>
<table>{rows}</table>
<h2>Still trapped</h2><ul>{trapped}</ul>
<p>Open-format exports sit next to this report: contacts, events,
messages, bookmarks, health summary, inventory, and
MIGRATION-CHECKLIST.md. Generated by CTT Exodus v{VERSION} (SimoesCTT).
Not affiliated with Apple Inc.</p>
</body></html>
"""


# --------------------------------------------------------------------------
# demo data: a synthetic Apple export so anyone can try it in 10 seconds
# --------------------------------------------------------------------------

def make_demo(dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "contacts.vcf").write_text(
        "BEGIN:VCARD\nVERSION:3.0\nFN:Ada Example\n"
        "TEL:+65 9000 0001\nEMAIL:ada@example.com\nEND:VCARD\n"
        "BEGIN:VCARD\nVERSION:3.0\nFN:Ben Example\n"
        "TEL:+61 400 000 002\nEMAIL:ben@example.com\n"
        "ORG:Example Pty Ltd\nEND:VCARD\n", encoding="utf-8")
    (dest / "calendar.ics").write_text(
        "BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:demo-1\n"
        "SUMMARY:Escape Apple Day\nDTSTART:20261220T090000Z\n"
        "DTEND:20261220T100000Z\nLOCATION:Singapore\nEND:VEVENT\n"
        "END:VCALENDAR\n", encoding="utf-8")
    (dest / "Bookmarks.html").write_text(
        '<DL><DT><A HREF="https://example.com">Example</A></DL>',
        encoding="utf-8")
    health_dir = dest / "apple_health_export"
    health_dir.mkdir(exist_ok=True)
    (health_dir / "export.xml").write_text(
        '<?xml version="1.0"?><HealthData>'
        '<Record type="HKQuantityTypeIdentifierStepCount" '
        'sourceName="iPhone" startDate="2026-12-01 08:00:00 +0800" '
        'value="8000"/>'
        '<Record type="HKQuantityTypeIdentifierHeartRate" '
        'sourceName="Watch" startDate="2026-12-02 08:00:00 +0800" '
        'value="62"/>'
        '<Workout workoutActivityType="HKWorkoutActivityTypeRunning"/>'
        "</HealthData>", encoding="utf-8")
    (dest / "Passwords.csv").write_text(
        "Title,URL,Username,Password,Notes,OTPAuth\n"
        "Example,https://example.com,ada,correct-horse-battery,,"
        "\n", encoding="utf-8")
    (dest / "note.txt").write_text("Freedom note.\n", encoding="utf-8")
    (dest / "photo1.jpg").write_bytes(b"\xff\xd8\xff\xe0demo-jpeg")
    (dest / "photo2.heic").write_bytes(b"demo-heic")
    db = dest / "chat.db"
    if db.exists():
        db.unlink()
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE handle (ROWID INTEGER PRIMARY KEY, id TEXT)")
    con.execute("CREATE TABLE message (ROWID INTEGER PRIMARY KEY, text TEXT,"
                " date INTEGER, is_from_me INTEGER, handle_id INTEGER,"
                " service TEXT)")
    con.execute("INSERT INTO handle VALUES (1, '+6590000001')")
    con.execute("INSERT INTO message VALUES (1, 'Leaving the walled garden',"
                " 788918400, 1, 1, 'iMessage')")
    con.execute("INSERT INTO message VALUES (2, 'Welcome to freedom',"
                " 788918460, 0, 1, 'iMessage')")
    con.commit()
    con.close()
    return dest


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="exodus", description="CTT Exodus - Apple Escape Kit "
        "(offline liberation of your own Apple-exported data)")
    parser.add_argument("--version", action="version",
                        version=f"CTT Exodus {VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_scan = sub.add_parser("scan", help="scan an Apple export folder/.zip")
    p_scan.add_argument("input")
    p_scan.add_argument("--out", default="exodus-out")
    p_scan.add_argument("--copy-media", action="store_true",
                        help="copy photos/videos/audio into the output")
    p_scan.add_argument("--hash-media", action="store_true",
                        help="hash media to find exact duplicates (slow)")

    p_demo = sub.add_parser("demo", help="write a synthetic Apple export")
    p_demo.add_argument("--out", default="exodus-demo-input")

    args = parser.parse_args(argv)
    if args.command == "demo":
        dest = make_demo(Path(args.out))
        print(f"Demo Apple export written to {dest}")
        print(f"Now run: python3 exodus.py scan {dest} --out exodus-out")
        return 0

    report = scan(Path(args.input), Path(args.out),
                  copy_media=args.copy_media, hash_media=args.hash_media)
    c = report["counts"]
    print(f"CTT Exodus v{VERSION}: escape readiness "
          f"{report['escape_readiness_percent']}%")
    print("  " + ", ".join(f"{k}={v:,}" for k, v in c.items()))
    print(f"  report: {Path(args.out) / 'report.html'}")
    print(f"  checklist: {Path(args.out) / 'MIGRATION-CHECKLIST.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
