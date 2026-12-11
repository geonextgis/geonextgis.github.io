#!/usr/bin/env python3
"""Validate reading notes before they are committed or published.

Usage (from the repository root):

    python3 scripts/validate-reading-notes.py                 # check all notes
    python3 scripts/validate-reading-notes.py reading-notes/2026/2026-12-11-slug
    python3 scripts/validate-reading-notes.py --render        # also render a copy of the site
    python3 scripts/validate-reading-notes.py --render --with-fixtures   # test the framework

CI options:
    --format github            GitHub Actions annotations
    --quarantine DIR           move notes with FATAL problems out of the project
                               (into DIR) so the rest of the site still deploys;
                               always exits 0
    --write-index FILE         write a JSON index of all valid notes (title, DOI, URL…)

Severity:
    FATAL    the note would break the site build or must not be published
             (bad YAML, wrong folder layout, missing required metadata,
             duplicate DOI, executable code cells, template placeholders)
    ERROR    the note builds but is wrong (missing referenced asset, broken
             internal link, unknown citation key …)
    WARNING  worth fixing (missing standard section, unusual length …)

Exit status: 1 if any FATAL or ERROR (0 with --quarantine), else 0.
Requires Python 3.8+ and PyYAML. The schema lives in
reading-notes/_schema/reading-note.schema.json; see READING_NOTES_GUIDE.md.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    sys.exit("validate-reading-notes: PyYAML is required (pip install pyyaml)")

ROOT = Path(__file__).resolve().parent.parent
NOTES_DIR = "reading-notes"
SCHEMA_PATH = Path(NOTES_DIR) / "_schema" / "reading-note.schema.json"
FIXTURES_DIR = Path("_dev") / "reading-notes-fixtures"
SITE_URL = "https://geonextgis.github.io/"

SLUG_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})-[a-z0-9]+(?:-[a-z0-9]+)*$")
MAX_SLUG_LEN = 80
ALLOWED_FILES_IN_NOTES_ROOT = {"_metadata.yml", ".gitkeep", "README.md"}
PAGE_EXTS = {".qmd", ".md", ".ipynb", ".rmd", ".Rmd"}
ASSET_EXTS = {".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".pdf", ".bib", ".csv", ".json", ".csl"}
MAX_ASSET_BYTES = 5 * 1024 * 1024
WARN_ASSET_BYTES = 2 * 1024 * 1024
EXECUTABLE_ENGINES = {"python", "r", "julia", "bash", "sh", "sql", "ipython", "rcpp", "stan"}

STANDARD_SECTIONS = [
    "Executive summary",
    "Research background and knowledge gap",
    "Data and experimental design",
    "Methodology and model architecture",
    "Key results and scientific findings",
    "Scientific novelty and contributions",
    "Critical evaluation",
    "Research implications and future directions",
    "Reproducibility and research resources",
    "Overall assessment",
    "Citation",
    "Verification and limitations",
]
STANDARD_SUBSECTIONS = [
    "Methodological workflow",
    "Visual methodology schematic",
    "Strengths",
    "Limitations",
    "Unresolved research questions",
    "Potential improvements",
]
MIN_WORDS, MAX_WORDS = 1200, 3500

FATAL, ERROR, WARNING = "FATAL", "ERROR", "WARNING"


# ----------------------------------------------------------------- results

@dataclass
class Issue:
    severity: str
    path: str
    message: str
    line: int | None = None


@dataclass
class Note:
    dir: Path            # absolute
    rel: str             # reading-notes/YYYY/slug
    meta: dict = field(default_factory=dict)
    body: str = ""
    body_line: int = 1   # line number where the body starts
    fatal: bool = False


class Report:
    def __init__(self) -> None:
        self.issues: list[Issue] = []
        self.stray: list[Path] = []   # misplaced files/folders (moved by --quarantine)

    def add(self, severity: str, path: str | Path, message: str, line: int | None = None) -> None:
        self.issues.append(Issue(severity, str(path), message, line))

    def count(self, severity: str) -> int:
        return sum(1 for i in self.issues if i.severity == severity)

    def print(self, fmt: str) -> None:
        order = {FATAL: 0, ERROR: 1, WARNING: 2}
        for i in sorted(self.issues, key=lambda i: (i.path, order[i.severity], i.line or 0)):
            if fmt == "github":
                kind = {"FATAL": "error", "ERROR": "error", "WARNING": "warning"}[i.severity]
                loc = f"file={i.path}" + (f",line={i.line}" if i.line else "")
                msg = i.message.replace("%", "%25").replace("\n", "%0A")
                print(f"::{kind} {loc},title=Reading notes ({i.severity})::{msg}")
            else:
                loc = i.path + (f":{i.line}" if i.line else "")
                print(f"{i.severity:8} {loc}: {i.message}")
        if fmt == "json":
            return
        print(f"\n{self.count(FATAL)} fatal, {self.count(ERROR)} errors, {self.count(WARNING)} warnings")


# ------------------------------------------------------------------ helpers

def normalize_doi(doi: str | None) -> str | None:
    if not doi:
        return None
    d = str(doi).strip().lower()
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", d)
    d = re.sub(r"^doi:\s*", "", d)
    return d or None


def stringify_dates(value):
    """YAML turns unquoted 2026-01-31 into a date; treat it as the string Quarto sees."""
    if isinstance(value, (dt.date, dt.datetime)):
        return value.isoformat()[:10]
    if isinstance(value, list):
        return [stringify_dates(v) for v in value]
    if isinstance(value, dict):
        return {k: stringify_dates(v) for k, v in value.items()}
    return value


def split_front_matter(text: str):
    """Return (yaml_text, body, body_start_line) or (None, text, 1)."""
    m = re.match(r"\A﻿?---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(\r?\n|\Z)", text, re.S)
    if not m:
        return None, text, 1
    return m.group(1), text[m.end():], text[: m.end()].count("\n") + 1


def line_of(body: str, index: int, offset: int) -> int:
    return offset + body.count("\n", 0, index)


def strip_code(body: str) -> str:
    """Blank out fenced code blocks and inline code (keep line numbers)."""
    body = re.sub(r"(?ms)^(```+|~~~+).*?^\1[ \t]*$", lambda m: re.sub(r"[^\n]", " ", m.group(0)), body)
    body = re.sub(r"`[^`\n]+`", lambda m: " " * len(m.group(0)), body)
    return body


# --------------------------------------------------------- schema (subset)

def check_type(value, types) -> bool:
    if isinstance(types, str):
        types = [types]
    for t in types:
        if t == "string" and isinstance(value, str):
            return True
        if t == "integer" and isinstance(value, int) and not isinstance(value, bool):
            return True
        if t == "number" and isinstance(value, (int, float)) and not isinstance(value, bool):
            return True
        if t == "boolean" and isinstance(value, bool):
            return True
        if t == "array" and isinstance(value, list):
            return True
        if t == "object" and isinstance(value, dict):
            return True
    return False


def schema_errors(value, schema: dict, where: str) -> list[str]:
    """Validate against the JSON-Schema subset used by reading-note.schema.json."""
    if "anyOf" in schema:
        if any(not schema_errors(value, s, where) for s in schema["anyOf"]):
            return []
        return [f"{where}: does not match any allowed form"]
    errs: list[str] = []
    if "type" in schema and not check_type(value, schema["type"]):
        return [f"{where}: expected {schema['type']}, got {type(value).__name__}"]
    if "enum" in schema and value not in schema["enum"]:
        errs.append(f"{where}: '{value}' is not one of {', '.join(map(str, schema['enum']))}")
    if isinstance(value, str):
        if "minLength" in schema and len(value.strip()) < schema["minLength"]:
            errs.append(f"{where}: shorter than {schema['minLength']} characters")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errs.append(f"{where}: longer than {schema['maxLength']} characters ({len(value)})")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errs.append(f"{where}: '{value}' does not match {schema['pattern']}")
    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errs.append(f"{where}: needs at least {schema['minItems']} item(s)")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errs.append(f"{where}: at most {schema['maxItems']} items allowed")
        if schema.get("uniqueItems") and len(set(map(str, value))) != len(value):
            errs.append(f"{where}: items must be unique")
        if "items" in schema:
            for i, v in enumerate(value):
                errs.extend(schema_errors(v, schema["items"], f"{where}[{i}]"))
    return errs


# ------------------------------------------------------------- note checks

def discover(root: Path, report: Report, only: list[Path] | None) -> list[Note]:
    notes_root = root / NOTES_DIR
    notes: list[Note] = []
    if not notes_root.is_dir():
        report.add(FATAL, NOTES_DIR, "reading-notes/ directory is missing")
        return notes

    for entry in sorted(notes_root.iterdir()):
        name = entry.name
        if name.startswith((".", "_")) and name not in {".gitkeep"}:
            continue
        rel = entry.relative_to(root)
        if entry.is_file():
            if name not in ALLOWED_FILES_IN_NOTES_ROOT:
                report.add(FATAL, rel, "unexpected file; notes belong in reading-notes/YYYY/YYYY-MM-DD-slug/index.qmd")
                report.stray.append(entry)
            continue
        if not re.fullmatch(r"\d{4}", name):
            report.add(FATAL, rel, "unexpected folder; expected a four-digit year folder")
            report.stray.append(entry)
            continue
        for sub in sorted(entry.iterdir()):
            srel = sub.relative_to(root)
            if sub.name.startswith((".", "_")):
                continue
            if sub.is_file():
                report.add(FATAL, srel, "unexpected file in a year folder; each note needs its own folder")
                report.stray.append(sub)
                continue
            note = Note(dir=sub, rel=str(srel))
            notes.append(note)

    if only:
        wanted = {p.resolve() for p in only}
        notes = [n for n in notes if n.dir.resolve() in wanted
                 or any(w in n.dir.resolve().parents or w == n.dir.resolve() for w in wanted)
                 or (n.dir / "index.qmd").resolve() in wanted]
    return notes


def check_structure(note: Note, report: Report) -> None:
    slug = note.dir.name
    year = note.dir.parent.name
    m = SLUG_RE.match(slug)
    if not m:
        report.add(FATAL, note.rel, "folder name must be YYYY-MM-DD-lowercase-hyphenated-slug")
        note.fatal = True
    elif len(slug) > MAX_SLUG_LEN:
        report.add(ERROR, note.rel, f"folder name longer than {MAX_SLUG_LEN} characters")
    if m and m.group(1)[:4] != year:
        report.add(FATAL, note.rel, f"folder date {m.group(1)} is not in year folder {year}")
        note.fatal = True

    index = note.dir / "index.qmd"
    if not index.is_file():
        report.add(FATAL, note.rel, "index.qmd is missing")
        note.fatal = True

    for f in sorted(note.dir.rglob("*")):
        if f.is_dir():
            continue
        frel = f.relative_to(note.dir)
        if f.name == "index.qmd" and f.parent == note.dir:
            continue
        if f.suffix in PAGE_EXTS:
            report.add(FATAL, f"{note.rel}/{frel}", "only index.qmd may be a page; rename or remove this file (it would be published as a separate page)")
            note.fatal = True
        elif f.suffix.lower() not in ASSET_EXTS and not f.name.startswith("."):
            report.add(WARNING, f"{note.rel}/{frel}", f"unusual asset type '{f.suffix}'")
        size = f.stat().st_size
        if size > MAX_ASSET_BYTES:
            report.add(ERROR, f"{note.rel}/{frel}", f"file is {size / 1e6:.1f} MB; keep assets under {MAX_ASSET_BYTES // 1024 // 1024} MB")
        elif size > WARN_ASSET_BYTES:
            report.add(WARNING, f"{note.rel}/{frel}", f"file is {size / 1e6:.1f} MB; consider compressing it")


def load_note(note: Note, report: Report) -> None:
    index = note.dir / "index.qmd"
    path = f"{note.rel}/index.qmd"
    try:
        text = index.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        report.add(FATAL, path, "file is not valid UTF-8")
        note.fatal = True
        return
    fm, body, body_line = split_front_matter(text)
    if fm is None:
        report.add(FATAL, path, "missing YAML front matter (--- … --- at the top of the file)", 1)
        note.fatal = True
        return
    try:
        meta = yaml.safe_load(fm) or {}
    except yaml.YAMLError as e:
        line = getattr(getattr(e, "problem_mark", None), "line", None)
        report.add(FATAL, path, f"front matter is not valid YAML: {getattr(e, 'problem', e)}", (line + 2) if line is not None else 1)
        note.fatal = True
        return
    if not isinstance(meta, dict):
        report.add(FATAL, path, "front matter must be a YAML mapping", 1)
        note.fatal = True
        return
    note.meta = stringify_dates(meta)
    note.body = body
    note.body_line = body_line


def check_metadata(note: Note, schema: dict, report: Report) -> None:
    path = f"{note.rel}/index.qmd"
    meta = note.meta
    props = schema.get("properties", {})

    for key in schema.get("required", []):
        if key not in meta or meta[key] in (None, "", []):
            report.add(FATAL, path, f"required field '{key}' is missing or empty")
            note.fatal = True
    for key, value in meta.items():
        if key not in props:
            report.add(WARNING if schema.get("additionalProperties", True) else ERROR, path,
                       f"unknown field '{key}' (not part of the reading-note schema)")
            continue
        if value is None:
            report.add(ERROR, path, f"field '{key}' is empty; delete optional fields you cannot fill")
            continue
        checked = normalize_doi(value) if key == "doi" and isinstance(value, str) else value
        for msg in schema_errors(checked, props[key], key):
            sev = FATAL if key in schema.get("required", []) else ERROR
            report.add(sev, path, msg)
            if sev == FATAL:
                note.fatal = True

    # template placeholders left in metadata
    def walk(v, where):
        if isinstance(v, str) and re.search(r"<[^<>\n]*(…|\.\.\.|YYYY|https?://…|[A-Z][a-z]+ [^<>\n]*)>", v):
            report.add(FATAL, path, f"{where}: template placeholder left in place: {v!r}")
            note.fatal = True
        elif isinstance(v, list):
            for i, x in enumerate(v):
                walk(x, f"{where}[{i}]")
    for k, v in meta.items():
        walk(v, k)

    # folder date must match note date
    m = SLUG_RE.match(note.dir.name)
    date = meta.get("date")
    if m and isinstance(date, str) and date != m.group(1):
        report.add(FATAL, path, f"date {date} does not match folder date {m.group(1)}")
        note.fatal = True
    if isinstance(date, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        try:
            d = dt.date.fromisoformat(date)
            if d > dt.date.today() + dt.timedelta(days=1):
                report.add(WARNING, path, f"note date {date} is in the future")
        except ValueError:
            report.add(FATAL, path, f"date {date} is not a real calendar date")
            note.fatal = True
    pub = meta.get("publication-date")
    if isinstance(pub, str):
        pm = re.fullmatch(r"(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?", pub)
        try:
            if pm and pm.group(2):
                dt.date(int(pm.group(1)), int(pm.group(2)), int(pm.group(3) or 1))
        except ValueError:
            report.add(FATAL, path, f"publication-date {pub} is not a real calendar date")
            note.fatal = True
    if isinstance(pub, str) and isinstance(date, str) and pub[:10] > date:
        report.add(WARNING, path, f"publication-date {pub} is after the note date {date}")

    doi = meta.get("doi")
    if isinstance(doi, str) and re.match(r"^(https?://|doi:)", doi.strip(), re.I):
        report.add(WARNING, path, "write the DOI bare (10.xxxx/…), without https://doi.org/ or doi:")

    # optional assets referenced in metadata
    for key in ("image", "bibliography"):
        val = meta.get(key)
        if isinstance(val, str) and val and not (note.dir / val).is_file():
            report.add(ERROR, path, f"{key} '{val}' does not exist in the note folder (the site still builds; remove the field or add the file)")

    if isinstance(meta.get("image"), str) and not meta.get("image-alt"):
        report.add(WARNING, path, "image has no image-alt text")

    recommended = props.get("categories", {}).get("x-recommended", [])
    for c in meta.get("categories") or []:
        if isinstance(c, str) and c not in recommended:
            near = [r for r in recommended if r.lower() == c.lower()]
            if near:
                report.add(ERROR, path, f"category '{c}' differs only in case from '{near[0]}'; use the exact spelling")
            else:
                report.add(WARNING, path, f"new category '{c}' (allowed; check it is not a synonym of an existing one)")


def check_body(note: Note, report: Report, root: Path) -> None:
    path = f"{note.rel}/index.qmd"
    body, off = note.body, note.body_line

    # executable code cells would need Python/R/Julia in CI
    for m in re.finditer(r"(?m)^\s*(```+|~~~+)\s*\{([A-Za-z0-9_+-]+)", body):
        engine = m.group(2).lower()
        if engine in EXECUTABLE_ENGINES:
            report.add(FATAL, path, f"executable {{{engine}}} code cell; notes cannot run code. Use ```{engine} (no braces) to show code, or a static image / {{ojs}} chart", line_of(body, m.start(), off))
            note.fatal = True

    prose = strip_code(body)

    # template placeholders
    for m in re.finditer(r"<(…|\.\.\.|[A-Z][a-z]+(?: [^<>\n]*)?|key|keyword|name|volume|pages|https?://…[^<>\n]*|10\.xxxx[^<>\n]*)>", prose):
        if re.fullmatch(r"<[A-Z][a-z]+>", m.group(0)) and m.group(1) in {"Br", "Hr"}:
            continue
        report.add(FATAL, path, f"template placeholder left in place: {m.group(0)}", line_of(prose, m.start(), off))
        note.fatal = True

    # manual section numbers
    for m in re.finditer(r"(?m)^(#{2,4})\s+\d+(\.\d+)*\.?\s", prose):
        report.add(WARNING, path, "do not type section numbers in headings; they are added automatically", line_of(prose, m.start(), off))

    # standard sections
    headings = [h.strip().rstrip("#").strip() for h in re.findall(r"(?m)^#{2,3}\s+(.+?)\s*(?:\{[^}]*\})?\s*$", prose)]
    lower = {h.lower() for h in headings}
    missing = [s for s in STANDARD_SECTIONS + STANDARD_SUBSECTIONS if s.lower() not in lower]
    if missing:
        report.add(WARNING, path, f"{len(missing)} standard section(s) not found: {'; '.join(missing)}")
    if re.search(r"(?m)^#\s", prose):
        report.add(ERROR, path, "do not use level-1 headings (#); the title comes from metadata. Start sections with ##")
    if re.search(r"(?mi)^#{2,3}\s+publication details\s*$", prose):
        report.add(ERROR, path, "remove the 'Publication details' section; it is generated from metadata")

    # length
    words = len(re.findall(r"[A-Za-z0-9][\w'’-]*", re.sub(r"(?s)\$\$.*?\$\$", " ", prose)))
    if words < MIN_WORDS:
        report.add(WARNING, path, f"body has about {words} words; notes are usually {MIN_WORDS}-{MAX_WORDS}")
    elif words > MAX_WORDS:
        report.add(WARNING, path, f"body has about {words} words; consider tightening to under {MAX_WORDS}")

    # BibTeX block
    if "```bibtex" not in body and "``` bibtex" not in body:
        report.add(WARNING, path, "no ```bibtex block in the Citation section")

    # relative links and images
    targets = [(m.group(1), m.start()) for m in re.finditer(r"!?\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)", prose)]
    targets += [(m.group(2), m.start()) for m in re.finditer(r"\b(src|href)\s*=\s*\"([^\"]+)\"", prose)]
    for target, pos in targets:
        if re.match(r"^(https?:|mailto:|data:|#|ftp:|\{\{)", target):
            continue
        clean = target.split("#")[0].split("?")[0]
        if not clean:
            continue
        if clean.startswith("/"):
            dest = root / clean.lstrip("/")
        else:
            dest = (note.dir / clean)
        candidates = [dest]
        if dest.suffix == ".html":
            candidates += [dest.with_suffix(".qmd"), dest.with_suffix(".md")]
        if clean.endswith("/"):
            candidates += [dest / "index.qmd"]
        if not any(c.exists() for c in candidates):
            report.add(ERROR, path, f"link or image target not found: {target}", line_of(prose, pos, off))
        else:
            try:
                (dest.resolve()).relative_to(root.resolve())
            except ValueError:
                report.add(ERROR, path, f"link points outside the website: {target}", line_of(prose, pos, off))

    # cross-references
    labels = set(re.findall(r"#((?:fig|tbl|eq|sec|lst)-[\w-]+)", body))
    labels |= set(re.findall(r"(?m)^\s*#\|\s*label:\s*((?:fig|tbl|eq|sec|lst)-[\w-]+)", body))
    for m in re.finditer(r"(?<![\w@])@((?:fig|tbl|eq|sec|lst)-[\w-]*\w)", prose):
        if m.group(1) not in labels:
            report.add(ERROR, path, f"cross-reference @{m.group(1)} has no matching label", line_of(prose, m.start(), off))

    # citations
    keys = {m.group(1) for m in re.finditer(r"(?<![\w.])@([A-Za-z0-9_][\w:.#$%&+?<>~/-]*\w)", re.sub(r"\S+@\S+\.\w+", " ", prose))}
    keys = {k for k in keys if not re.match(r"(fig|tbl|eq|sec|lst)-", k)}
    if keys:
        bib = note.meta.get("bibliography")
        bib_keys: set[str] = set()
        if isinstance(bib, str) and (note.dir / bib).is_file():
            bib_text = (note.dir / bib).read_text(encoding="utf-8", errors="replace")
            bib_keys = set(re.findall(r"@\w+\s*\{\s*([^,\s]+)\s*,", bib_text))
        if not bib_keys:
            report.add(ERROR, path, f"citations used ({', '.join(sorted(keys))}) but no bibliography file is available")
        else:
            for k in sorted(keys - bib_keys):
                report.add(ERROR, path, f"citation key @{k} not found in {bib}")


def check_duplicates(notes: list[Note], report: Report) -> None:
    by_doi: dict[str, list[Note]] = {}
    for n in notes:
        d = normalize_doi(n.meta.get("doi") if isinstance(n.meta.get("doi"), str) else None)
        if d:
            by_doi.setdefault(d, []).append(n)
    for d, group in by_doi.items():
        if len(group) < 2:
            continue
        group.sort(key=lambda n: (str(n.meta.get("date", "")), n.rel))
        first = group[0]
        for dup in group[1:]:
            report.add(FATAL, f"{dup.rel}/index.qmd", f"duplicate DOI {d}: already covered by {first.rel}")
            dup.fatal = True

    titles: dict[str, Note] = {}
    for n in notes:
        t = re.sub(r"\W+", " ", str(n.meta.get("title", "")).lower()).strip()
        if t and t in titles:
            report.add(WARNING, f"{n.rel}/index.qmd", f"same title as {titles[t].rel}")
        elif t:
            titles[t] = n

    cats: dict[str, set[str]] = {}
    for n in notes:
        for c in n.meta.get("categories") or []:
            if isinstance(c, str):
                cats.setdefault(c.lower(), set()).add(c)
    for variants in cats.values():
        if len(variants) > 1:
            report.add(WARNING, NOTES_DIR, f"category spelled in different ways: {', '.join(sorted(variants))}")


# ----------------------------------------------------------------- outputs

def write_index(notes: list[Note], out: Path, root: Path) -> None:
    rows = []
    for n in sorted(notes, key=lambda n: str(n.meta.get("date", "")), reverse=True):
        if n.fatal or n.meta.get("draft") is True:
            continue
        rel = Path(n.rel).relative_to(NOTES_DIR).as_posix()
        rows.append({
            "title": n.meta.get("title"),
            "doi": normalize_doi(n.meta.get("doi")),
            "date": n.meta.get("date"),
            "publication-date": n.meta.get("publication-date"),
            "journal": n.meta.get("journal"),
            "categories": n.meta.get("categories"),
            "url": f"{SITE_URL}{NOTES_DIR}/{rel}/",
            "path": f"{NOTES_DIR}/{rel}/index.qmd",
        })
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "generated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "count": len(rows),
        "notes": rows,
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def quarantine(notes: list[Note], stray: list[Path], dest: Path, root: Path) -> list[str]:
    moved = []
    for src in [n.dir for n in notes if n.fatal] + stray:
        if src.exists():
            rel = src.relative_to(root).as_posix()
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(target))
            moved.append(rel)
    return moved


def make_site_copy(root: Path, with_fixtures: bool) -> Path:
    """Copy the site to a temporary folder (without pre-render steps), optionally
    adding the development fixtures. Returns the copy's root."""
    tmp = Path(tempfile.mkdtemp(prefix="reading-notes-check-"))
    site = tmp / "site"
    ignore = shutil.ignore_patterns(".git", "docs", "_site", ".quarto", "node_modules", "__pycache__")
    shutil.copytree(root, site, ignore=ignore)
    # pre-render steps need R and network access; they do not affect notes
    cfg = site / "_quarto.yml"
    cfg.write_text(re.sub(r"(?m)^  pre-render:\n(?:    - .*\n)+", "", cfg.read_text(encoding="utf-8")), encoding="utf-8")
    if with_fixtures:
        fx = root / FIXTURES_DIR
        if not fx.is_dir():
            sys.exit(f"validate-reading-notes: {FIXTURES_DIR} not found")
        shutil.copytree(fx, site / NOTES_DIR, dirs_exist_ok=True)
    return site


def render_check(site: Path, report: Report) -> None:
    """Render a throw-away copy of the site and check the reading-notes output."""
    quarto = shutil.which("quarto")
    if not quarto:
        report.add(ERROR, "quarto", "quarto is not on PATH; cannot run --render")
        return
    print(f"Rendering a copy of the site in {site} …", flush=True)
    proc = subprocess.run([quarto, "render"], cwd=site, capture_output=True, text=True)
    log = proc.stdout + proc.stderr
    if proc.returncode != 0:
        tail = "\n".join(log.strip().splitlines()[-25:])
        report.add(FATAL, "quarto render", f"render failed (exit {proc.returncode}):\n{tail}")
        return
    for line in log.splitlines():
        if re.search(r"WARN|\(W\)", line) and ("reading-note" in line or NOTES_DIR in line):
            report.add(WARNING, "quarto render", re.sub(r"\x1b\[[0-9;]*m", "", line.strip()))

    out = site / "docs"
    landing = out / "reading-notes.html"
    feed = out / "reading-notes.xml"
    search = out / "search.json"
    landing_html = landing.read_text(encoding="utf-8") if landing.exists() else ""
    feed_xml = feed.read_text(encoding="utf-8") if feed.exists() else ""
    search_json = search.read_text(encoding="utf-8") if search.exists() else ""
    if not landing_html:
        report.add(FATAL, "reading-notes.html", "landing page was not rendered")
    if not feed_xml:
        report.add(ERROR, "reading-notes.xml", "RSS feed was not generated")

    # every note: page exists, is in archive, search index and (if recent) feed
    src_notes = sorted((site / NOTES_DIR).glob("[0-9][0-9][0-9][0-9]/*/index.qmd"))
    dated = []
    for idx in src_notes:
        fm, _, _ = split_front_matter(idx.read_text(encoding="utf-8"))
        meta = stringify_dates(yaml.safe_load(fm) or {}) if fm else {}
        if meta.get("draft") is True:
            continue
        rel = idx.parent.relative_to(site).as_posix()
        dated.append((str(meta.get("date", "")), rel, meta))
    dated.sort(reverse=True)
    for i, (_, rel, meta) in enumerate(dated):
        page = out / rel / "index.html"
        href = f"{rel}/index.html"
        if not page.exists():
            report.add(FATAL, rel, "note page was not rendered")
            continue
        if href not in landing_html:
            report.add(ERROR, rel, "note is missing from the archive listing")
        if href not in search_json:
            report.add(ERROR, rel, "note is missing from the search index")
        if i < 50 and href not in feed_xml:
            report.add(ERROR, rel, "note is missing from the RSS feed")
        for c in meta.get("categories") or []:
            if f">{c} <span class=\"quarto-category-count\">" not in landing_html.replace("&amp;", "&"):
                report.add(ERROR, rel, f"category '{c}' is missing from the category filter")

    # broken internal links in reading-notes output
    pages = [landing] + sorted((out / NOTES_DIR).rglob("*.html"))
    for page in pages:
        if not page.exists():
            continue
        html = re.sub(r"(?is)<script\b.*?</script>", " ", page.read_text(encoding="utf-8"))
        for m in re.finditer(r"\b(?:href|src)=\"([^\"]+)\"", html):
            t = m.group(1)
            if re.match(r"^(https?:|mailto:|data:|#|javascript:|//)", t):
                continue
            clean = t.split("#")[0].split("?")[0]
            if not clean:
                continue
            dest = (out / clean.lstrip("/")) if clean.startswith("/") else (page.parent / clean)
            if clean.endswith("/"):
                dest = dest / "index.html"
            if not dest.exists():
                rel_page = page.relative_to(out).as_posix()
                # a missing optional thumbnail is already reported as ERROR above; keep it a warning here
                sev = WARNING if re.search(r"\.(png|jpe?g|svg|webp)$", clean, re.I) else ERROR
                report.add(sev, f"docs/{rel_page}", f"broken internal link: {t}")



# --------------------------------------------------------------------- main

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="*", type=Path, help="note folders or index.qmd files (default: all)")
    ap.add_argument("--root", type=Path, default=ROOT, help="repository root")
    ap.add_argument("--format", choices=["text", "github", "json"], default="text")
    ap.add_argument("--strict", action="store_true", help="treat warnings as errors")
    ap.add_argument("--render", action="store_true", help="render a temporary copy of the site and check the output")
    ap.add_argument("--with-fixtures", action="store_true", help=f"check a temporary copy of the site with {FIXTURES_DIR} added (framework test)")
    ap.add_argument("--keep", action="store_true", help="keep the temporary site copy (and its docs/ output)")
    ap.add_argument("--quarantine", type=Path, metavar="DIR", help="move notes with FATAL problems to DIR; exit 0")
    ap.add_argument("--write-index", type=Path, metavar="FILE", help="write a JSON index of valid notes")
    args = ap.parse_args(argv)

    repo = args.root.resolve()
    schema = json.loads((repo / SCHEMA_PATH).read_text(encoding="utf-8"))
    report = Report()

    # --render / --with-fixtures work on a temporary copy, never on the repo
    site = make_site_copy(repo, args.with_fixtures) if (args.render or args.with_fixtures) else None
    root = site or repo
    if site and args.paths:
        args.paths = [site / p.resolve().relative_to(repo) if p.resolve().is_relative_to(repo) else p for p in args.paths]
    os.chdir(root)

    all_notes = discover(root, report, None)
    for n in all_notes:
        check_structure(n, report)
        if (n.dir / "index.qmd").is_file():
            load_note(n, report)
            if n.meta:
                check_metadata(n, schema, report)
                check_body(n, report, root)
    check_duplicates(all_notes, report)

    if args.paths:  # report only on the requested notes (duplicates still checked against all)
        wanted = [p.resolve() for p in args.paths]
        def keep_issue(i: Issue) -> bool:
            p = (root / i.path).resolve()
            return any(p == w or w in p.parents or p in w.parents or p == w.parent for w in wanted)
        report.issues = [i for i in report.issues if keep_issue(i)]

    if args.render:
        render_check(root, report)

    if args.write_index:
        write_index(all_notes, args.write_index, root)

    if args.quarantine:
        moved = quarantine(all_notes, report.stray, args.quarantine.resolve(), root)
        for rel in moved:
            report.add(WARNING, rel, f"excluded from this build (moved to {args.quarantine}) because of FATAL problems above")

    if args.format == "json":
        print(json.dumps([i.__dict__ for i in report.issues], indent=2))
    else:
        report.print(args.format)
        if not report.issues:
            print(f"{len(all_notes)} reading note(s) checked, no problems found.")

    if site:
        if args.keep:
            print(f"Temporary site kept at {site}")
        else:
            shutil.rmtree(site.parent, ignore_errors=True)

    if args.quarantine:
        return 0
    bad = report.count(FATAL) + report.count(ERROR) + (report.count(WARNING) if args.strict else 0)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
