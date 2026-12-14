#!/usr/bin/env python3
"""步驟 3：抽出每份文件的身分資訊，不讀全文。

用法：python3 extract_meta.py <資料夾> [--max-headings N] [--json] [--out 檔案]

每份 md、txt、rst 檔輸出：
  - frontmatter 的 name、description（如果有）
  - 前 N 個 # 和 ## 標題（預設 8 個）
  - 第一段內文（最多 200 字）
  - 字數
docx 會在有安裝 python-docx 時讀標題樣式；pdf 會在有 pdftotext 時讀第一頁。
抽不到的格式只列檔名，並標記「需人工判斷」。
"""
import json
import os
import re
import shutil
import subprocess
import sys

TEXT_EXT = {".md", ".markdown", ".txt", ".rst", ".adoc"}
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "dist", "build"}
CJK = re.compile(r"[㐀-鿿]")
WORD = re.compile(r"[A-Za-z0-9_]+")
FM = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.S)


def count_words(text: str) -> int:
    return len(WORD.findall(text)) + len(CJK.findall(text))


def clip(s: str, n: int = 200) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def frontmatter(text: str) -> tuple[dict, str]:
    m = FM.match(text)
    if not m:
        return {}, text
    meta = {}
    lines = m.group(1).splitlines()
    i = 0
    while i < len(lines):
        km = re.match(r"^(name|description|title|summary):\s*(.*)$", lines[i])
        if km:
            key, val = km.group(1), km.group(2).strip()
            if val in (">", ">-", "|", "|-", ""):
                # 多行值：收集後續縮排行
                buf = []
                i += 1
                while i < len(lines) and (lines[i].startswith(" ") or not lines[i].strip()):
                    buf.append(lines[i].strip())
                    i += 1
                val = " ".join(b for b in buf if b)
                meta[key] = clip(val.strip("\"'"), 300)
                continue
            meta[key] = clip(val.strip("\"'"), 300)
        i += 1
    return meta, text[m.end():]


def parse_text(text: str, max_h: int) -> dict:
    meta, body = frontmatter(text)
    headings, first_para, in_code = [], "", False
    para_buf = []
    for line in body.splitlines():
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        hm = re.match(r"^(#{1,2})\s+(.*)", line)
        if hm:
            if len(headings) < max_h:
                headings.append(("  " if len(hm.group(1)) == 2 else "") + hm.group(2).strip())
            if para_buf and not first_para:
                first_para = " ".join(para_buf)
            continue
        if not first_para:
            if line.strip() and not line.lstrip().startswith(("|", "<", "![", "---")):
                para_buf.append(line.strip())
            elif para_buf:
                first_para = " ".join(para_buf)
    if not first_para and para_buf:
        first_para = " ".join(para_buf)
    return {
        "meta": meta,
        "headings": headings,
        "first_paragraph": clip(first_para),
        "words": count_words(text),
    }


def parse_docx(path: str, max_h: int) -> dict | None:
    try:
        import docx  # type: ignore
    except ImportError:
        return None
    d = docx.Document(path)
    headings, first_para, words = [], "", 0
    for p in d.paragraphs:
        words += count_words(p.text)
        style = (p.style.name or "").lower() if p.style is not None else ""
        if style.startswith(("heading 1", "heading 2", "title")) and p.text.strip():
            if len(headings) < max_h:
                headings.append(("  " if "2" in style else "") + p.text.strip())
        elif not first_para and p.text.strip():
            first_para = p.text
    return {"meta": {}, "headings": headings, "first_paragraph": clip(first_para), "words": words}


def parse_pdf(path: str, max_h: int) -> dict | None:
    if not shutil.which("pdftotext"):
        return None
    try:
        out = subprocess.run(
            ["pdftotext", "-l", "1", "-layout", path, "-"],
            capture_output=True, text=True, timeout=30,
        ).stdout
    except (subprocess.SubprocessError, OSError):
        return None
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    return {
        "meta": {},
        "headings": lines[:3],
        "first_paragraph": clip(" ".join(lines[3:10])),
        "words": None,
        "note": "只讀第一頁",
    }


def main() -> None:
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    root = os.path.abspath(args[0])
    max_h = int(args[args.index("--max-headings") + 1]) if "--max-headings" in args else 8
    as_json = "--json" in args
    out_path = args[args.index("--out") + 1] if "--out" in args else None

    records = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fn in sorted(filenames):
            path = os.path.join(dirpath, fn)
            rel = os.path.relpath(path, root)
            ext = os.path.splitext(fn)[1].lower()
            info = None
            if ext in TEXT_EXT:
                with open(path, encoding="utf-8", errors="replace") as f:
                    info = parse_text(f.read(), max_h)
            elif ext == ".docx":
                info = parse_docx(path, max_h)
            elif ext == ".pdf":
                info = parse_pdf(path, max_h)
            else:
                continue  # 程式碼、圖片等不在摘要範圍
            if info is None:
                info = {"meta": {}, "headings": [], "first_paragraph": "", "words": None,
                        "note": "需人工判斷（缺少解析工具）"}
            info["path"] = rel
            records.append(info)

    if as_json:
        text = json.dumps(records, ensure_ascii=False, indent=2)
    else:
        parts = []
        for r in records:
            head = f"## {r['path']}"
            if r.get("words") is not None:
                head += f"（{r['words']:,} 字）"
            if r.get("note"):
                head += f"〔{r['note']}〕"
            lines = [head]
            for k in ("name", "title", "description", "summary"):
                if r["meta"].get(k):
                    lines.append(f"- {k}: {r['meta'][k]}")
            if r["headings"]:
                lines.append("- 標題: " + " / ".join(h.strip() for h in r["headings"]))
            if r["first_paragraph"]:
                lines.append(f"- 首段: {r['first_paragraph']}")
            parts.append("\n".join(lines))
        text = f"# 文件身分清單（{len(records)} 份）\n\n" + "\n\n".join(parts) + "\n"

    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"已寫入 {out_path}（{len(records)} 份）")
    else:
        print(text)


if __name__ == "__main__":
    main()
