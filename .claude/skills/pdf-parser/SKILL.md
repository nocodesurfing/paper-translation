# pdf-parser 스킬

## 역할

PDF에서 레이아웃, 텍스트, 비-텍스트 요소를 추출하는 스크립트 모음.

## 스크립트 목록

| 스크립트 | 역할 | 사용 단계 |
|----------|------|-----------|
| `scripts/extract_layout.py` | 레이아웃 분석 및 `analysis.json` 생성 | S1 |
| `scripts/crop_elements.py` | 비-텍스트 요소 crop 및 `image_map.json` 생성 | S2 |
| `scripts/extract_text.py` | 청크 단위 텍스트 추출 및 `chunks.json` 생성 | S3 |

## 의존성

```
pip install pymupdf pdfplumber Pillow
```

## 실행 방법

```bash
# S1: 레이아웃 분석
python .claude/skills/pdf-parser/scripts/extract_layout.py \
  --input input/paper.pdf \
  --output output/step1_analysis/analysis.json

# S2: 비-텍스트 요소 추출
python .claude/skills/pdf-parser/scripts/crop_elements.py \
  --input input/paper.pdf \
  --analysis output/step1_analysis/analysis.json \
  --output-dir output/step2_images/

# S3: 텍스트 추출 및 청크 분할
python .claude/skills/pdf-parser/scripts/extract_text.py \
  --input input/paper.pdf \
  --analysis output/step1_analysis/analysis.json \
  --output output/step3_chunks/
```

## 출력 파일

- `output/step1_analysis/analysis.json`
- `output/step2_images/fig_NNN.png` (여러 개)
- `output/step2_images/image_map.json`
- `output/step3_chunks/chunks.json`
- `output/step3_chunks/chunk_N.json` (청크별 개별 파일)
