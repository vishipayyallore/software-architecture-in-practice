"""Tests for transcript_to_md: PDFs in source-material/ become Markdown beside the source, once, with no institution name.

Identical in the four practice repositories apart from the two paths below. Terms and documents here are invented.
"""

import hashlib
import importlib.util
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / "tools/py"
sys.path.insert(0, str(FOLDER))

from transcript_to_md import (  # noqa: E402
    REDACTION,
    build_pattern,
    convert_tree,
    drop_footer,
    drop_numbered_footers,
    find_denylist,
    is_decoration,
    main,
    page_paragraphs,
    redact,
    reflow,
    render_markdown,
    safe_output_path,
    strip_header,
    title_from_stem,
)

# The same value in all four practice repositories. Update it only when the shared file changes in all of them.
SHARED_SHA256 = "17ce7fa330b7ffc9591b4a04bfff14cf8bbb9d69b982546bd53527fc3d0e89b2"

BULLETS = "● ● ● ● ●"
SPACED_TITLE = "N A T U R A L   L A N G U A G E"
TERMS = ["Some Institute"]


def test_is_decoration_true_for_single_character_tokens():
    assert is_decoration(SPACED_TITLE)
    assert is_decoration(BULLETS)


@pytest.mark.parametrize("line", ["Natural language", "a b c", "I am a b c d", ""])
def test_is_decoration_false_for_ordinary_text(line):
    assert not is_decoration(line)


def test_strip_header_removes_everything_through_the_transcript_label():
    lines = [SPACED_TITLE, "", "Tokenisation", BULLETS, "Video Transcript", "", "Welcome back."]
    assert strip_header(lines) == ["Welcome back."]


def test_strip_header_without_label_removes_only_decoration():
    assert strip_header([BULLETS, "Welcome back."]) == ["Welcome back."]


def test_strip_header_keeps_decoration_shaped_line_after_the_eighth_line():
    body = [f"line {n}" for n in range(8)] + [BULLETS]
    assert strip_header(body) == body


def test_drop_footer_removes_only_the_last_nonblank_footer_line():
    assert drop_footer(["text", "", "Some Institute Digital   |   1", ""]) == ["text"]


def test_drop_footer_keeps_a_footer_shaped_line_in_the_middle():
    lines = ["text", "Some Institute Digital   |   1", "more text"]
    assert drop_footer(lines) == lines


def test_drop_footer_keeps_a_last_line_without_a_bar():
    assert drop_footer(["text", "Some Institute Digital"]) == ["text", "Some Institute Digital"]


def test_drop_footer_finds_the_footer_above_a_trailing_watermark():
    """Some decks print a watermark word after the footer; the footer is still removed (review 2026-10-06)."""
    lines = ["text", "", "Some Institute Digital   |   2", "CONFIDENTIAL", ""]
    assert drop_footer(lines) == ["text", "", "CONFIDENTIAL"]


def test_drop_footer_looks_past_only_a_watermark_shaped_line():
    lines = ["text", "Some Institute Digital   |   1", "More text"]
    assert drop_footer(lines) == lines


# Review 2026-10-06, G6: in real lecture PDFs pdfminer sometimes places the footer mid-page (5 of 89 footers in
# 52 PDFs); every footer stood on its own and carried its page's number.
def test_drop_numbered_footers_removes_a_standalone_footer_with_the_page_number_anywhere():
    lines = ["text", "", "Some Institute Digital   |   3", "", "more text"]
    assert drop_numbered_footers(lines, page_number=3) == ["text", "", "", "more text"]


def test_drop_numbered_footers_keeps_a_footer_shaped_line_with_another_number():
    lines = ["text", "", "Table total   |   7", "", "more text"]
    assert drop_numbered_footers(lines, page_number=3) == lines


def test_drop_numbered_footers_keeps_a_matching_line_inside_a_paragraph():
    lines = ["text", "Some Institute Digital   |   3", "more text"]
    assert drop_numbered_footers(lines, page_number=3) == lines


def test_drop_numbered_footers_keeps_a_long_line():
    line = "A long sentence that only happens to end with a bar and the page number, " * 2 + "|   3"
    assert drop_numbered_footers(["", line, ""], page_number=3) == ["", line, ""]


def test_page_paragraphs_drops_a_mid_page_footer_when_the_page_number_is_known():
    page = "Body one\n\nSome Institute Digital   |   4\n\nBody two\n"
    assert page_paragraphs(page, first_page=False, page_number=4) == ["Body one", "Body two"]
    assert page_paragraphs(page, first_page=False) == ["Body one", "Some Institute Digital   |   4", "Body two"]


def test_redact_replaces_every_match_with_a_neutral_marker():
    text = "Welcome to Some Institute. SOME-INSTITUTE again.\n"
    redacted = redact(text, build_pattern(TERMS))
    assert "Some Institute" not in redacted and "SOME-INSTITUTE" not in redacted
    assert redacted.count(REDACTION) == 2
    assert not build_pattern(TERMS).search(redacted)


def test_reflow_joins_wrapped_lines_and_splits_on_blank_lines():
    assert reflow(["one two", "three", "", "four-", "five"]) == ["one two three", "four-five"]


def test_page_paragraphs_first_page_strips_header_and_footer():
    page = (
        f"{SPACED_TITLE}\n\nTokenisation\n{BULLETS}\nVideo Transcript\n\n"
        "Welcome back.\nSecond line.\n\nNext para.\n\nSome Institute Digital   |   1\n"
    )
    assert page_paragraphs(page, first_page=True) == ["Welcome back. Second line.", "Next para."]


def test_page_paragraphs_later_page_strips_only_the_footer():
    page = f"{BULLETS}\nBody one\nbody two\n\nSome Institute Digital   |   2\n"
    assert page_paragraphs(page, first_page=False) == [BULLETS + " Body one body two"]


@pytest.mark.parametrize(
    ("stem", "title"),
    [
        ("02 - Tokenisation", "Tokenisation"),
        ("10 - NER in Practice (Flair)", "NER in Practice (Flair)"),
        ("What is BoW-", "What is BoW-"),
    ],
)
def test_title_from_stem(stem, title):
    assert title_from_stem(stem) == title


def test_render_markdown_layout():
    text = render_markdown("Tokenisation", "02 - Tokenisation.pdf", ["First.", "Second."])
    assert text.startswith("# Tokenisation\n\nSource file: 02 - Tokenisation.pdf\n\n")
    assert "First.\n\nSecond.\n" in text
    assert text.endswith("Second.\n") and not text.endswith("\n\n")
    assert "\r" not in text


def test_render_markdown_keeps_curly_quotes_and_dashes():
    text = render_markdown("T", "t.pdf", ["It’s a — test."])
    assert "It’s a — test." in text


def test_render_markdown_rejects_the_replacement_character():
    with pytest.raises(ValueError):
        render_markdown("T", "t.pdf", ["broken " + chr(0xFFFD) + " text"])


def test_safe_output_path_is_the_md_beside_the_pdf(tmp_path):
    pdf = tmp_path / "week1" / "01-notes" / "01 - Intro.pdf"
    assert safe_output_path(pdf, tmp_path) == pdf.with_suffix(".md")


def test_safe_output_path_refuses_a_pdf_outside_the_root(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    with pytest.raises(ValueError):
        safe_output_path(tmp_path / "other" / "x.pdf", root)


def test_safe_output_path_refuses_dot_dot_escapes(tmp_path):
    root = tmp_path / "root"
    (root / "sub").mkdir(parents=True)
    with pytest.raises(ValueError):
        safe_output_path(root / "sub" / ".." / ".." / "x.pdf", root)


# ---- extraction, tree walk, safety net and CLI (these build real PDFs and need pdfminer.six) ----

needs_pdfminer = pytest.mark.skipif(importlib.util.find_spec("pdfminer") is None, reason="pdfminer.six not installed")
FOOTER_1 = "Some Institute Digital   |   1"
FOOTER_2 = "Some Institute Digital   |   2"


def _escape(text: str) -> str:
    slash = chr(92)  # PDF string escapes: a backslash before a backslash or a parenthesis
    return "".join(slash + ch if ch in (slash, "(", ")") else ch for ch in text)


def make_pdf(path: Path, pages: list[list[tuple[int, str]]]) -> Path:
    """Write a minimal valid PDF: one Helvetica line per (y, text) pair; a page with no pairs has no text."""
    page_ids = [4 + 2 * number for number in range(len(pages))]
    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for page_id, lines in zip(page_ids, pages, strict=True):
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {page_id + 1} 0 R "
            "/Resources << /Font << /F1 3 0 R >> >> >>".encode()
        )
        stream = "".join(f"BT /F1 11 Tf 1 0 0 1 72 {y} Tm ({_escape(text)}) Tj ET\n" for y, text in lines).encode("latin-1")
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"endstream")
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref_at = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode() + b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_at}\n%%EOF\n".encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(out))
    return path


def lecture_pdf(path: Path, last_line: str = FOOTER_1) -> Path:
    """Two pages: a decorated header, two paragraphs (the first hard-wrapped) and a footer; page two has one."""
    first = [
        (780, "N A T U R A L   N L P"),
        (760, "Tokenisation"),
        (740, "* * * * *"),
        (720, "Video Transcript"),
        (660, "Welcome back learners. Today we look"),
        (647, "at tokenisation in detail."),
        (590, "Second paragraph starts here."),
        (60, last_line),
    ]
    second = [(700, "Third paragraph on page two."), (60, FOOTER_2)]
    return make_pdf(path, [first, second])


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A repository with a source folder, and a separate empty home so a real denylist cannot leak into a test."""
    (tmp_path / "repo" / "source-material").mkdir(parents=True)
    (tmp_path / "home").mkdir()
    return tmp_path / "repo"


def run(repo: Path, *arguments: str) -> int:
    return main(list(arguments), repo_root=repo, home=repo.parent / "home")


def add_denylist(folder: Path, text: str = "Some Institute\n") -> Path:
    path = folder / ".ai-private" / "institution-terms.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@needs_pdfminer
def test_converts_beside_the_pdf_and_leaves_the_pdf_untouched(tmp_path):
    pdf = lecture_pdf(tmp_path / "week1" / "02 - Tokenisation.pdf")
    before = sha256(pdf)
    report = convert_tree(tmp_path, dry_run=False, pattern=build_pattern(TERMS))
    markdown = pdf.with_suffix(".md").read_text(encoding="utf-8")
    assert report.converted == ["week1/02 - Tokenisation.pdf"]
    assert not report.failed and not report.flagged
    assert markdown.startswith("# Tokenisation\n\nSource file: 02 - Tokenisation.pdf\n\n")
    assert "Welcome back learners. Today we look at tokenisation in detail." in markdown
    assert "Third paragraph on page two." in markdown
    assert "Some Institute" not in markdown and "Video Transcript" not in markdown
    assert sha256(pdf) == before


@needs_pdfminer
def test_an_existing_markdown_file_is_never_overwritten(tmp_path):
    """Even when the PDF is newer: the .md may hold hand corrections."""
    pdf = lecture_pdf(tmp_path / "a.pdf")
    markdown = tmp_path / "a.md"
    markdown.write_text("my corrected copy", encoding="utf-8")
    os.utime(markdown, (1, 1))
    report = convert_tree(tmp_path, dry_run=False, pattern=None)
    assert report.skipped == ["a.pdf"] and not report.converted
    assert markdown.read_text(encoding="utf-8") == "my corrected copy"
    assert pdf.is_file()


@needs_pdfminer
def test_a_leftover_name_is_redacted_before_writing(tmp_path):
    make_pdf(tmp_path / "x.pdf", [[(700, "Body text."), (60, "Some Institute Digital")]])
    report = convert_tree(tmp_path, dry_run=False, pattern=build_pattern(TERMS))
    markdown = (tmp_path / "x.md").read_text(encoding="utf-8")
    assert "Some Institute" not in markdown and REDACTION in markdown and "Body text." in markdown
    assert report.redacted == ["x.pdf:7"] and report.converted == ["x.pdf"] and not report.flagged


@needs_pdfminer
def test_footers_are_dropped_above_a_watermark_and_mid_page(tmp_path):
    first = [(700, "Body text."), (60, FOOTER_1), (40, "CONFIDENTIAL")]
    second = [(700, "Upper paragraph."), (400, FOOTER_2), (100, "Lower paragraph.")]
    make_pdf(tmp_path / "m.pdf", [first, second])
    report = convert_tree(tmp_path, dry_run=False, pattern=build_pattern(TERMS))
    markdown = (tmp_path / "m.md").read_text(encoding="utf-8")
    assert report.converted == ["m.pdf"] and not report.redacted
    assert "Lower paragraph." in markdown and REDACTION not in markdown


@needs_pdfminer
def test_bad_pdfs_are_reported_and_the_rest_still_convert(tmp_path):
    make_pdf(tmp_path / "a-empty.pdf", [[]])
    (tmp_path / "b-corrupt.pdf").write_bytes(b"not a pdf")
    lecture_pdf(tmp_path / "c-good.PDF")
    report = convert_tree(tmp_path, dry_run=False, pattern=None)
    assert report.failed == ["a-empty.pdf", "b-corrupt.pdf"] and report.converted == ["c-good.PDF"]
    assert not (tmp_path / "a-empty.md").exists()


@needs_pdfminer
def test_the_name_is_never_printed_even_from_a_file_name(repo, capsys):
    add_denylist(repo.parent / "home")
    make_pdf(repo / "source-material" / "Some Institute notes.pdf", [[(700, "Body text at Some Institute.")]])
    assert run(repo) == 0
    output = capsys.readouterr()
    assert "Some Institute" not in output.out + output.err
    assert "1 converted" in output.out and REDACTION in output.out
    assert "Some Institute" not in (repo / "source-material" / "Some Institute notes.md").read_text(encoding="utf-8")


@needs_pdfminer
def test_one_pdf_can_be_chosen(repo):
    add_denylist(repo)
    chosen = lecture_pdf(repo / "source-material" / "a.pdf")
    lecture_pdf(repo / "source-material" / "b.pdf")
    assert run(repo, str(chosen)) == 0
    assert chosen.with_suffix(".md").is_file() and not (repo / "source-material" / "b.md").exists()


@needs_pdfminer
def test_dry_run_writes_nothing(repo, capsys):
    add_denylist(repo)
    lecture_pdf(repo / "source-material" / "a.pdf")
    assert run(repo, "--dry-run") == 0
    assert "would convert a.pdf" in capsys.readouterr().out
    assert not (repo / "source-material" / "a.md").exists()


def test_without_a_usable_denylist_nothing_is_converted(repo, capsys):
    lecture_pdf(repo / "source-material" / "a.pdf")
    assert run(repo) == 1
    assert run(repo, "--denylist", str(repo / "missing.txt")) == 1
    add_denylist(repo, "# only a comment\n")
    assert run(repo) == 1
    assert "denylist" in capsys.readouterr().out
    assert not (repo / "source-material" / "a.md").exists()


@needs_pdfminer
def test_no_denylist_converts_and_asks_for_a_check_by_hand(repo, capsys):
    lecture_pdf(repo / "source-material" / "a.pdf")
    assert run(repo, "--no-denylist") == 0
    assert "by hand" in capsys.readouterr().out
    assert (repo / "source-material" / "a.md").is_file()


def test_paths_outside_the_source_folder_are_refused(repo):
    add_denylist(repo)
    outside = lecture_pdf(repo / "docs" / "a.pdf")
    for path in (outside, outside.parent, repo, repo / "source-material" / ".." / "docs", repo / "missing"):
        assert run(repo, str(path)) == 1
    assert not outside.with_suffix(".md").exists()


def test_the_repository_denylist_wins_over_the_home_one(repo):
    home = repo.parent / "home"
    assert find_denylist(repo, home) is None
    user = add_denylist(home)
    assert find_denylist(repo, home) == user
    assert find_denylist(repo, home) != add_denylist(repo) == find_denylist(repo, home)


def test_the_shared_converter_is_unchanged() -> None:
    text = (FOLDER / "transcript_to_md.py").read_text(encoding="utf-8")
    assert hashlib.sha256(text.encode()).hexdigest() == SHARED_SHA256, "change the shared converter in all four repositories"
