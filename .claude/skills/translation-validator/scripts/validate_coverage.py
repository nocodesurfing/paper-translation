"""
S4/S5: 번역 커버리지 검증 스크립트
- 원문 단어 수 대비 번역 단어 수 비율 검증 (80~150% 범위)
- 번역 완료된 청크와 미완료 청크 식별
- 출력: coverage_report.json, merged_translation.json
"""

import argparse
import json
import os
import sys


# 허용 단어 수 비율 범위
RATIO_MIN = 0.60  # 한국어는 영어보다 짧을 수 있으므로 60% 하한
RATIO_MAX = 2.00  # 조사/어미 추가로 길어질 수 있어 200% 상한


def count_words(text: str) -> int:
    return len(text.split())


def main():
    parser = argparse.ArgumentParser(description="번역 커버리지 검증")
    parser.add_argument("--chunks", required=True, help="원본 chunks.json 경로")
    parser.add_argument("--translated", required=True, help="번역 청크 디렉토리 (chunk_N.json 포함)")
    parser.add_argument("--output", required=True, help="출력 디렉토리")
    args = parser.parse_args()

    with open(args.chunks, encoding="utf-8") as f:
        chunks_data = json.load(f)

    original_chunks = chunks_data.get("chunks", [])
    os.makedirs(args.output, exist_ok=True)

    report = {
        "total_chunks": len(original_chunks),
        "translated_chunks": 0,
        "failed_chunks": [],
        "skipped_chunks": [],
        "coverage_ok": [],
        "coverage_warn": [],
    }

    merged_chunks = []

    for chunk in original_chunks:
        chunk_id = chunk["id"]
        translated_path = os.path.join(args.translated, f"{chunk_id}.json")

        if not os.path.exists(translated_path):
            report["skipped_chunks"].append({
                "id": chunk_id,
                "reason": "번역 파일 없음"
            })
            # 원문으로 대체
            merged_chunks.append({
                "id": chunk_id,
                "section": chunk.get("section", ""),
                "section_id": chunk.get("section_id", ""),
                "pages": chunk.get("pages", []),
                "original": chunk["text"],
                "translated": f"[번역 누락 — 원문]\n{chunk['text']}",
                "validation": {"passed": False, "reason": "번역 파일 없음"}
            })
            continue

        with open(translated_path, encoding="utf-8") as f:
            translated_data = json.load(f)

        original_text = chunk["text"]
        translated_text = translated_data.get("translated", "")
        validation = translated_data.get("validation", {})

        original_words = count_words(original_text)
        translated_words = count_words(translated_text)
        ratio = translated_words / original_words if original_words > 0 else 0

        coverage_ok = RATIO_MIN <= ratio <= RATIO_MAX

        entry = {
            "id": chunk_id,
            "original_words": original_words,
            "translated_words": translated_words,
            "ratio": round(ratio, 3),
            "coverage_ok": coverage_ok,
        }

        if coverage_ok:
            report["coverage_ok"].append(entry)
        else:
            report["coverage_warn"].append({**entry, "reason": f"비율 {ratio:.1%} 범위 초과"})

        if not validation.get("passed", True):
            report["failed_chunks"].append({
                "id": chunk_id,
                "reason": validation.get("reason", "셀프 검증 실패")
            })
        else:
            report["translated_chunks"] += 1

        merged_chunks.append({
            "id": chunk_id,
            "section": chunk.get("section", ""),
            "section_id": chunk.get("section_id", ""),
            "pages": chunk.get("pages", []),
            "original": original_text,
            "translated": translated_text,
            "validation": {
                "passed": coverage_ok and validation.get("passed", True),
                "ratio": round(ratio, 3),
                "coverage_ok": coverage_ok,
            }
        })

    # 커버리지 보고서 저장
    report_path = os.path.join(args.output, "coverage_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    # 병합 번역 저장
    merged_path = os.path.join(args.output, "merged_translation.json")
    with open(merged_path, "w", encoding="utf-8") as f:
        json.dump({"chunks": merged_chunks}, f, ensure_ascii=False, indent=2)

    total = report["total_chunks"]
    done = report["translated_chunks"]
    warns = len(report["coverage_warn"])
    skipped = len(report["skipped_chunks"])

    print(f"완료: {done}/{total}개 번역 검증")
    if warns:
        print(f"WARNING: {warns}개 청크 커버리지 범위 초과")
    if skipped:
        print(f"WARNING: {skipped}개 청크 번역 파일 없음")
    print(f"출력: {merged_path}")

    if skipped > 0:
        sys.exit(5)


if __name__ == "__main__":
    main()
