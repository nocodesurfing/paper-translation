"""
S2: 비-텍스트 요소 crop 스크립트
- analysis.json의 non_text_elements를 읽어 각 요소를 이미지로 저장
- 캡션 텍스트 추출 (번역은 메인 에이전트가 수행)
- 출력: output/step2_images/fig_NNN.png, image_map.json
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


# crop 시 DPI 배율 (72dpi 기준, 2x = 144dpi)
DPI_SCALE = 2.0

# 이미지 최소 크기 (픽셀)
MIN_PX = 100


def extract_caption(page: fitz.Page, bbox: list, margin: float = 30.0) -> str:
    """요소 아래 영역에서 캡션 텍스트를 추출한다."""
    caption_rect = fitz.Rect(bbox[0], bbox[3], bbox[2], bbox[3] + margin)
    text = page.get_textbox(caption_rect).strip()
    # "Fig", "Figure", "Table" 등으로 시작하는 캡션만 유효하게 취급
    if any(text.startswith(kw) for kw in ("Fig", "Table", "Eq", "Appendix")):
        return text
    return ""


def main():
    parser = argparse.ArgumentParser(description="비-텍스트 요소 이미지 추출")
    parser.add_argument("--input", required=True, help="입력 PDF 경로")
    parser.add_argument("--analysis", required=True, help="analysis.json 경로")
    parser.add_argument("--output-dir", required=True, help="이미지 출력 디렉토리")
    args = parser.parse_args()

    if not os.path.exists(args.input):
        print(f"ERROR: 입력 파일이 없습니다: {args.input}", file=sys.stderr)
        sys.exit(1)

    if not os.path.exists(args.analysis):
        print(f"ERROR: analysis.json이 없습니다: {args.analysis}", file=sys.stderr)
        sys.exit(1)

    with open(args.analysis, encoding="utf-8") as f:
        analysis = json.load(f)

    elements = analysis.get("non_text_elements", [])
    if not elements:
        print("비-텍스트 요소가 없습니다. image_map.json을 빈 상태로 생성합니다.")
        os.makedirs(args.output_dir, exist_ok=True)
        with open(os.path.join(args.output_dir, "image_map.json"), "w", encoding="utf-8") as f:
            json.dump({"elements": []}, f, ensure_ascii=False, indent=2)
        return

    os.makedirs(args.output_dir, exist_ok=True)
    doc = fitz.open(args.input)

    image_map = {"elements": []}
    success_count = 0

    for idx, elem in enumerate(elements):
        page_num = elem["page"] - 1  # 0-indexed
        bbox = elem["bbox"]
        elem_id = elem["id"]
        elem_type = elem.get("type", "figure")

        if page_num < 0 or page_num >= len(doc):
            print(f"WARNING: {elem_id} — 페이지 번호 초과 ({elem['page']}), 건너뜁니다.")
            continue

        page = doc[page_num]
        rect = fitz.Rect(bbox)

        # 고해상도 이미지로 렌더링
        mat = fitz.Matrix(DPI_SCALE, DPI_SCALE)
        clip = rect
        pix = page.get_pixmap(matrix=mat, clip=clip, alpha=False)

        if pix.width < MIN_PX or pix.height < MIN_PX:
            print(f"WARNING: {elem_id} — 이미지 크기 미달 ({pix.width}x{pix.height}px), 건너뜁니다.")
            continue

        filename = f"fig_{idx + 1:03d}.png"
        filepath = os.path.join(args.output_dir, filename)
        pix.save(filepath)

        caption = extract_caption(page, bbox)

        image_map["elements"].append({
            "id": elem_id,
            "type": elem_type,
            "file": filename,
            "page": elem["page"],
            "bbox": bbox,
            "caption_original": caption,
            "caption_translated": ""  # 메인 에이전트가 채움
        })

        success_count += 1
        print(f"저장: {filename} ({pix.width}x{pix.height}px)")

    map_path = os.path.join(args.output_dir, "image_map.json")
    with open(map_path, "w", encoding="utf-8") as f:
        json.dump(image_map, f, ensure_ascii=False, indent=2)

    total = len(elements)
    print(f"\n완료: {success_count}/{total}개 추출")
    print(f"출력: {args.output_dir}")

    # 불일치 시 비정상 종료 (자동 재시도 트리거용)
    if success_count != total:
        print(f"WARNING: {total - success_count}개 누락", file=sys.stderr)
        sys.exit(3)


if __name__ == "__main__":
    main()
