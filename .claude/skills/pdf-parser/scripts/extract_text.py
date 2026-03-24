"""
S3: 텍스트 추출 및 청크 분할 스크립트
- 비-텍스트 요소 영역을 제외한 텍스트를 섹션 단위로 추출
- 3,000토큰 초과 섹션은 단락 기준으로 추가 분할
- 출력: output/step3_chunks/chunks.json, chunk_N.json (청크별)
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


# 섹션 분할 토큰 임계값 (근사치: 1토큰 ≈ 4글자)
MAX_TOKENS_PER_CHUNK = 3000
CHARS_PER_TOKEN = 4

# 비-텍스트 요소 bbox와 겹치는 텍스트 제외 마진 (포인트)
BBOX_MARGIN = 5.0


def overlaps(text_bbox: tuple, elem_bbox: list, margin: float = BBOX_MARGIN) -> bool:
    """텍스트 블록이 비-텍스트 요소 영역과 겹치는지 확인한다."""
    tx0, ty0, tx1, ty1 = text_bbox
    ex0, ey0, ex1, ey1 = elem_bbox
    ex0 -= margin
    ey0 -= margin
    ex1 += margin
    ey1 += margin
    return not (tx1 < ex0 or tx0 > ex1 or ty1 < ey0 or ty0 > ey1)


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // CHARS_PER_TOKEN)


def split_into_paragraphs(text: str, max_tokens: int) -> list:
    """긴 텍스트를 단락 기준으로 분할한다."""
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks = []
    current = []
    current_tokens = 0

    for para in paragraphs:
        para_tokens = estimate_tokens(para)
        if current_tokens + para_tokens > max_tokens and current:
            chunks.append("\n\n".join(current))
            current = [para]
            current_tokens = para_tokens
        else:
            current.append(para)
            current_tokens += para_tokens

    if current:
        chunks.append("\n\n".join(current))

    return chunks


def extract_section_text(doc: fitz.Document, pages: list, excluded_bboxes: list) -> str:
    """지정된 페이지들에서 비-텍스트 영역을 제외한 텍스트를 추출한다."""
    text_parts = []

    for page_num in pages:
        page = doc[page_num - 1]  # 0-indexed
        blocks = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)["blocks"]

        for block in blocks:
            if block.get("type") != 0:  # 텍스트 블록만
                continue

            block_bbox = block["bbox"]
            # 비-텍스트 요소와 겹치면 건너뜀
            skip = any(
                overlaps(block_bbox, eb)
                for eb in excluded_bboxes
                if eb  # 유효한 bbox만
            )
            if skip:
                continue

            block_text = ""
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    block_text += span.get("text", "")
                block_text += "\n"

            if block_text.strip():
                text_parts.append(block_text.strip())

    return "\n\n".join(text_parts)


def main():
    parser = argparse.ArgumentParser(description="텍스트 추출 및 청크 분할")
    parser.add_argument("--input", required=True, help="입력 PDF 경로")
    parser.add_argument("--analysis", required=True, help="analysis.json 경로")
    parser.add_argument("--output", required=True, help="출력 디렉토리 (chunks.json, chunk_N.json)")
    args = parser.parse_args()

    if not os.path.exists(args.input):
        print(f"ERROR: 입력 파일이 없습니다: {args.input}", file=sys.stderr)
        sys.exit(1)

    with open(args.analysis, encoding="utf-8") as f:
        analysis = json.load(f)

    sections = analysis.get("sections", [])
    non_text = analysis.get("non_text_elements", [])

    # 페이지별 제외 bbox 사전 구성
    excluded_by_page: dict[int, list] = {}
    for elem in non_text:
        p = elem["page"]
        excluded_by_page.setdefault(p, []).append(elem["bbox"])

    os.makedirs(args.output, exist_ok=True)
    doc = fitz.open(args.input)

    all_chunks = []
    chunk_idx = 0

    # 원문 전체 단어 수 (커버리지 검증용)
    total_original_words = sum(
        len(doc[p - 1].get_text("text").split())
        for p in range(1, analysis["total_pages"] + 1)
    )

    for section in sections:
        pages = section["pages"]
        # 해당 페이지들의 제외 bbox
        excluded = []
        for p in pages:
            excluded.extend(excluded_by_page.get(p, []))

        section_text = extract_section_text(doc, pages, excluded)
        if not section_text.strip():
            continue

        token_count = estimate_tokens(section_text)

        if token_count <= MAX_TOKENS_PER_CHUNK:
            # 단일 청크
            chunk_idx += 1
            chunk = {
                "id": f"chunk_{chunk_idx:02d}",
                "section": section["title"],
                "section_id": section["id"],
                "pages": pages,
                "text": section_text,
                "token_count": token_count
            }
            all_chunks.append(chunk)

            # 청크별 개별 파일 저장
            chunk_path = os.path.join(args.output, f"chunk_{chunk_idx:02d}.json")
            with open(chunk_path, "w", encoding="utf-8") as f:
                json.dump(chunk, f, ensure_ascii=False, indent=2)
        else:
            # 단락 기준 추가 분할
            sub_texts = split_into_paragraphs(section_text, MAX_TOKENS_PER_CHUNK)
            for i, sub_text in enumerate(sub_texts):
                chunk_idx += 1
                chunk = {
                    "id": f"chunk_{chunk_idx:02d}",
                    "section": f"{section['title']} (part {i + 1})",
                    "section_id": section["id"],
                    "pages": pages,
                    "text": sub_text,
                    "token_count": estimate_tokens(sub_text)
                }
                all_chunks.append(chunk)

                chunk_path = os.path.join(args.output, f"chunk_{chunk_idx:02d}.json")
                with open(chunk_path, "w", encoding="utf-8") as f:
                    json.dump(chunk, f, ensure_ascii=False, indent=2)

    # chunks.json 저장
    chunks_json = {"chunks": all_chunks, "total_original_words": total_original_words}
    chunks_path = os.path.join(args.output, "chunks.json")
    with open(chunks_path, "w", encoding="utf-8") as f:
        json.dump(chunks_json, f, ensure_ascii=False, indent=2)

    # 커버리지 검증
    extracted_words = sum(len(c["text"].split()) for c in all_chunks)
    coverage = extracted_words / total_original_words if total_original_words > 0 else 0

    print(f"완료: 총 {chunk_idx}개 청크 생성")
    print(f"텍스트 복원율: {coverage:.1%} ({extracted_words}/{total_original_words} 단어)")
    print(f"출력: {args.output}")

    if coverage < 0.95:
        print(f"WARNING: 텍스트 복원율이 95% 미만입니다 ({coverage:.1%}). 수동 확인이 필요합니다.", file=sys.stderr)
        sys.exit(4)


if __name__ == "__main__":
    main()
