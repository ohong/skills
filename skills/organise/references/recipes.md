# Organise Recipes

Snippets and conventions for the organise skill.

## 1. Detect cloud-only placeholders before reading

On macOS, a cloud-only file carries the `SF_DATALESS` flag; opening it downloads it. Treat `.icloud`, `.gdoc`, `.gsheet` and `.gslides` files as pointers too.

```python
import os, stat

SF_DATALESS = 0x40000000

def is_dataless(path: str) -> bool:
    st = os.lstat(path)
    if getattr(st, "st_flags", 0) & SF_DATALESS:
        return True
    return stat.S_ISREG(st.st_mode) and st.st_size > 0 and st.st_blocks == 0
```

## 2. Recoverable Trash + JSONL audit log

```python
import json, os, shutil, time

TRASH = os.path.expanduser("~/.Trash")

def log_action(log_path: str, action: str, src: str, dst: str | None = None, reason: str = ""):
    with open(log_path, "a") as f:
        f.write(json.dumps({
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "action": action,
            "src": src,
            "dst": dst,
            "reason": reason,
        }) + "\n")

def move_to_trash(path: str, log_path: str, reason: str = ""):
    if not os.path.exists(path) and not os.path.islink(path):
        return None
    base = os.path.basename(path.rstrip("/"))
    dst = os.path.join(TRASH, base)
    if os.path.exists(dst) or os.path.islink(dst):
        stem, ext = os.path.splitext(base)
        i = 1
        while True:
            cand = os.path.join(TRASH, f"{stem}_{int(time.time())}_{i}{ext}")
            if not os.path.exists(cand) and not os.path.islink(cand):
                dst = cand
                break
            i += 1
    shutil.move(path, dst)
    log_action(log_path, "trash", path, dst, reason)
    return dst
```

## 3. Inspect cryptic PDFs on macOS with native PDFKit (zero dependencies)

```swift
import Foundation
import PDFKit

for arg in CommandLine.arguments.dropFirst() {
    let url = URL(fileURLWithPath: arg)
    if let doc = PDFDocument(url: url) {
        let title = (doc.documentAttributes?[PDFDocumentAttribute.titleAttribute] as? String) ?? ""
        let text = (doc.page(at: 0)?.string ?? "")
            .replacingOccurrences(of: "\n", with: " ")
            .prefix(240)
        print("FILE: \(url.lastPathComponent) | TITLE: \(title) | TEXT: \(text)")
    } else {
        print("FILE: \(url.lastPathComponent) | ERROR: unreadable")
    }
}
```

Run with: `swift /tmp/pdf_peek.swift file1.pdf file2.pdf`

## 4. Apply macOS Finder Tags (binary plist via `xattr`)

Finder color codes: `1` Gray, `2` Green, `3` Purple, `4` Blue, `5` Yellow, `6` Red, `7` Orange. Omit `\n<N>` for a plain keyword tag.

```python
import os, plistlib, subprocess

ATTR = "com.apple.metadata:_kMDItemUserTags"

def set_finder_tags(path: str, tags: list[str]) -> bool:
    if not os.path.exists(path):
        return False
    existing = []
    res = subprocess.run(["xattr", "-px", ATTR, path], capture_output=True, text=True)
    if res.returncode == 0 and res.stdout.strip():
        try:
            parsed = plistlib.loads(bytes.fromhex("".join(res.stdout.split())))
            if isinstance(parsed, list):
                existing = parsed
        except Exception:
            pass
    seen = {t.split("\n")[0] for t in existing}
    merged = list(existing)
    for t in tags:
        name = t.split("\n")[0]
        if name not in seen:
            merged.append(t)
            seen.add(name)
    bplist = plistlib.dumps(merged, fmt=plistlib.FMT_BINARY)
    return subprocess.run(["xattr", "-wx", ATTR, bplist.hex(), path], capture_output=True).returncode == 0
```

## 5. Standard protected-path exclusions

Skip these during empty-folder sweeps, deduplication, and reorganization unless explicitly requested:

```python
SKIP_DIR_NAMES = {
    ".git", "node_modules", ".venv", "venv", "__pycache__",
    ".next", "dist", "build", "target", ".cache", "site-packages",
}
SKIP_EXTS = (
    ".app", ".bundle", ".framework", ".photoslibrary", ".musiclibrary",
    ".xcodeproj", ".xcworkspace", ".pkg", ".rtfd", ".textbundle",
    ".pages", ".key", ".numbers",
)
```

## 6. Naming patterns

- Dated records such as receipts, invoices and lab reports: `YYYY-MM-DD_<Vendor-or-Type>_<Key-Detail>.ext`
- Monthly statements: `YYYY-MM_<Account>-Statement.ext`
- Papers and reports: `YYYY-MM_<Short-Title>_<Source-or-ID>.ext`
- Books and saved articles: `<Author>_<Short-Title>.ext`

On Linux, read PDF text with `pdftotext` or `pypdf` in place of the PDFKit recipe.

## 7. Tag scheme

Use one colour per category and plain keyword tags beneath it. A workable default: Finance green, Health and Security red, Travel and Media purple, Papers and Career blue, Writing and Notes yellow, Projects and Books orange, Archive and Screenshots gray. Keyword examples: `Statement`, `Receipt`, `Tax`, `Resume`, `Medical`. Run `mdimport` on tagged folders so Spotlight picks the tags up.

## 8. Where cloud drives live on macOS

- iCloud Drive: `~/Library/Mobile Documents/com~apple~CloudDocs`. `Desktop` and `Documents` may be links into it; leave sibling app containers alone.
- Google Drive, Dropbox, OneDrive: `~/Library/CloudStorage/<Provider>-*`, or `~/Dropbox`.
- After renaming a folder in iCloud Drive, check for an empty `<name> 3` stub left by a sync race and trash it.
