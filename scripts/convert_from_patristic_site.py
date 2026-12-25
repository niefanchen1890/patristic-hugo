#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Convert patristic-site JSON corpus into Hugo Book Markdown files (1 chapter = 1 .md)."""

import json
import os
import pathlib
import re
import shutil
import sys
from collections import defaultdict

SRC_ROOT = pathlib.Path("/Users/anthonylim/gemini/patristic-site/data")
OUT_ROOT = pathlib.Path("/Users/anthonylim/gemini/patristic-hugo")
CONTENT_DIR = OUT_ROOT / "content"
DOCS_DIR = CONTENT_DIR / "docs"
STATIC_DATA_DIR = OUT_ROOT / "static" / "data"
DATA_DIR = OUT_ROOT / "data"

PERIODS = [
    ("apostolic", "使徒教父", "1–2 世紀初教父書信與教會訓誨，連結使徒時代與早期教會生活。", 10),
    ("apologists", "護教士時期", "2 世紀護教士面向外邦與異端之信仰辯護。", 20),
    ("ante-nicene", "尼西亞前教父", "3 世紀至 325 年尼西亞大公會議前之早期神學探索。", 30),
    ("nicene-and-post", "尼西亞及之後教父", "4–8 世紀黃金時期之教義、解經、靈修與講道經典。", 40),
    ("medieval", "中世紀", "中世紀神學綜合、經院哲學與靈修傳統。", 50),
    ("selections", "歷代選讀", "安立甘與跨時代教父誦讀選粹。", 60),
]
PERIOD_MAP = {label: slug for slug, label, _, _ in PERIODS}
PERIOD_WEIGHT = {label: weight for _, label, _, weight in PERIODS}


def yaml_str(value: str) -> str:
    """Safely encode a string as a double-quoted YAML scalar."""
    return json.dumps(str(value or ""), ensure_ascii=False)


def normalize_markdown(text: str) -> str:
    """Fix minor OCR / Markdown issues so Hugo Goldmark renders cleanly."""
    if not text:
        return ""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # Fix glued ATX headings like "###《福音》精神" -> "### 《福音》精神"
    text = re.sub(r"(?m)^(#{1,6})([^\s#])", r"\1 \2", text)
    # Escape stray OCR angle-bracket blocks like "<ID..." that aren't valid safe HTML tags
    allowed_tags = {"sup", "sub", "br", "em", "strong", "b", "i", "u", "code"}

    def _escape_bad_tag(match: re.Match) -> str:
        tag = match.group(1).lower().lstrip("/")
        if tag in allowed_tags:
            return match.group(0)
        return "&lt;" + match.group(0)[1:]

    text = re.sub(r"<(/?[a-zA-Z][a-zA-Z0-9]*)(?=[\s>/]|$)", _escape_bad_tag, text)
    # Also guard stray "<ID" immediately followed by non-ASCII text
    text = re.sub(r"<ID(?=[^\x00-\x7F])", "&lt;ID", text)
    return text.strip()


def format_chars(n: int) -> str:
    if n >= 10000:
        return f"{n / 10000:.1f} 萬字"
    return f"{n:,} 字"


def clean_dir(path: pathlib.Path):
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)


def write_front_matter(fields: list[tuple[str, object]], body: str = "") -> str:
    lines = ["---"]
    for key, val in fields:
        if isinstance(val, bool):
            lines.append(f"{key}: {'true' if val else 'false'}")
        elif isinstance(val, int):
            lines.append(f"{key}: {val}")
        elif isinstance(val, list):
            encoded = ", ".join(yaml_str(x) for x in val)
            lines.append(f"{key}: [{encoded}]")
        else:
            lines.append(f"{key}: {yaml_str(val)}")
    lines.append("---")
    if body:
        lines.append("")
        lines.append(body.rstrip())
    lines.append("")
    return "\n".join(lines)


def main():
    catalog_data = json.loads((SRC_ROOT / "catalog.json").read_text(encoding="utf-8"))
    books_meta = catalog_data["books"]
    daily_quotes_raw = json.loads((SRC_ROOT / "daily_quotes.json").read_text(encoding="utf-8"))["quotes"]
    changelog_raw = json.loads((SRC_ROOT / "changelog.json").read_text(encoding="utf-8"))

    # Rebuild generated content dirs cleanly (never touches patristic-site!)
    for sub in [DOCS_DIR, CONTENT_DIR / "daily-quotes", CONTENT_DIR / "changelog", CONTENT_DIR / "search"]:
        clean_dir(sub)
    STATIC_DATA_DIR.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    # Track URL maps for quotes & changelog
    book_url_map: dict[str, str] = {}
    book_title_to_id: dict[str, str] = {}
    chapter_url_map: dict[tuple[str, int], str] = {}
    period_books: dict[str, list[dict]] = defaultdict(list)

    total_chapters = 0
    total_chars = 0
    total_md_files = 0
    books_summary = []

    for book_order, meta in enumerate(books_meta, start=1):
        book_id = meta["id"]
        book_json_path = SRC_ROOT / "books" / f"{book_id}.json"
        if not book_json_path.exists():
            print(f"[WARN] Missing {book_json_path}", file=sys.stderr)
            continue
        book = json.loads(book_json_path.read_text(encoding="utf-8"))
        title = book["title"]
        author = book.get("author", "")
        period_label = book.get("period", "歷代選讀")
        language = book.get("language", "")
        era = book.get("era", "")
        char_count = int(book.get("charCount", 0))
        chapters = book.get("chapters", [])

        period_slug = PERIOD_MAP.get(period_label, "selections")
        book_rel_url = f"/docs/{period_slug}/{book_id}/"
        book_url_map[book_id] = book_rel_url
        book_title_to_id[title] = book_id
        # Strip surrounding 《》 for looser quote work-title matching
        stripped_title = title.strip("《》")
        book_title_to_id[stripped_title] = book_id

        book_dir = DOCS_DIR / period_slug / book_id
        book_dir.mkdir(parents=True, exist_ok=True)

        # Group chapters sequentially (preserving exact original order)
        segments: list[tuple[str | None, list[dict]]] = []
        for ch in chapters:
            grp = ch.get("group") or None
            if not segments or segments[-1][0] != grp:
                segments.append((grp, [ch]))
            else:
                segments[-1][1].append(ch)

        has_groups = any(grp is not None for grp, _ in segments)
        group_counter = 0
        toc_lines = []
        first_chapter_url = ""
        seq_chap_urls: list[tuple[str, str, str]] = []  # (title, url, group)

        # Precompute flat chapter metadata for intra-book prev/next links
        chapter_records = []
        for grp, seg_chaps in segments:
            if grp is not None:
                group_counter += 1
                grp_slug = f"g{group_counter:02d}"
                grp_dir = book_dir / grp_slug
                grp_dir.mkdir(parents=True, exist_ok=True)
                grp_url = f"{book_rel_url}{grp_slug}/"
            else:
                grp_slug = None
                grp_dir = book_dir
                grp_url = book_rel_url

            grp_chap_records = []
            for ch in seg_chaps:
                ch_idx = int(ch.get("index", 0))
                ch_num = ch_idx + 1
                ch_title = (ch.get("title") or f"第 {ch_num} 章").strip()
                filename = f"chapter-{ch_num:03d}.md"
                ch_url = f"{grp_url}chapter-{ch_num:03d}/"
                rec = {
                    "index": ch_idx,
                    "num": ch_num,
                    "title": ch_title,
                    "group": grp,
                    "grp_slug": grp_slug,
                    "grp_dir": grp_dir,
                    "grp_url": grp_url,
                    "filename": filename,
                    "url": ch_url,
                    "content": ch.get("content", ""),
                }
                chapter_records.append(rec)
                grp_chap_records.append(rec)
                chapter_url_map[(book_id, ch_idx)] = ch_url

            if grp is not None:
                # Write group _index.md listing chapters in this volume/section
                grp_toc = [f"- [{r['title']}]({r['url']})" for r in grp_chap_records]
                grp_body = f"# {grp}\n\n" + "\n".join(grp_toc)
                grp_fm = [
                    ("title", grp),
                    ("weight", group_counter * 10),
                    ("bookCollapseSection", True),
                    ("bookId", book_id),
                    ("bookTitle", title),
                    ("period", period_label),
                    ("author", author),
                    ("language", language),
                    ("era", era),
                    ("isGroupIndex", True),
                    ("pagefind_index", False),
                    ("BookToC", False),
                ]
                (grp_dir / "_index.md").write_text(write_front_matter(grp_fm, grp_body), encoding="utf-8")
                total_md_files += 1

        # Now write each chapter as its own standalone Markdown file with prev/next refs
        for pos, rec in enumerate(chapter_records):
            if pos == 0:
                first_chapter_url = rec["url"]
            prev_rec = chapter_records[pos - 1] if pos > 0 else None
            next_rec = chapter_records[pos + 1] if pos < len(chapter_records) - 1 else None

            display_heading = f"# {rec['title']}"
            if rec["group"]:
                body_header = f'<p class="chapter-group-kicker">{title} · {rec["group"]}</p>\n\n{display_heading}'
            else:
                body_header = f'<p class="chapter-group-kicker">{title}</p>\n\n{display_heading}'

            md_body = normalize_markdown(rec["content"])
            full_body = f"{body_header}\n\n{md_body}" if md_body else body_header

            ch_fm = [
                ("title", rec["title"]),
                ("weight", rec["num"]),
                ("bookId", book_id),
                ("bookTitle", title),
                ("bookUrl", book_rel_url),
                ("chapterIndex", rec["index"]),
                ("chapterCount", len(chapter_records)),
                ("author", author),
                ("period", period_label),
                ("language", language),
                ("era", era),
                ("group", rec["group"] or ""),
                ("prevUrl", prev_rec["url"] if prev_rec else ""),
                ("prevTitle", prev_rec["title"] if prev_rec else ""),
                ("nextUrl", next_rec["url"] if next_rec else ""),
                ("nextTitle", next_rec["title"] if next_rec else ""),
                ("pagefind_index", True),
                ("BookToC", True),
            ]
            (rec["grp_dir"] / rec["filename"]).write_text(
                write_front_matter(ch_fm, full_body),
                encoding="utf-8",
            )
            total_chapters += 1
            total_md_files += 1

        # Write book _index.md (TOC of entire book)
        cur_grp = object()
        toc_parts = []
        for rec in chapter_records:
            if has_groups and rec["group"] != cur_grp:
                cur_grp = rec["group"]
                if cur_grp:
                    toc_parts.append(f"\n### [{cur_grp}]({rec['grp_url']})\n")
            toc_parts.append(f"- [{rec['title']}]({rec['url']})")

        meta_badges = " · ".join(x for x in [author, era, language, f"{len(chapter_records)} 章", format_chars(char_count)] if x)
        start_btn = f'<p class="book-start-actions"><a class="btn-primary-link" href="{first_chapter_url}">開始閱讀第一章 →</a></p>' if first_chapter_url else ""
        book_body = (
            f"# {title}\n\n"
            f'<p class="book-meta-line">{meta_badges}</p>\n\n'
            f"{start_btn}\n\n"
            f"## 全書目錄\n\n"
            + "\n".join(toc_parts)
        )
        book_fm = [
            ("title", title),
            ("weight", book_order * 10),
            ("bookCollapseSection", True),
            ("bookId", book_id),
            ("bookTitle", title),
            ("bookUrl", book_rel_url),
            ("author", author),
            ("period", period_label),
            ("language", language),
            ("era", era),
            ("chapterCount", len(chapter_records)),
            ("charCount", char_count),
            ("isBookIndex", True),
            ("pagefind_index", False),
            ("BookToC", True),
        ]
        (book_dir / "_index.md").write_text(write_front_matter(book_fm, book_body), encoding="utf-8")
        total_md_files += 1
        total_chars += char_count

        summary_entry = {
            "id": book_id,
            "title": title,
            "author": author,
            "period": period_label,
            "periodSlug": period_slug,
            "language": language,
            "era": era,
            "chapterCount": len(chapter_records),
            "charCount": char_count,
            "charLabel": format_chars(char_count),
            "url": book_rel_url,
            "firstChapterUrl": first_chapter_url,
            "hasGroups": has_groups,
        }
        books_summary.append(summary_entry)
        period_books[period_slug].append(summary_entry)

    # Write 6 period _index.md files
    for slug, label, desc, weight in PERIODS:
        pdir = DOCS_DIR / slug
        pdir.mkdir(parents=True, exist_ok=True)
        items = period_books.get(slug, [])
        p_chaps = sum(x["chapterCount"] for x in items)
        p_chars = sum(x["charCount"] for x in items)
        rows = [
            f"| [{x['title']}]({x['url']}) | {x['author']} | {x['era']} | {x['language']} | {x['chapterCount']} 章 | {x['charLabel']} |"
            for x in items
        ]
        body = (
            f"# {label}\n\n"
            f"{desc}\n\n"
            f'<p class="period-stats-line">共 <strong>{len(items)}</strong> 部典籍 · <strong>{p_chaps:,}</strong> 章 · <strong>{format_chars(p_chars)}</strong></p>\n\n'
            f"| 書名 | 作者 / 譯者 | 年代 | 傳統 | 章節 | 字數 |\n"
            f"| --- | --- | --- | --- | ---: | ---: |\n"
            + "\n".join(rows)
        )
        fm = [
            ("title", label),
            ("weight", weight),
            ("bookCollapseSection", True),
            ("period", label),
            ("periodSlug", slug),
            ("description", desc),
            ("isPeriodIndex", True),
            ("pagefind_index", False),
            ("BookToC", False),
        ]
        (pdir / "_index.md").write_text(write_front_matter(fm, body), encoding="utf-8")
        total_md_files += 1

    # Write content/docs/_index.md (full 115-book catalog with interactive filter)
    docs_fm = [
        ("title", "典籍總覽"),
        ("weight", 1),
        ("layout", "catalog"),
        ("pagefind_index", False),
        ("BookToC", False),
    ]
    (DOCS_DIR / "_index.md").write_text(
        write_front_matter(docs_fm, "收錄全部教父與中世紀神學典籍，可依時期、傳統與關鍵字快速篩選。"),
        encoding="utf-8",
    )

    # Map daily_quotes.json with resolved Hugo URLs
    quotes_out = []
    matched_quotes = 0
    for q in daily_quotes_raw:
        bid = q.get("bookId")
        cidx = q.get("chapterIdx")
        url = ""
        if bid and cidx is not None and (bid, int(cidx)) in chapter_url_map:
            url = chapter_url_map[(bid, int(cidx))]
            matched_quotes += 1
        elif bid and bid in book_url_map:
            url = book_url_map[bid]
            matched_quotes += 1
        else:
            work_clean = (q.get("work") or "").strip("《》")
            for k, v in book_title_to_id.items():
                if work_clean and (work_clean == k or work_clean in k or k in work_clean):
                    url = book_url_map[v]
                    matched_quotes += 1
                    break
        quotes_out.append({
            "quote": q.get("quote", ""),
            "author": q.get("author", ""),
            "work": q.get("work", ""),
            "bookId": bid or "",
            "chapterIdx": cidx if cidx is not None else -1,
            "url": url,
        })

    (STATIC_DATA_DIR / "daily_quotes.json").write_text(
        json.dumps({"quotes": quotes_out}, ensure_ascii=False),
        encoding="utf-8",
    )

    # Write daily-quotes page
    dq_fm = [
        ("title", "每日教言"),
        ("layout", "quotes"),
        ("bookHidden", True),
        ("pagefind_index", False),
        ("BookToC", False),
    ]
    (CONTENT_DIR / "daily-quotes" / "_index.md").write_text(
        write_front_matter(dq_fm, f"彙整全站 {len(quotes_out)} 則教父與中世紀神學摘句，支援隨機切換、作者篩選與一鍵跳轉出處章節。"),
        encoding="utf-8",
    )

    # Write changelog page
    cl_entries = changelog_raw.get("entries", [])
    cl_blocks = [
        f"# 更新紀錄\n\n<p class=\"book-meta-line\">共 {len(cl_entries)} 筆紀錄 · 來源更新時間：{changelog_raw.get('generatedAt', '')}</p>\n"
    ]
    for e in cl_entries:
        badge = "新增典籍" if e.get("type") == "books" else "校對與維護"
        cl_blocks.append(f"## {e.get('title', '')}")
        cl_blocks.append(f'<p class="changelog-meta"><span class="badge-tag">{badge}</span> · {e.get("date", "")} · {e.get("stats", "")}</p>')
        if e.get("summary"):
            cl_blocks.append(f"\n{e['summary']}\n")
        books_refs = e.get("books") or []
        if books_refs:
            links = []
            for br in books_refs:
                bid = br.get("id", "")
                btitle = br.get("title", bid)
                if bid in book_url_map:
                    links.append(f"[{btitle}]({book_url_map[bid]})")
                else:
                    links.append(btitle)
            cl_blocks.append("相關典籍：" + "、".join(links) + "\n")

    cl_fm = [
        ("title", "更新紀錄"),
        ("bookHidden", True),
        ("pagefind_index", False),
        ("BookToC", True),
    ]
    (CONTENT_DIR / "changelog" / "_index.md").write_text(
        write_front_matter(cl_fm, "\n".join(cl_blocks)),
        encoding="utf-8",
    )

    # Write search page
    search_fm = [
        ("title", "全文檢索"),
        ("layout", "search"),
        ("bookHidden", True),
        ("pagefind_index", False),
        ("BookToC", False),
    ]
    (CONTENT_DIR / "search" / "_index.md").write_text(
        write_front_matter(search_fm, "使用 Pagefind 分片索引，按需載入全站 115 部典籍、8,893 章的中文全文檢索。"),
        encoding="utf-8",
    )

    # Write homepage _index.md
    home_fm = [
        ("title", "教父文獻藏書閣"),
        ("layout", "home"),
        ("pagefind_index", False),
        ("BookToC", False),
    ]
    (CONTENT_DIR / "_index.md").write_text(write_front_matter(home_fm, ""), encoding="utf-8")

    # Write data/library.json for Hugo templates (homepage, catalog, changelog preview)
    library_data = {
        "stats": {
            "books": len(books_summary),
            "chapters": total_chapters,
            "chars": total_chars,
            "charLabel": format_chars(total_chars),
            "quotes": len(quotes_out),
            "authors": len(set(b["author"] for b in books_summary if b["author"])),
            "changelogCount": len(cl_entries),
        },
        "periods": [
            {
                "slug": slug,
                "label": label,
                "description": desc,
                "url": f"/docs/{slug}/",
                "bookCount": len(period_books.get(slug, [])),
                "chapterCount": sum(x["chapterCount"] for x in period_books.get(slug, [])),
                "charLabel": format_chars(sum(x["charCount"] for x in period_books.get(slug, []))),
            }
            for slug, label, desc, _ in PERIODS
        ],
        "languages": sorted(set(b["language"] for b in books_summary if b["language"])),
        "books": books_summary,
        "recentChangelog": cl_entries[:5],
    }
    (DATA_DIR / "library.json").write_text(json.dumps(library_data, ensure_ascii=False, indent=2), encoding="utf-8")
    (STATIC_DATA_DIR / "catalog.json").write_text(json.dumps({"books": books_summary}, ensure_ascii=False), encoding="utf-8")

    print("=== Conversion Complete ===")
    print(f"Books: {len(books_summary)}")
    print(f"Chapters (1 chapter = 1 .md): {total_chapters}")
    print(f"Total Markdown files written (incl. _index.md): {total_md_files}")
    print(f"Total chars: {total_chars:,} ({format_chars(total_chars)})")
    print(f"Daily quotes: {len(quotes_out)} (matched to book/chapter URL: {matched_quotes})")
    print(f"Changelog entries: {len(cl_entries)}")


if __name__ == "__main__":
    main()
