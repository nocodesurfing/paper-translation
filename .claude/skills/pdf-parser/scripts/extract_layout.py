"""
S1: PDF 레이아웃 분석 스크립트
- 총 페이지 수, 섹션 목록, 비-텍스트 요소 위치(bbox) 추출
- 출력: output/step1_analysis/analysis.json
"""

import argparse
import json
import os
import sys

try:
    import fitz  # PyMuPDF
except ImportError:
    print("ERROR: pymupdf가 설치되지 않았습니다. 'pip install pymupdf'를 실행하세요.", file=sys.stderr)
    sys.exit(1)


# 섹션 제목으로 판단하는 폰트 크기 임계값 (포인트)
SECTION_FONT_SIZE_THRESHOLD = 11.0

# 비-텍스트 요소 최소 크기 (포인트)
MIN_ELEMENT_SIZE = 30.0


def is_scanned_pdf(doc: fitz.Document) -> bool:
    """텍스트 레이어가 없는 스캔본 PDF인지 판별한다."""
    sample_pages = min(3, len(doc))
    total_chars = 0
    for i in range(sample_pages):
        page = doc[i]
        total_chars += len(page.get_text("text").strip())
    return total_chars < 50


def extract_sections(doc: fitz.Document) -> list:
    """폰트 크기와 굵기를 기반으로 섹션 경계를 감지한다."""
    sections = []
    section_id = 0
    current_section = None
    current_pages = []

    for page_num in range(len(doc)):
        page = doc[page_num]
        blocks = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)["blocks"]

        for block in blocks:
            if block.get("type") != 0:  # 텍스트 블록만
                continue
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    text = span.get("text", "").strip()
                    font_size = span.get("size", 0)
                    flags = span.get("flags", 0)
                    is_bold = bool(flags & 2**4)

                    # 섹션 제목 판단: 충분한 크기 + 굵게 + 짧은 텍스트
                    if (font_size >= SECTION_FONT_SIZE_THRESHOLD
                            and is_bold
                            and 2 <= len(text) <= 100
                            and not text.startswith("Fig")
                            and not text.startswith("Table")):

                        # 새 섹션 시작
                        if current_section is not None:
                            sections.append({
                                "id": f"s{section_id}",
                                "title": current_section,
                                "pages": sorted(set(current_pages))
                            })

                        section_id += 1
                        current_section = text
                        current_pages = [page_num + 1]
                    elif current_section is not None:
                        current_pages.append(page_num + 1)

    # 마지막 섹션 추가
    if current_section is not None:
        sections.append({
            "id": f"s{section_id}",
            "title": current_section,
            "pages": sorted(set(current_pages))
        })

    # 섹션이 감지되지 않으면 전체를 하나의 섹션으로
    if not sections:
        sections.append({
            "id": "s1",
            "title": "Full Text",
            "pages": list(range(1, len(doc) + 1))
        })

    return sections


def extract_non_text_elements(doc: fitz.Document) -> list:
    """이미지, 표, 수식 등 비-텍스트 요소의 위치를 추출한다."""
    elements = []
    element_id = 0

    for page_num in range(len(doc)):
        page = doc[page_num]

        # 이미지 블록 추출
        blocks = page.get_text("dict")["blocks"]
        for block in blocks:
            if block.get("type") == 1:  # 이미지 블록
                bbox = block["bbox"]
                w = bbox[2] - bbox[0]
                h = bbox[3] - bbox[1]
                if w >= MIN_ELEMENT_SIZE and h >= MIN_ELEMENT_SIZE:
                    element_id += 1
                    elements.append({
                        "id": f"img{element_id}",
                        "type": "figure",
                        "page": page_num + 1,
                        "bbox": [round(v, 2) for v in bbox]
                    })

        # 벡터 드로잉 (표, 차트 등) — 큰 영역의 path 그룹
        drawings = page.get_drawings()
        if drawings:
            # 경계 박스 기준으로 큰 드로잉 영역 합산
            rects = [fitz.Rect(d["rect"]) for d in drawings if d.get("rect")]
            if rects:
                merged = rects[0]
                for r in rects[1:]:
                    merged = merged | r
                w = merged.width
                h = merged.height
                if w >= MIN_ELEMENT_SIZE * 2 and h >= MIN_ELEMENT_SIZE:
                    element_id += 1
                    elements.append({
                        "id": f"draw{element_id}",
                        "type": "diagram",
                        "page": page_num + 1,
                        "bbox": [round(merged.x0, 2), round(merged.y0, 2),
                                 round(merged.x1, 2), round(merged.y1, 2)]
                    })

    return elements


def main():
    parser = argparse.ArgumentParser(description="PDF 레이아웃 분석")
    parser.add_argument("--input", required=True, help="입력 PDF 경로")
    parser.add_argument("--output", required=True, help="출력 analysis.json 경로")
    args = parser.parse_args()

    if not os.path.exists(args.input):
        print(f"ERROR: 입력 파일이 없습니다: {args.input}", file=sys.stderr)
        sys.exit(1)

    doc = fitz.open(args.input)

    if is_scanned_pdf(doc):
        print("ERROR: 스캔본 PDF로 판단됩니다. OCR 전처리 후 재시도하세요.", file=sys.stderr)
        sys.exit(2)

    total_pages = len(doc)
    sections = extract_sections(doc)
    non_text_elements = extract_non_text_elements(doc)

    result = {
        "total_pages": total_pages,
        "sections": sections,
        "non_text_elements": non_text_elements
    }

    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"완료: 총 {total_pages}페이지, 섹션 {len(sections)}개, 비-텍스트 요소 {len(non_text_elements)}개")
    print(f"출력: {args.output}")


if __name__ == "__main__":
    main()
