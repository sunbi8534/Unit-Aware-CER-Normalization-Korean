"""
CER (Character Error Rate) computation with Unit-Aware Normalization.

Supports:
  - Conventional CER (raw character-level edit distance)
  - Unit-Aware CER (minimum CER across linguistically valid variants)
  - GT-only Unit-Aware CER (ground truth에만 variant 생성)
  - Corpus-level micro-average CER
"""

from __future__ import annotations

import re
from itertools import product
from typing import List, Tuple

from normalizer import generate_variants, normalize


def levenshtein_distance(ref: str, hyp: str) -> int:
    """Levenshtein edit distance between two strings."""
    n, m = len(ref), len(hyp)
    dp = list(range(m + 1))

    for i in range(1, n + 1):
        prev = dp[0]
        dp[0] = i
        for j in range(1, m + 1):
            temp = dp[j]
            if ref[i - 1] == hyp[j - 1]:
                dp[j] = prev
            else:
                dp[j] = 1 + min(prev, dp[j], dp[j - 1])
            prev = temp

    return dp[m]


def cer_single(ref: str, hyp: str) -> Tuple[int, int]:
    """
    단일 문장 쌍의 (edit_distance, ref_length) 반환.
    ref가 빈 문자열이면 (hyp 길이, 0) 반환.
    """
    d = levenshtein_distance(ref, hyp)
    return d, len(ref)


def conventional_cer(ref: str, hyp: str) -> Tuple[int, int]:
    """기존 CER: 기본 정규화(공백/punctuation 제거) 후 비교. variant matching 미적용."""
    ref_normalized = normalize(ref)
    hyp_normalized = normalize(hyp)
    return cer_single(ref_normalized, hyp_normalized)


def unit_aware_cer(ref: str, hyp: str) -> Tuple[int, int]:
    """
    Unit-Aware CER: 정규화 + variant matching 적용.

    가능한 (ref_variant, hyp_variant) 조합 중 최소 edit distance를 선택.
    최소 edit distance를 달성하는 ref_variant 길이를 분모로 사용.
    """
    ref_variants = generate_variants(ref)
    hyp_variants = generate_variants(hyp)

    best_dist = float("inf")
    best_ref_len = 0

    for r, h in product(ref_variants, hyp_variants):
        d = levenshtein_distance(r, h)
        if d < best_dist:
            best_dist = d
            best_ref_len = len(r)

    return int(best_dist), best_ref_len


_HAS_DIGIT = re.compile(r"\d")


def _gt_has_digits(text: str) -> bool:
    """ground_truth 텍스트에 Arabic numeral이 포함되어 있는지 확인."""
    return bool(_HAS_DIGIT.search(text))


def gt_aware_cer(ref: str, hyp: str) -> Tuple[int, int]:
    """
    GT-only Unit-Aware CER: ground_truth에 숫자가 포함된 경우에만 variant 생성.

    - GT에 숫자가 있으면: GT의 variant들과 정규화된 hyp를 비교하여 최소 CER 선택
    - GT에 숫자가 없으면: 양쪽 모두 정규화만 하고 직접 비교
    """
    if _gt_has_digits(ref):
        ref_variants = generate_variants(ref)
        hyp_normalized = normalize(hyp)

        best_dist = float("inf")
        best_ref_len = 0

        for r in ref_variants:
            d = levenshtein_distance(r, hyp_normalized)
            if d < best_dist:
                best_dist = d
                best_ref_len = len(r)

        return int(best_dist), best_ref_len
    else:
        ref_normalized = normalize(ref)
        hyp_normalized = normalize(hyp)
        d = levenshtein_distance(ref_normalized, hyp_normalized)
        return d, len(ref_normalized)


def corpus_cer(
    refs: List[str],
    hyps: List[str],
    use_normalization: bool = True,
    mode: str = "both",
    ids: List[str] | None = None,
) -> dict:
    """
    Corpus-level micro-average CER.

    CER = Σ d(r_i, h_i) / Σ |r_i|

    Args:
        refs: reference 문장 리스트
        hyps: hypothesis 문장 리스트
        use_normalization: True이면 Unit-Aware CER, False이면 Conventional CER
        mode: variant 생성 방식
            - "both": ref, hyp 양쪽 모두 variant 생성 (기본값)
            - "gt_only": ground_truth(ref)에 숫자가 있을 때만 variant 생성
        ids: 각 문장 쌍의 ID 리스트 (JSONL 모드에서 사용)

    Returns:
        dict with keys: cer, total_distance, total_ref_length, details
    """
    assert len(refs) == len(hyps), "Reference와 Hypothesis 개수가 일치해야 합니다."

    total_dist = 0
    total_ref_len = 0
    details = []

    for i, (ref, hyp) in enumerate(zip(refs, hyps)):
        if use_normalization:
            if mode == "gt_only":
                d, r_len = gt_aware_cer(ref, hyp)
            else:
                d, r_len = unit_aware_cer(ref, hyp)
        else:
            d, r_len = conventional_cer(ref, hyp)

        total_dist += d
        total_ref_len += r_len
        detail = {
            "reference": ref,
            "hypothesis": hyp,
            "edit_distance": d,
            "ref_length": r_len,
            "cer": d / r_len if r_len > 0 else float("inf"),
        }
        if ids is not None:
            detail["id"] = ids[i]
        details.append(detail)

    cer_value = total_dist / total_ref_len if total_ref_len > 0 else float("inf")

    return {
        "cer": cer_value,
        "total_distance": total_dist,
        "total_ref_length": total_ref_len,
        "num_sentences": len(refs),
        "details": details,
    }
