"""
S5: 용어 일관성 체크 스크립트
- 번역된 청크들 간에 동일 원문 용어가 다르게 번역된 경우 탐지
- 용어집(glossary)과 비교하여 불일치 목록 생성
- 출력: terminology_report.json
"""

import argparse
import json
import os
import re
import sys
from collections import defaultdict


def load_glossary(glossary_path: str) -> dict:
    """
    terminology_glossary.md 파일에서 용어 매핑을 읽는다.
    형식: | 영문 용어 | 한국어 번역 | (메모) |
    """
    glossary = {}
    if not glossary_path or not os.path.exists(glossary_path):
        return glossary

    with open(glossary_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line.startswith("|") or "---" in line:
                continue
            parts = [p.strip() for p in line.strip("|").split("|")]
            if len(parts) >= 2:
                eng = parts[0].strip()
                kor = parts[1].strip()
                if eng and kor and eng.lower() not in ("영문 용어", "english", "term"):
                    glossary[eng.lower()] = kor

    return glossary


def extract_parenthetical_terms(text: str) -> dict:
    """
    번역 텍스트에서 '한국어(영문)' 패턴을 추출하여 영→한 매핑을 구성한다.
    예: '재현성(reproducibility)' → {'reproducibility': '재현성'}
    """
    pattern = r'([가-힣]+[가-힣\s]*)\(([A-Za-z][A-Za-z\s\-]+)\)'
    matches = re.findall(pattern, text)
    return {eng.strip().lower(): kor.strip() for kor, eng in matches}


def main():
    parser = argparse.ArgumentParser(description="용어 일관성 체크")
    parser.add_argument("--translated", required=True, help="번역 청크 디렉토리 또는 merged_translation.json")
    parser.add_argument("--glossary", default="", help="용어집 경로 (선택)")
    parser.add_argument("--output", required=True, help="출력 파일 경로 (terminology_report.json)")
    args = parser.parse_args()

    # 입력 경로가 파일이면 merged_translation.json, 디렉토리면 chunk_N.json 파일들
    chunks = []
    if os.path.isfile(args.translated):
        with open(args.translated, encoding="utf-8") as f:
            data = json.load(f)
        chunks = data.get("chunks", [])
    elif os.path.isdir(args.translated):
        for fname in sorted(os.listdir(args.translated)):
            if fname.startswith("chunk_") and fname.endswith(".json"):
                with open(os.path.join(args.translated, fname), encoding="utf-8") as f:
                    chunks.append(json.load(f))
    else:
        print(f"ERROR: 경로가 없습니다: {args.translated}", file=sys.stderr)
        sys.exit(1)

    glossary = load_glossary(args.glossary)

    # 청크별 용어 추출 및 집계
    term_translations: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))

    for chunk in chunks:
        chunk_id = chunk.get("id", "unknown")
        translated = chunk.get("translated", "")
        term_map = extract_parenthetical_terms(translated)
        for eng, kor in term_map.items():
            term_translations[eng][kor].append(chunk_id)

    # 불일치 탐지
    inconsistencies = []
    for eng_term, kor_variants in term_translations.items():
        if len(kor_variants) > 1:
            # 여러 한국어 번역이 존재 — 불일치
            glossary_term = glossary.get(eng_term, "")
            inconsistencies.append({
                "english_term": eng_term,
                "translations": {k: v for k, v in kor_variants.items()},
                "glossary_preferred": glossary_term,
                "recommendation": glossary_term if glossary_term else max(kor_variants, key=lambda k: len(kor_variants[k]))
            })

    # 용어집 검증 (용어집에 있는 용어가 다르게 번역된 경우)
    glossary_violations = []
    for eng_term, preferred_kor in glossary.items():
        if eng_term in term_translations:
            for used_kor, chunk_ids in term_translations[eng_term].items():
                if used_kor != preferred_kor:
                    glossary_violations.append({
                        "english_term": eng_term,
                        "used_translation": used_kor,
                        "preferred_translation": preferred_kor,
                        "affected_chunks": chunk_ids
                    })

    report = {
        "total_terms_found": len(term_translations),
        "inconsistencies": inconsistencies,
        "glossary_violations": glossary_violations,
        "all_term_mappings": {
            eng: {kor: ids for kor, ids in variants.items()}
            for eng, variants in term_translations.items()
        }
    }

    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    n_inconsist = len(inconsistencies)
    n_violations = len(glossary_violations)
    print(f"완료: 용어 {len(term_translations)}개 검토")
    if n_inconsist:
        print(f"불일치 발견: {n_inconsist}건 (메인 에이전트가 권장 번역으로 통일 필요)")
    if n_violations:
        print(f"용어집 위반: {n_violations}건")
    print(f"출력: {args.output}")


if __name__ == "__main__":
    main()
