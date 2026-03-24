# pdf-assembler 스킬

## 역할

번역된 텍스트와 추출 이미지를 원문 레이아웃 기반으로 조립하여 한국어 PDF를 생성한다.

## 스크립트 목록

| 스크립트 | 역할 | 사용 단계 |
|----------|------|-----------|
| `scripts/assemble_pdf.py` | 전체 번역 텍스트 + 이미지 → 한국어 PDF 생성 | S6 |
| `scripts/patch_pages.py` | 특정 페이지만 부분 재조립 | S7 |

## 의존성

```
pip install pymupdf reportlab Pillow
# 한국어 폰트 설치 (macOS 기준)
# NanumGothic 또는 KoPubWorldDotum 필요
```

## 폰트 설정

기본 폰트: `NanumGothic` (없을 경우 시스템 폰트 탐색)
폰트 파일 경로: `.claude/skills/pdf-assembler/fonts/NanumGothic.ttf` (직접 배치 필요)

## 실행 방법

```bash
# S6: 전체 조립
python .claude/skills/pdf-assembler/scripts/assemble_pdf.py \
  --translation output/step5_merged/merged_translation.json \
  --images output/step2_images/ \
  --original input/paper.pdf \
  --output output/step6_assembled/draft.pdf

# S7: 부분 재조립
python .claude/skills/pdf-assembler/scripts/patch_pages.py \
  --draft output/step6_assembled/draft.pdf \
  --translation output/step5_merged/merged_translation.json \
  --images output/step2_images/ \
  --pages 3,5,7 \
  --output output/step6_assembled/draft.pdf
```

## 출력 파일

- `output/step6_assembled/draft.pdf` — 조립된 한국어 PDF 초안
