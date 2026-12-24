# /// script
# requires-python = ">=3.12"
# dependencies = ["pdfminer.six==20260107"]
# ///
"""Convert transcript and handout PDFs in ``source-material/`` to clean Markdown beside each PDF.

Usage: ``uv run --script <this file> [PATH] [--dry-run] [--denylist FILE] [--no-denylist]``

PATH is a folder or one PDF inside ``source-material/``; the default is the whole folder. Three rules always hold:

- Originals are never changed, and an existing ``.md`` is never overwritten. To convert again, Swamy removes the old
  ``.md`` first.
- Nothing is written outside ``source-material/``.
- The institution's name never reaches the output. Every denylist match becomes ``[institution]`` and the text is scanned
  again; a match that survives writes nothing for that file. Reports never show a matched term. Without a denylist the
  run stops, unless ``--no-denylist`` accepts a check by hand.

The denylist is private: one term per line in ``.ai-private/institution-terms.txt``, in the repository or in the home
folder. AI tools never open it. It finds only the terms it lists, so add abbreviations and other spellings.

Page furniture is removed by its shape: a footer is a short last line of the form ``<text> | <page number>`` (possibly
followed by a one-word watermark), or a short line of that form standing on its own and carrying that page's number;
header decoration is a line whose tokens are all single characters. A scanned PDF has no text and is reported as failed.

This file is adapted from Swamy's governance hub and is identical in the four practice repositories.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

SOURCE_FOLDER = "source-material"  # the gitignored raw-inputs folder under the repository root
DENYLIST_RELATIVE = Path(".ai-private") / "institution-terms.txt"
SEPARATORS = re.compile(r"[\s_\-]+")

# A footer is the last non-blank line of a page, shaped like "<text> | <page number>".
FOOTER_PATTERN = re.compile(r"^.+\s\|\s+(\d+)\s*$")
# pdfminer sometimes places the footer mid-page; such a line is dropped only when it stands alone, is short and carries
# its page's number (true of all 89 footers in 52 lecture PDFs checked on 6 October 2026).
MAX_FOOTER_LENGTH = 80
# A watermark printed after the footer: one word in capital letters, such as CONFIDENTIAL or DRAFT.
WATERMARK_PATTERN = re.compile(r"^[A-Z]{4,}$")
REDACTION = "[institution]"  # replaces a denylisted term; generic, so it never names anyone
HEADER_SCAN_LINES = 8  # the header only ever sits in the first few non-empty lines of the first page
MIN_DECORATION_TOKENS = 5
TRANSCRIPT_LABEL = "video transcript"
REPLACEMENT_CHARACTER = chr(0xFFFD)


def find_denylist(root: Path, home: Path | None = None) -> Path | None:
    """Repo-local denylist if present, else the user-level one under ``home`` (default: the user's home), else None."""
    local = root / DENYLIST_RELATIVE
    if local.is_file():
        return local
    user = (home if home is not None else Path.home()) / DENYLIST_RELATIVE
    return user if user.is_file() else None


def load_terms(path: Path) -> list[str]:
    """Read terms, skipping blank and ``#`` lines; strips a BOM and CRLF. Raises FileNotFoundError if absent."""
    text = path.read_text(encoding="utf-8-sig")
    terms = []
    for line in text.splitlines():
        term = line.strip()
        if term and not term.startswith("#"):
            terms.append(term)
    return terms


def build_pattern(terms: list[str]) -> re.Pattern[str]:
    """Case-insensitive pattern; runs of space, hyphen or underscore in a term match any (or no) separator."""
    alternatives = []
    for term in terms:
        parts = [re.escape(part) for part in SEPARATORS.split(term.strip()) if part]
        if parts:
            alternatives.append(r"[\s_\-]*".join(parts))
    if not alternatives:
        raise ValueError("no terms to scan for")
    return re.compile("|".join(alternatives), re.IGNORECASE)


def scan_text(text: str, pattern: re.Pattern[str]) -> list[int]:
    """1-based line numbers containing a match."""
    return [number for number, line in enumerate(text.splitlines(), start=1) if pattern.search(line)]


def is_decoration(line: str) -> bool:
    """True for a letter-spaced title or a row of bullets: at least 5 tokens, each a single character."""
    tokens = line.split()
    return len(tokens) >= MIN_DECORATION_TOKENS and all(len(token) == 1 for token in tokens)


def _drop_leading_blanks(lines: list[str]) -> list[str]:
    start = 0
    while start < len(lines) and not lines[start].strip():
        start += 1
    return lines[start:]


def strip_header(lines: list[str]) -> list[str]:
    """Drop the page header: everything through the transcript label, else just decoration lines near the top."""
    seen = 0
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        seen += 1
        if seen > HEADER_SCAN_LINES:
            break
        if line.strip().lower() == TRANSCRIPT_LABEL:
            return _drop_leading_blanks(lines[index + 1 :])
    kept: list[str] = []
    seen = 0
    for line in lines:
        if line.strip():
            seen += 1
            if seen <= HEADER_SCAN_LINES and is_decoration(line):
                continue
        kept.append(line)
    return kept


def _drop_trailing_blanks(lines: list[str]) -> list[str]:
    end = len(lines)
    while end > 0 and not lines[end - 1].strip():
        end -= 1
    return lines[:end]


def drop_footer(lines: list[str]) -> list[str]:
    """Remove the footer: the last non-blank line when it has the footer shape, or the line above a trailing watermark.

    Footer-shaped lines anywhere else are left alone.
    """
    trimmed = _drop_trailing_blanks(lines)
    nonblank = [index for index, line in enumerate(trimmed) if line.strip()]
    if not nonblank:
        return trimmed
    candidate = nonblank[-1]
    if WATERMARK_PATTERN.match(trimmed[candidate].strip()) and len(nonblank) > 1:
        candidate = nonblank[-2]
    if FOOTER_PATTERN.match(trimmed[candidate]):
        return _drop_trailing_blanks(trimmed[:candidate] + trimmed[candidate + 1 :])
    return trimmed


def drop_numbered_footers(lines: list[str], page_number: int) -> list[str]:
    """Remove footer-shaped lines that stand alone (blank or page edge on both sides), are short and carry this
    page's number, wherever the extractor placed them. Lines inside a paragraph or with another number are kept."""
    kept: list[str] = []
    for index, line in enumerate(lines):
        match = FOOTER_PATTERN.match(line)
        alone = (index == 0 or not lines[index - 1].strip()) and (index == len(lines) - 1 or not lines[index + 1].strip())
        if match and alone and int(match.group(1)) == page_number and len(line.strip()) <= MAX_FOOTER_LENGTH:
            continue
        kept.append(line)
    return kept


def redact(text: str, pattern: re.Pattern[str]) -> str:
    """Replace every denylist match with the neutral marker; the caller scans the result again before writing."""
    return pattern.sub(REDACTION, text)


def reflow(lines: list[str]) -> list[str]:
    """Join hard-wrapped lines into paragraphs; a blank line ends a paragraph, a trailing hyphen joins without space."""
    paragraphs: list[str] = []
    current = ""
    for line in lines:
        text = line.strip()
        if not text:
            if current:
                paragraphs.append(current)
                current = ""
            continue
        if not current:
            current = text
        elif current.endswith("-"):
            current += text
        else:
            current += " " + text
    if current:
        paragraphs.append(current)
    return paragraphs


def page_paragraphs(page_text: str, *, first_page: bool, page_number: int | None = None) -> list[str]:
    """One page of extracted text to paragraphs; the header is stripped on the first page only. With the 1-based
    ``page_number``, a standalone footer carrying that number is also dropped from the middle of the page."""
    lines = page_text.splitlines()
    if first_page:
        lines = strip_header(lines)
    lines = drop_footer(lines)
    if page_number is not None:
        lines = drop_numbered_footers(lines, page_number)
    return reflow(lines)


def title_from_stem(stem: str) -> str:
    """The file stem without its leading ``NN - `` number; the rest is left exactly as written."""
    return re.sub(r"^\d+\s*-\s*", "", stem)


def render_markdown(title: str, source_name: str, paragraphs: list[str]) -> str:
    """The Markdown text for one lecture. Refuses text damaged by an encoding error (U+FFFD)."""
    parts = [title, source_name, *paragraphs]
    if any(REPLACEMENT_CHARACTER in part for part in parts):
        raise ValueError("text contains the Unicode replacement character; fix the source extraction")
    header = f"# {title}\n\nSource file: {source_name}\n\n"
    return header + "\n\n".join(paragraphs) + "\n"


def safe_output_path(pdf: Path, root: Path) -> Path:
    """The ``.md`` path beside ``pdf``; raises ``ValueError`` unless the PDF resolves to a place inside ``root``."""
    try:
        pdf.resolve().relative_to(root.resolve())
    except ValueError:
        raise ValueError(f"{pdf.name} resolves outside the root; refusing to write beside it") from None
    return pdf.with_suffix(".md")


@dataclass
class Report:
    """Outcome of one run. Entries are paths relative to the root, with forward slashes."""

    converted: list[str] = field(default_factory=list)  # in a dry run: what would be converted
    skipped: list[str] = field(default_factory=list)  # a Markdown file is already there
    failed: list[str] = field(default_factory=list)
    redacted: list[str] = field(default_factory=list)  # "path:line" where a denylist match was replaced, then written
    flagged: list[str] = field(default_factory=list)  # "path:line" where a match survived redaction; nothing written
    reasons: dict[str, str] = field(default_factory=dict)  # failed path -> short, safe reason


def extract_pages(pdf: Path) -> list[str]:
    """Text of each page, in reading order. pdfminer.six keeps the blank lines between paragraphs."""
    from pdfminer.high_level import extract_text  # imported here so the cleaning functions need no PDF library

    pages = extract_text(str(pdf)).split("\f")
    if pages and not pages[-1]:
        pages.pop()  # the text ends with a form feed after the last page
    return pages


def pdf_paragraphs(pdf: Path) -> list[str]:
    paragraphs: list[str] = []
    for index, page_text in enumerate(extract_pages(pdf)):
        paragraphs.extend(page_paragraphs(page_text, first_page=index == 0, page_number=index + 1))
    return paragraphs


def _label(pdf: Path, root: Path) -> str:
    """The PDF's path relative to ``root`` for reports, or its name alone when it points outside."""
    full, base = pdf.resolve(), root.resolve()
    return full.relative_to(base).as_posix() if full.is_relative_to(base) else pdf.name


def convert_tree(root: Path, *, dry_run: bool, pattern: re.Pattern[str] | None, pdfs: list[Path] | None = None) -> Report:
    """Convert every PDF under ``root``, or only ``pdfs``, to a Markdown file beside it; one bad file never stops the rest."""
    report = Report()
    for pdf in pdfs if pdfs is not None else _chosen_pdfs(root):
        relative = _label(pdf, root)
        try:
            target = safe_output_path(pdf, root)
            if target.exists():
                report.skipped.append(relative)
                continue
            paragraphs = pdf_paragraphs(pdf)
            if not paragraphs:
                raise ValueError("no extractable text")
            text = render_markdown(title_from_stem(pdf.stem), pdf.name, paragraphs)
            hits = scan_text(text, pattern) if pattern is not None else []
            if hits:  # redacted and re-scanned before writing, so the institution name never reaches the disk
                text = redact(text, pattern)
                survivors = scan_text(text, pattern)
                if survivors:
                    report.flagged.extend(f"{relative}:{line}" for line in survivors)
                    continue
                report.redacted.extend(f"{relative}:{line}" for line in hits)
            if not dry_run:
                with target.open("x", encoding="utf-8", newline="\n") as handle:  # "x" refuses an existing file
                    handle.write(text)
            report.converted.append(relative)
        except Exception as error:  # noqa: BLE001 - report the file and carry on with the rest
            report.failed.append(relative)
            # Only our own ValueError messages are shown; other messages could echo document text.
            report.reasons[relative] = str(error) if isinstance(error, ValueError) else type(error).__name__
    return report


def _chosen_pdfs(chosen: Path) -> list[Path]:
    """One PDF, or every PDF under a folder. The suffix is compared without case."""
    paths = [chosen] if chosen.is_file() else chosen.rglob("*")
    return sorted(path.resolve() for path in paths if path.suffix.lower() == ".pdf")


def main(argv: list[str], *, repo_root: Path | None = None, home: Path | None = None) -> int:
    parser = argparse.ArgumentParser(description="Convert PDFs in source-material/ to Markdown beside each PDF.")
    parser.add_argument("path", nargs="?", help=f"folder or PDF inside {SOURCE_FOLDER}/ (default: all of it)")
    parser.add_argument("--dry-run", action="store_true", help="list what would be converted; write nothing")
    parser.add_argument("--denylist", help="terms file to scan with (default: the repository or home denylist)")
    parser.add_argument("--no-denylist", action="store_true", help="convert without the name scan; check the output by hand")
    args = parser.parse_args(argv)

    repo = repo_root if repo_root is not None else Path(__file__).resolve().parents[2]
    source = repo / SOURCE_FOLDER
    chosen = Path(args.path) if args.path else source
    if not chosen.exists() or not chosen.resolve().is_relative_to(source.resolve()):
        print(f"error: the path must exist and be inside {SOURCE_FOLDER}/; nothing was converted")
        return 1
    pattern = None
    if args.no_denylist:
        print("notice: no name scan was run; check every new file for institution names by hand")
    else:
        try:  # fail closed: a denylist that is absent or unusable stops the run
            denylist = Path(args.denylist) if args.denylist else find_denylist(repo, home)
            if denylist is None:
                raise FileNotFoundError
            pattern = build_pattern(load_terms(denylist))
        except (OSError, ValueError):
            print(
                "error: the institution denylist is missing, unreadable or empty; nothing was converted. Swamy creates "
                f"~/{DENYLIST_RELATIVE.as_posix()}, or passes --no-denylist to check by hand"
            )
            return 1

    report = convert_tree(source, dry_run=args.dry_run, pattern=pattern, pdfs=_chosen_pdfs(chosen))
    verb = "would convert" if args.dry_run else "converted"
    lines = [f"{verb} {path}" for path in report.converted]
    lines += [f"skipped {path} (a .md is already there)" for path in report.skipped]
    lines += [f"FAILED {path} ({report.reasons[path]})" for path in report.failed]
    lines += [f"REDACTED {hit}" for hit in report.redacted]
    lines += [f"FLAGGED {hit}" for hit in report.flagged]
    for line in lines:  # a file name can hold the name too
        print(redact(line, pattern) if pattern is not None else line)
    print(
        f"summary: {len(report.converted)} {verb}, {len(report.skipped)} skipped, "
        f"{len(report.failed)} failed, {len(report.redacted)} redacted, {len(report.flagged)} flagged"
    )
    return 1 if report.failed or report.flagged else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # odd file names must not crash a Windows console
    sys.exit(main(sys.argv[1:]))
