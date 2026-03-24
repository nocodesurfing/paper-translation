"""
PDF 인플레이스 번역 조립기 v2
- 원본 PDF 레이아웃(배경, 이미지, 디자인)을 그대로 유지
- PyMuPDF redaction API로 영문 텍스트를 지우고 한국어로 교체
"""

import fitz  # PyMuPDF
import json
import os
import sys

BASE = "/Users/gangyoon/Desktop/논문 번역"
INPUT_PDF = os.path.join(BASE, "input/paper.pdf")
TRANSLATED_JSON = os.path.join(BASE, "output/step4_translated/chunk_01.json")
OUTPUT_PDF = os.path.join(BASE, "output/step6_assembled/draft.pdf")

FONT_PATHS = [
    os.path.expanduser("~/Library/Fonts/NanumSquareR.ttf"),
    os.path.expanduser("~/Library/Fonts/NanumSquare_acR.ttf"),
    "/System/Library/Fonts/Supplemental/AppleGothic.ttf",
]


def find_font():
    for p in FONT_PATHS:
        if os.path.exists(p):
            return p
    return None


def sample_bg_color(page, rect):
    """rect 왼쪽 위 모서리 주변의 배경색을 샘플링한다."""
    try:
        sample = fitz.Rect(rect.x0 - 3, rect.y0 - 3, rect.x0 + 8, rect.y0 + 8)
        sample = sample & page.rect
        if sample.is_empty:
            return (1, 1, 1)
        pix = page.get_pixmap(clip=sample, dpi=72)
        s = pix.samples
        return (s[0] / 255, s[1] / 255, s[2] / 255)
    except Exception:
        return (1, 1, 1)


def color_int_to_rgb(c):
    return ((c >> 16 & 0xFF) / 255, (c >> 8 & 0xFF) / 255, (c & 0xFF) / 255)


def extract_blocks(page):
    """페이지의 텍스트 블록을 순서대로 추출한다."""
    result = []
    raw = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)["blocks"]
    for block in raw:
        if block.get("type") != 0:
            continue
        text = ""
        font_size = 10
        color = 0
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                t = span.get("text", "").strip()
                if t:
                    text += t + " "
                    font_size = span.get("size", 10)
                    color = span.get("color", 0)
        text = text.strip()
        if len(text) < 2:
            continue
        result.append({
            "text": text,
            "bbox": fitz.Rect(block["bbox"]),
            "font_size": font_size,
            "color": color,
        })
    return result


def build_proportional_map(all_blocks, orig_full, trans_full):
    """
    각 블록의 원문 내 위치 비율을 계산하여
    번역 텍스트에서 해당 비율의 구간을 추출한다.
    """
    orig_len = len(orig_full)
    trans_len = len(trans_full)
    mapping = []

    for block in all_blocks:
        key = block["text"][:30]
        pos = orig_full.find(key)
        if pos < 0:
            # 공백 제거 후 재시도
            key_clean = key.replace(" ", "")
            for i in range(len(orig_full) - len(key_clean) + 1):
                if orig_full[i:i + len(key_clean)].replace(" ", "") == key_clean:
                    pos = i
                    break
        if pos < 0:
            pos = 0  # 찾지 못하면 0으로

        ratio_start = pos / orig_len
        ratio_end = (pos + len(block["text"])) / orig_len

        t_start = int(ratio_start * trans_len)
        t_end = int(ratio_end * trans_len)

        # 단어 경계로 조정
        while t_start > 0 and trans_full[t_start - 1] not in " \n":
            t_start -= 1
        while t_end < trans_len and trans_full[t_end] not in " \n":
            t_end += 1

        translated_snippet = trans_full[t_start:t_end].strip()
        if not translated_snippet:
            translated_snippet = block["text"]  # 번역 실패 시 원문 유지

        mapping.append(translated_snippet)

    return mapping


def main():
    font_path = find_font()
    if not font_path:
        print("ERROR: 한국어 폰트를 찾을 수 없습니다.", file=sys.stderr)
        sys.exit(1)
    print(f"폰트: {font_path}")

    with open(TRANSLATED_JSON, encoding="utf-8") as f:
        data = json.load(f)

    orig_full = data["original"].replace("\n\n", "\n").replace("\n", " ")
    trans_full = data["translated"].replace("\n\n", "\n").replace("\n", " ")

    doc = fitz.open(INPUT_PDF)

    # 전체 블록 추출 (페이지 순서대로)
    all_blocks_by_page = []
    all_blocks_flat = []
    for page_num in range(len(doc)):
        blocks = extract_blocks(doc[page_num])
        all_blocks_by_page.append(blocks)
        all_blocks_flat.extend(blocks)

    # 비율 기반 번역 매핑
    translated_snippets = build_proportional_map(all_blocks_flat, orig_full, trans_full)

    # 블록 인덱스 기준으로 페이지별 번역 할당
    idx = 0
    for page_num, blocks in enumerate(all_blocks_by_page):
        page = doc[page_num]

        # 1단계: 모든 텍스트 블록에 redaction 추가
        for block in blocks:
            bg = sample_bg_color(page, block["bbox"])
            page.add_redact_annot(block["bbox"], fill=bg)
        page.apply_redactions()

        # 2단계: 번역 텍스트 삽입
        for block in blocks:
            snippet = translated_snippets[idx]
            idx += 1

            font_size = max(block["font_size"] * 0.82, 5.5)
            text_color = color_int_to_rgb(block["color"])

            # insert_textbox 시도 → 실패 시 font_size 줄여서 재시도
            for scale in [1.0, 0.85, 0.70]:
                rc = page.insert_textbox(
                    block["bbox"],
                    snippet,
                    fontfile=font_path,
                    fontsize=font_size * scale,
                    color=text_color,
                    align=fitz.TEXT_ALIGN_LEFT,
                )
                if rc >= 0:
                    break
            # rc < 0이면 텍스트가 넘쳐서 잘림 — 감수하고 진행

    os.makedirs(os.path.dirname(OUTPUT_PDF), exist_ok=True)
    doc.save(OUTPUT_PDF, garbage=4, deflate=True)
    print(f"완료: {OUTPUT_PDF}")


if __name__ == "__main__":
    main()
