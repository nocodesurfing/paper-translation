"""
S7: 특정 페이지 부분 재조립 스크립트
- 수정된 청크의 번역 결과로 draft.pdf의 특정 페이지만 교체
- --pages: 재조립할 원문 기준 페이지 번호 (쉼표 구분)
- 출력: 기존 draft.pdf 덮어쓰기 (또는 --output 지정)
"""

import argparse
import json
import os
import sys
import tempfile

try:
    import fitz
except ImportError:
    print("ERROR: pymupdf가 설치되지 않았습니다. 'pip install pymupdf'를 실행하세요.", file=sys.stderr)
    sys.exit(1)

try:
    from reportlab.lib.units import pt
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.enums import TA_JUSTIFY, TA_LEFT
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image as RLImage
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
except ImportError:
    print("ERROR: reportlab이 설치되지 않았습니다. 'pip install reportlab'을 실행하세요.", file=sys.stderr)
    sys.exit(1)


FONT_SEARCH_PATHS = [
    os.path.join(os.path.dirname(__file__), "..", "fonts", "NanumGothic.ttf"),
    "/Library/Fonts/NanumGothic.ttf",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    os.path.expanduser("~/Library/Fonts/NanumGothic.ttf"),
]
FONT_NAME = "NanumGothic"


def register_korean_font() -> str:
    for path in FONT_SEARCH_PATHS:
        if os.path.exists(path):
            try:
                pdfmetrics.registerFont(TTFont(FONT_NAME, path))
                return FONT_NAME
            except Exception:
                pass
    return "Helvetica"


def render_chunk_to_pdf(chunk: dict, images_dir: str, image_map: dict,
                        page_size: tuple, font_name: str, output_path: str):
    """단일 청크의 번역 내용을 임시 PDF로 렌더링한다."""
    body_style = ParagraphStyle(
        "KoBody", fontName=font_name, fontSize=10, leading=16, alignment=TA_JUSTIFY, spaceAfter=6
    )
    caption_style = ParagraphStyle(
        "KoCaption", fontName=font_name, fontSize=9, leading=12, alignment=TA_LEFT, spaceAfter=8
    )
    title_style = ParagraphStyle(
        "KoTitle", fontName=font_name, fontSize=13, leading=18, spaceBefore=10, spaceAfter=6
    )

    doc = SimpleDocTemplate(
        output_path,
        pagesize=page_size,
        leftMargin=60 * pt, rightMargin=60 * pt,
        topMargin=60 * pt, bottomMargin=60 * pt,
    )

    story = []
    section = chunk.get("section", "")
    if "(part" not in section.lower():
        story.append(Paragraph(section, title_style))

    translated = chunk.get("translated", "")
    pages = chunk.get("pages", [])

    # 관련 이미지 삽입
    for p in pages:
        for elem in image_map.get("elements", []):
            if elem["page"] == p:
                img_path = os.path.join(images_dir, elem["file"])
                if os.path.exists(img_path):
                    max_width = page_size[0] - 120 * pt
                    story.append(Spacer(1, 6 * pt))
                    story.append(RLImage(img_path, width=min(max_width, 400 * pt)))
                    caption = elem.get("caption_translated", "") or elem.get("caption_original", "")
                    if caption:
                        story.append(Paragraph(caption, caption_style))

    for para in translated.split("\n\n"):
        para = para.strip()
        if para:
            story.append(Paragraph(para.replace("\n", " "), body_style))

    doc.build(story)


def main():
    parser = argparse.ArgumentParser(description="특정 페이지 부분 재조립")
    parser.add_argument("--draft", required=True, help="기존 draft.pdf 경로")
    parser.add_argument("--translation", required=True, help="merged_translation.json 경로")
    parser.add_argument("--images", required=True, help="이미지 디렉토리 경로")
    parser.add_argument("--pages", required=True, help="재조립할 페이지 번호 (쉼표 구분, 예: 3,5,7)")
    parser.add_argument("--output", help="출력 PDF 경로 (미지정 시 --draft 덮어쓰기)")
    args = parser.parse_args()

    target_pages = {int(p.strip()) for p in args.pages.split(",")}
    output_path = args.output or args.draft

    with open(args.translation, encoding="utf-8") as f:
        data = json.load(f)

    image_map = {"elements": []}
    image_map_path = os.path.join(args.images, "image_map.json")
    if os.path.exists(image_map_path):
        with open(image_map_path, encoding="utf-8") as f:
            image_map = json.load(f)

    # 대상 페이지와 관련된 청크 식별
    target_chunks = [
        c for c in data.get("chunks", [])
        if any(p in target_pages for p in c.get("pages", []))
    ]

    if not target_chunks:
        print(f"WARNING: 페이지 {args.pages}에 해당하는 청크가 없습니다.")
        sys.exit(0)

    font_name = register_korean_font()

    # 기존 draft.pdf 열기
    draft_doc = fitz.open(args.draft)
    page_rect = draft_doc[0].rect
    page_size = (page_rect.width * pt, page_rect.height * pt)

    # 각 대상 청크를 임시 PDF로 렌더링
    with tempfile.TemporaryDirectory() as tmpdir:
        for chunk in target_chunks:
            chunk_pdf_path = os.path.join(tmpdir, f"{chunk['id']}_patch.pdf")
            render_chunk_to_pdf(chunk, args.images, image_map, page_size, font_name, chunk_pdf_path)

            chunk_doc = fitz.open(chunk_pdf_path)
            # 대상 페이지를 렌더링된 내용으로 교체
            for p in chunk.get("pages", []):
                if p in target_pages and p - 1 < len(draft_doc):
                    if len(chunk_doc) > 0:
                        draft_doc.delete_page(p - 1)
                        draft_doc.insert_pdf(chunk_doc, from_page=0, to_page=0, start_at=p - 1)
                        print(f"페이지 {p} 교체 완료")

    draft_doc.save(output_path)
    print(f"완료: {output_path}")


if __name__ == "__main__":
    main()
