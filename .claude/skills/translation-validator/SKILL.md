# translation-validator 스킬

## 역할

번역 커버리지 검증과 용어 일관성 체크를 수행한다.

## 스크립트 목록

| 스크립트 | 역할 | 사용 단계 |
|----------|------|-----------|
| `scripts/validate_coverage.py` | 번역 커버리지 검증 (단어 수 비율) | S4(청크별), S5(통합) |
| `scripts/check_terminology.py` | 용어 일관성 체크 및 불일치 목록 생성 | S5 |

## 의존성

```
pip install (표준 라이브러리만 사용)
```

## 실행 방법

```bash
# S4/S5: 커버리지 검증
python .claude/skills/translation-validator/scripts/validate_coverage.py \
  --chunks output/step3_chunks/chunks.json \
  --translated output/step4_translated/ \
  --output output/step5_merged/coverage_report.json

# S5: 용어 일관성 체크
python .claude/skills/translation-validator/scripts/check_terminology.py \
  --translated output/step4_translated/ \
  --glossary docs/terminology_glossary.md \
  --output output/step5_merged/terminology_report.json
```

## 출력 파일

- `output/step5_merged/coverage_report.json` — 청크별 커버리지 보고서
- `output/step5_merged/terminology_report.json` — 용어 불일치 목록
- `output/step5_merged/merged_translation.json` — 후처리 완료 최종 번역 데이터
