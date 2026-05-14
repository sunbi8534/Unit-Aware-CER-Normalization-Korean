"""
Unit-Aware CER Evaluation CLI.

Usage:
    # txt 파일 기반 평가
    python evaluate.py --ref <ref_file> --hyp <hyp_file> [--no-normalize] [--verbose]
    python evaluate.py --ref-text "reference" --hyp-text "hypothesis" [--no-normalize]

    # JSONL 파일 기반 평가
    python evaluate.py --gt-jsonl <gt.jsonl> --pred-jsonl <pred.jsonl> [--verbose]
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Dict, List, Tuple

from cer import corpus_cer


def load_lines(path: str) -> List[str]:
    with open(path, "r", encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip()]


def load_jsonl(path: str) -> List[dict]:
    records = []
    with open(path, "r", encoding="utf-8") as f:
        for line_num, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as e:
                print(
                    f"Error: {path}:{line_num} JSON 파싱 실패 - {e}",
                    file=sys.stderr,
                )
                sys.exit(1)
    return records


def match_jsonl_pairs(
    gt_records: List[dict], pred_records: List[dict]
) -> Tuple[List[str], List[str], List[str]]:
    """
    ground_truth와 prediction JSONL을 id로 매칭.

    Returns:
        (ids, refs, hyps) 튜플
    """
    gt_map: Dict[str, str] = {}
    for rec in gt_records:
        if "id" not in rec or "ground_truth" not in rec:
            print(
                "Error: ground truth JSONL의 각 항목에 'id'와 'ground_truth' 필드가 필요합니다.",
                file=sys.stderr,
            )
            sys.exit(1)
        gt_map[str(rec["id"])] = str(rec["ground_truth"])

    pred_map: Dict[str, str] = {}
    for rec in pred_records:
        if "id" not in rec or "pred_text" not in rec:
            print(
                "Error: prediction JSONL의 각 항목에 'id'와 'pred_text' 필드가 필요합니다.",
                file=sys.stderr,
            )
            sys.exit(1)
        pred_map[str(rec["id"])] = str(rec["pred_text"])

    matched_ids = sorted(set(gt_map.keys()) & set(pred_map.keys()))

    gt_only = set(gt_map.keys()) - set(pred_map.keys())
    pred_only = set(pred_map.keys()) - set(gt_map.keys())

    if gt_only:
        print(
            f"Warning: ground truth에만 존재하는 id {len(gt_only)}개 (평가에서 제외)",
            file=sys.stderr,
        )
    if pred_only:
        print(
            f"Warning: prediction에만 존재하는 id {len(pred_only)}개 (평가에서 제외)",
            file=sys.stderr,
        )

    if not matched_ids:
        print("Error: 매칭되는 id가 없습니다.", file=sys.stderr)
        sys.exit(1)

    ids = matched_ids
    refs = [gt_map[i] for i in ids]
    hyps = [pred_map[i] for i in ids]

    return ids, refs, hyps


def print_detail_table(details: List[dict], mode_label: str) -> None:
    has_ids = "id" in details[0] if details else False

    print(f"\n{'='*80}")
    print(f"  Evaluation Mode: {mode_label}")
    print(f"{'='*80}")

    if has_ids:
        print(
            f"{'#':>4}  {'ID':<10} {'Reference':<18} {'Hypothesis':<18} "
            f"{'Edit Dist':>9} {'Ref Len':>7} {'CER':>8}"
        )
    else:
        print(
            f"{'#':>4}  {'Reference':<20} {'Hypothesis':<20} "
            f"{'Edit Dist':>9} {'Ref Len':>7} {'CER':>8}"
        )
    print(f"{'-'*80}")

    for i, d in enumerate(details, 1):
        cer_str = f"{d['cer']:.2%}" if d["ref_length"] > 0 else "N/A"
        if has_ids:
            id_display = str(d["id"])[:8] + ".." if len(str(d["id"])) > 10 else str(d["id"])
            ref_display = d["reference"][:16] + ".." if len(d["reference"]) > 18 else d["reference"]
            hyp_display = d["hypothesis"][:16] + ".." if len(d["hypothesis"]) > 18 else d["hypothesis"]
            print(
                f"{i:>4}  {id_display:<10} {ref_display:<18} {hyp_display:<18} "
                f"{d['edit_distance']:>9} {d['ref_length']:>7} {cer_str:>8}"
            )
        else:
            ref_display = d["reference"][:18] + ".." if len(d["reference"]) > 20 else d["reference"]
            hyp_display = d["hypothesis"][:18] + ".." if len(d["hypothesis"]) > 20 else d["hypothesis"]
            print(
                f"{i:>4}  {ref_display:<20} {hyp_display:<20} "
                f"{d['edit_distance']:>9} {d['ref_length']:>7} {cer_str:>8}"
            )

    print(f"{'-'*80}")


def print_summary(result: dict, label: str) -> None:
    print(f"\n{'='*50}")
    print(f"  {label}")
    print(f"{'='*50}")
    print(f"  CER              : {result['cer']:.4%}")
    print(f"  Total Distance   : {result['total_distance']}")
    print(f"  Total Ref Length : {result['total_ref_length']}")
    print(f"  Sentences        : {result['num_sentences']}")
    print(f"{'='*50}")


def main():
    parser = argparse.ArgumentParser(
        description="Unit-Aware CER Normalization for Korean ASR Evaluation",
    )

    # --- 입력 모드 ---
    input_group = parser.add_mutually_exclusive_group(required=True)
    input_group.add_argument("--ref", type=str, help="Reference 파일 경로 (한 줄에 한 문장)")
    input_group.add_argument("--ref-text", type=str, help="단일 reference 문자열")
    input_group.add_argument("--gt-jsonl", type=str, help="Ground truth JSONL 파일 (id, ground_truth)")

    parser.add_argument("--hyp", type=str, help="Hypothesis 파일 경로 (한 줄에 한 문장)")
    parser.add_argument("--hyp-text", type=str, help="단일 hypothesis 문자열")
    parser.add_argument("--pred-jsonl", type=str, help="Prediction JSONL 파일 (id, pred_text)")

    # --- 평가 옵션 ---
    parser.add_argument(
        "--no-normalize",
        action="store_true",
        help="Normalization 없이 기존 CER 방식으로 평가",
    )
    parser.add_argument("--verbose", action="store_true", help="문장별 상세 결과 출력")
    parser.add_argument(
        "--compare",
        action="store_true",
        help="Conventional CER과 Unit-Aware CER 모두 출력",
    )
    parser.add_argument(
        "--output-jsonl",
        type=str,
        help="문장별 상세 결과를 JSONL 파일로 저장",
    )

    args = parser.parse_args()

    ids = None
    mode = "both"

    # ---- JSONL 모드 ----
    if args.gt_jsonl:
        if not args.pred_jsonl:
            parser.error("--gt-jsonl 사용 시 --pred-jsonl도 지정해야 합니다.")

        gt_records = load_jsonl(args.gt_jsonl)
        pred_records = load_jsonl(args.pred_jsonl)
        ids, refs, hyps = match_jsonl_pairs(gt_records, pred_records)
        mode = "gt_only"

        print(f"  JSONL 모드: {len(ids)}개 문장 매칭됨")

    # ---- txt 파일 모드 ----
    elif args.ref:
        if not args.hyp:
            parser.error("--ref 사용 시 --hyp도 지정해야 합니다.")
        refs = load_lines(args.ref)
        hyps = load_lines(args.hyp)
        if len(refs) != len(hyps):
            print(
                f"Error: Reference ({len(refs)}줄)와 Hypothesis ({len(hyps)}줄)의 줄 수가 다릅니다.",
                file=sys.stderr,
            )
            sys.exit(1)

    # ---- 단일 문장 모드 ----
    else:
        if not args.hyp_text:
            parser.error("--ref-text 사용 시 --hyp-text도 지정해야 합니다.")
        refs = [args.ref_text]
        hyps = [args.hyp_text]

    # ---- 평가 실행 ----
    if args.compare:
        conv_result = corpus_cer(refs, hyps, use_normalization=False, ids=ids)
        norm_result = corpus_cer(refs, hyps, use_normalization=True, mode=mode, ids=ids)

        if args.verbose:
            print_detail_table(conv_result["details"], "Conventional CER")
            print_detail_table(norm_result["details"], "Unit-Aware CER (GT-only)" if mode == "gt_only" else "Unit-Aware CER")

        print(f"\n{'='*50}")
        print(f"  Corpus-level CER Comparison")
        print(f"{'='*50}")
        print(f"  Conventional CER : {conv_result['cer']:.4%}")
        print(f"  Unit-Aware CER   : {norm_result['cer']:.4%}")
        print(f"  Sentences        : {conv_result['num_sentences']}")
        print(f"{'='*50}")

        if args.output_jsonl:
            _save_details_jsonl(norm_result["details"], args.output_jsonl)
    else:
        use_norm = not args.no_normalize
        result = corpus_cer(refs, hyps, use_normalization=use_norm, mode=mode, ids=ids)

        label = "Conventional CER"
        if use_norm:
            label = "Unit-Aware CER (GT-only)" if mode == "gt_only" else "Unit-Aware CER"

        if args.verbose:
            print_detail_table(result["details"], label)

        print_summary(result, f"{label} Result")

        if args.output_jsonl:
            _save_details_jsonl(result["details"], args.output_jsonl)


def _save_details_jsonl(details: List[dict], path: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for d in details:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    print(f"\n  상세 결과 저장: {path}")


if __name__ == "__main__":
    main()
