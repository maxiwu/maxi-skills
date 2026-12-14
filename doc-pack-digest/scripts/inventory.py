#!/usr/bin/env python3
"""步驟 1：盤點文件包，不讀內文。

用法：python3 inventory.py <資料夾> [--json]

輸出：檔案數、總字數、副檔名分布、各資料夾檔案數、候選入口檔。
只計算文字類檔案的字數（md、txt、rst、adoc）；其他格式只計數。
"""
import json
import os
import re
import sys
from collections import Counter

TEXT_EXT = {".md", ".markdown", ".txt", ".rst", ".adoc"}
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "dist", "build"}
ENTRY_PATTERNS = [
    r"^readme", r"^index", r"^overview", r"^guide", r"^getting[-_ ]?started",
    r"^intro", r"^summary", r"^toc", r"^目錄", r"^總覽", r"^說明", r"^00?[-_ .]",
]
CJK = re.compile(r"[㐀-鿿]")
WORD = re.compile(r"[A-Za-z0-9_]+")


def count_words(text: str) -> int:
    """英文以單字計，中日韓文字以字元計。"""
    return len(WORD.findall(text)) + len(CJK.findall(text))


def is_entry(name: str) -> bool:
    low = name.lower()
    return any(re.search(p, low) for p in ENTRY_PATTERNS)


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    root = os.path.abspath(sys.argv[1])
    as_json = "--json" in sys.argv

    files, ext_count, dir_count = [], Counter(), Counter()
    total_words, entries = 0, []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fn in sorted(filenames):
            path = os.path.join(dirpath, fn)
            rel = os.path.relpath(path, root)
            ext = os.path.splitext(fn)[1].lower() or "(無)"
            ext_count[ext] += 1
            top = rel.split(os.sep)[0] if os.sep in rel else "(根目錄)"
            dir_count[top] += 1
            words = 0
            if ext in TEXT_EXT:
                try:
                    with open(path, encoding="utf-8", errors="replace") as f:
                        words = count_words(f.read())
                except OSError:
                    pass
            total_words += words
            files.append({"path": rel, "ext": ext, "words": words})
            if is_entry(fn):
                entries.append(rel)

    # 入口檔依深度排序，越淺越可能是總入口
    entries.sort(key=lambda p: (p.count(os.sep), p))
    result = {
        "root": root,
        "file_count": len(files),
        "text_words": total_words,
        "by_extension": dict(ext_count.most_common()),
        "by_top_folder": dict(dir_count.most_common()),
        "entry_candidates": entries[:30],
        "largest_text_files": sorted(
            (f for f in files if f["words"]), key=lambda f: -f["words"]
        )[:10],
    }
    if as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    print(f"根目錄：{root}")
    print(f"檔案數：{result['file_count']}　文字類總字數：約 {total_words:,}")
    print("\n副檔名分布：")
    for k, v in result["by_extension"].items():
        print(f"  {k}: {v}")
    print("\n各頂層資料夾檔案數：")
    for k, v in result["by_top_folder"].items():
        print(f"  {k}: {v}")
    print("\n候選入口檔（越前面越可能是總入口）：")
    for p in result["entry_candidates"]:
        print(f"  {p}")
    print("\n最長的文字檔（深讀前先評估份量）：")
    for f in result["largest_text_files"]:
        print(f"  {f['words']:>7,}  {f['path']}")


if __name__ == "__main__":
    main()
