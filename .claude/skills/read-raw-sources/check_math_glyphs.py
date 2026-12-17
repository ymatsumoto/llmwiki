#!/usr/bin/env python3
"""pdftotext が黙って壊す数式グリフ（分数・指数・添字）を見つける。

pdftotext は分数 ½ を「21」に、指数 10^5 を「105」にする。どちらも壊れた
ようには見えない数字になるので、2 パス抽出で突き合わせても気づけない。
pdftohtml -xml は glyph ごとの位置と高さを残すので、そこから見つけられる。

    python3 check_math_glyphs.py <pdf> [開始ページ] [終了ページ]

報告された箇所は、Read ツールでそのページを開いて目で確かめる。
"""
import re, subprocess, sys, xml.etree.ElementTree as ET
from collections import Counter

def runs(pdf, first, last):
    # -i は必須。これが無いと pdftohtml は PDF と同じディレクトリ（raw/papers/）に
    # 埋め込み画像を書き出してしまい、raw/ を書き換えないという規約を破る。
    cmd = ["pdftohtml", "-xml", "-stdout", "-i"]
    if first: cmd += ["-f", str(first)]
    if last:  cmd += ["-l", str(last)]
    out = subprocess.run(cmd + [pdf], capture_output=True).stdout
    try:
        root = ET.fromstring(re.sub(rb"&(?!(amp|lt|gt|quot|apos);)", b"&amp;", out))
    except ET.ParseError as e:
        sys.exit(f"XML を読めない: {e}")
    for page in root.iter("page"):
        n = int(page.get("number", 0))
        items = []
        for t in page.iter("text"):
            txt = "".join(t.itertext()).strip()
            if txt:
                items.append((n, int(t.get("top")), int(t.get("left")),
                              int(t.get("height")), txt))
        yield n, items

def main():
    pdf = sys.argv[1]
    first = int(sys.argv[2]) if len(sys.argv) > 2 else None
    last  = int(sys.argv[3]) if len(sys.argv) > 3 else first
    hits = []
    for pageno, items in runs(pdf, first, last):
        if not items: continue
        body = Counter(h for *_, h, _ in items).most_common(1)[0][0]  # 本文の高さ
        # 1. 分数: 同じ left に、小さい字で数字が縦に積まれている
        for i, (p, top, left, h, txt) in enumerate(items):
            if not txt.isdigit() or h >= body: continue
            for p2, top2, left2, h2, txt2 in items[i+1:i+4]:
                if (abs(left2 - left) <= 2 and txt2.isdigit() and h2 < body
                        and 0 < top2 - top <= 2 * h):
                    hits.append((p, f"分数 {txt}/{txt2}",
                                 f"pdftotext は {txt} と {txt2} を連結する"
                                 f"（順序は不定。{txt}{txt2} とも {txt2}{txt} とも出る）"))
                    break
        # 2. 指数・添字: 本文より明らかに小さい字の数字が、本文の直後に続く
        for i, (p, top, left, h, txt) in enumerate(items):
            if not (txt.isdigit() and h <= body - 3): continue
            prev = items[i-1] if i else None
            if not (prev and prev[3] >= body): continue
            tail = prev[4].rstrip()
            if not tail: continue
            raised = top < prev[1] + 2
            if not re.search(r"[0-9A-Za-z)]$", tail): continue
            if raised and not tail[-1].isdigit():
                # Nature 方式の文献番号。数値ではないので報告しない
                continue
            kind = "指数" if raised else "添字"
            hits.append((p, f"{kind} {txt}",
                         f"pdftotext は「…{tail[-12:]}{txt}」と続けて出す"))
    if not hits:
        print("壊れやすいグリフは見つからなかった")
        return
    print(f"{len(hits)} 件。該当ページを Read ツールで開いて確かめること。\n")
    seen = set()
    for p, what, how in hits:
        key = (p, what, how)
        if key in seen: continue
        seen.add(key)
        print(f"  p.{p:<4} {what:<10} {how}")

if __name__ == "__main__":
    main()
