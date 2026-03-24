"""
S6: PDF 조립 스크립트
- merged_translation.json + 추출 이미지 → 한국어 PDF 생성
- 원문 레이아웃(페이지 크기, 여백)을 참고하여 재현
- 출력: output/step6_assembled/draft.pdf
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

try:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.enums import TA_JUSTIFY, TA_LEFT
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image as RLImage
    from reportlab.platypus import PageBreak
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
except ImportError:
    print("ERROR: reportlab이 설치되지 않았습니다. 'pip install reportlab'을 실행하세요.", file=sys.stderr)
    sys.exit(1)


# 한국어 폰트 탐색 경로 (우선순위 순)
FONT_SEARCH_PATHS = [
    os.path.join(os.path.dirname(__file__), "..", "fonts", "NanumGothic.ttf"),
    "/Library/Fonts/NanumGothic.ttf",
    os.path.expanduser("~/Library/Fonts/NanumGothic.ttf"),
    os.path.expanduser("~/Library/Fonts/NanumSquareR.ttf"),
    os.path.expanduser("~/Library/Fonts/NanumSquare_acR.ttf"),
    "/System/Library/Fonts/Supplemental/AppleGothic.ttf",
]

FONT_NAME = "NanumGothic"

# reportlab 기본 단위는 포인트이므로 pt = 1.0
pt = 1.0


def register_korean_font() -> str:
    """한국어 폰트를 등록하고 폰트 이름을 반환한다."""
    for path in FONT_SEARCH_PATHS:
        if os.path.exists(path):
            try:
                pdfmetrics.registerFont(TTFont(FONT_NAME, path))
                print(f"폰트 등록: {path}")
                return FONT_NAME
            except Exception as e:
                print(f"WARNING: 폰트 등록 실패 ({path}): {e}")
    print("WARNING: 한국어 폰트를 찾지 못했습니다. 기본 폰트(Helvetica)를 사용합니다.")
    return "Helvetica"


def get_page_size(original_pdf_path: str) -> tuple:
    """원문 PDF의 첫 페이지 크기를 읽는다."""
    try:
        doc = fitz.open(original_pdf_path)
        page = doc[0]
        rect = page.rect
        return (rect.width * pt, rect.height * pt)
    except Exception:
        return A4


def build_styles(font_name: str) -> dict:
    """ReportLab 스타일을 구성한다."""
    styles = getSampleStyleSheet()
    base = {
        "fontName": font_name,
        "fontSize": 10,
        "leading": 16,
        "alignment": TA_JUSTIFY,
        "spaceAfter": 6,
    }
    return {
        "body": ParagraphStyle("KoBody", **base),
        "section_title": ParagraphStyle("KoSection", fontName=font_name, fontSize=13,
                                        leading=18, spaceBefore=12, spaceAfter=6,
                                        fontStyle="bold" if font_name != "Helvetica" else "normal"),
        "caption": ParagraphStyle("KoCaption", fontName=font_name, fontSize=9,
                                  leading=12, alignment=TA_LEFT, spaceAfter=12),
    }


def main():
    parser = argparse.ArgumentParser(description="번역 PDF 조립")
    parser.add_argument("--translation", required=True, help="merged_translation.json 경로")
    parser.add_argument("--images", required=True, help="이미지 디렉토리 경로")
    parser.add_argument("--original", required=True, help="원문 PDF 경로 (페이지 크기 참조)")
    parser.add_argument("--output", required=True, help="출력 PDF 경로")
    args = parser.parse_args()

    for path in [args.translation, args.images, args.original]:
        if not os.path.exists(path):
            print(f"ERROR: 경로가 없습니다: {path}", file=sys.stderr)
            sys.exit(1)

    with open(args.translation, encoding="utf-8") as f:
        data = json.load(f)

    image_map_path = os.path.join(args.images, "image_map.json")
    images_by_page: dict[int, list] = {}
    if os.path.exists(image_map_path):
        with open(image_map_path, encoding="utf-8") as f:
            image_map = json.load(f)
        for elem in image_map.get("elements", []):
            p = elem["page"]
            images_by_page.setdefault(p, []).append(elem)

    font_name = register_korean_font()
    styles = build_styles(font_name)
    page_size = get_page_size(args.original)

    os.makedirs(os.path.dirname(args.output), exist_ok=True)

    doc = SimpleDocTemplate(
        args.output,
        pagesize=page_size,
        leftMargin=60 * pt,
        rightMargin=60 * pt,
        topMargin=60 * pt,
        bottomMargin=60 * pt,
    )

    story = []
    chunks = data.get("chunks", [])
    current_page = 1

    for chunk in chunks:
        translated = chunk.get("translated", "")
        section = chunk.get("section", "")
        pages = chunk.get("pages", [])

        # 섹션 제목 (part N 표시 없이)
        if "(part" not in section.lower():
            story.append(Paragraph(section, styles["section_title"]))

        # 해당 청크의 페이지 범위에 속한 이미지 삽입
        for p in pages:
            if p in images_by_page:
                for img_elem in images_by_page.pop(p):
                    img_path = os.path.join(args.images, img_elem["file"])
                    if os.path.exists(img_path):
                        from PIL import Image as PILImage
                        with PILImage.open(img_path) as pil_img:
                            orig_w, orig_h = pil_img.size
                        max_width = page_size[0] - 120 * pt
                        max_height = page_size[1] - 200 * pt
                        target_w = min(max_width, 360 * pt)
                        target_h = orig_h * (target_w / orig_w)
                        if target_h > max_height:
                            target_h = max_height
                            target_w = orig_w * (target_h / orig_h)
                        story.append(Spacer(1, 6 * pt))
                        story.append(RLImage(img_path, width=target_w, height=target_h))
                        caption = img_elem.get("caption_translated", "") or img_elem.get("caption_original", "")
                        if caption:
                            story.append(Paragraph(caption, styles["caption"]))

        # 번역 본문
        if translated:
            paragraphs = translated.split("\n\n")
            for para in paragraphs:
                para = para.strip()
                if para:
                    story.append(Paragraph(para.replace("\n", " "), styles["body"]))

        story.append(Spacer(1, 12 * pt))

    # 나머지 이미지 (청크 범위 밖)
    for p, elems in sorted(images_by_page.items()):
        for img_elem in elems:
            img_path = os.path.join(args.images, img_elem["file"])
            if os.path.exists(img_path):
                from PIL import Image as PILImage
                with PILImage.open(img_path) as pil_img:
                    orig_w, orig_h = pil_img.size
                max_width = page_size[0] - 120 * pt
                max_height = page_size[1] - 200 * pt
                target_w = min(max_width, 360 * pt)
                target_h = orig_h * (target_w / orig_w)
                if target_h > max_height:
                    target_h = max_height
                    target_w = orig_w * (target_h / orig_h)
                story.append(RLImage(img_path, width=target_w, height=target_h))
                caption = img_elem.get("caption_translated", "") or img_elem.get("caption_original", "")
                if caption:
                    story.append(Paragraph(caption, styles["caption"]))

    doc.build(story)
    print(f"완료: {args.output}")


if __name__ == "__main__":
    main()
