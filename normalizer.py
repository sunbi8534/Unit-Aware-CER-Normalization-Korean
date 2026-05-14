"""
Unit-Aware CER Normalization for Korean ASR Evaluation.

Normalization pipeline:
  1. Punctuation Removal
  2. Space Removal
  3. Unit-Aware Number Variant Matching

단위어 분류는 units/ 폴더의 txt 파일에서 로드합니다.
  - units/sino_korean_units.txt   → 한자어 수사 단위어
  - units/native_korean_units.txt → 고유어 수사 단위어
"""

from __future__ import annotations

import os
import re
from itertools import product
from typing import List, Optional, Set, Tuple

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_UNITS_DIR = os.path.join(_BASE_DIR, "units")

# ---------------------------------------------------------------------------
# 한자어 수사 (Sino-Korean numerals)
# ---------------------------------------------------------------------------
SINO_KOREAN = {
    0: "영",
    1: "일",
    2: "이",
    3: "삼",
    4: "사",
    5: "오",
    6: "육",
    7: "칠",
    8: "팔",
    9: "구",
    10: "십",
    100: "백",
    1000: "천",
    10000: "만",
    100000000: "억",
    1000000000000: "조",
}

# ---------------------------------------------------------------------------
# 고유어 수사 (Native Korean numerals, 1–10 only)
# ---------------------------------------------------------------------------
NATIVE_KOREAN_COUNTER = {
    1: "한",
    2: "두",
    3: "세",
    4: "네",
    5: "다섯",
    6: "여섯",
    7: "일곱",
    8: "여덟",
    9: "아홉",
    10: "열",
}

# ---------------------------------------------------------------------------
# 배수 접미사 (Multiplier suffixes: 만, 억, 조)
# ---------------------------------------------------------------------------
MULTIPLIER_SUFFIXES = ["만", "억", "조"]


# ---------------------------------------------------------------------------
# 단위어 파일 로드
# ---------------------------------------------------------------------------
def _load_units_from_file(filename: str) -> List[str]:
    """txt 파일에서 단위어 목록을 로드. '#' 주석과 빈 줄은 무시."""
    filepath = os.path.join(_UNITS_DIR, filename)
    units = []
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    units.append(line)
    except FileNotFoundError:
        pass
    return units


def load_unit_config() -> Tuple[List[str], List[str]]:
    """
    units/ 폴더에서 단위어 분류 파일을 로드합니다.

    Returns:
        (sino_korean_units, native_korean_units) 튜플
    """
    sino = _load_units_from_file("sino_korean_units.txt")
    native = _load_units_from_file("native_korean_units.txt")
    return sino, native


# 모듈 로드 시 단위어 파일 읽기
SINO_KOREAN_UNITS, NATIVE_KOREAN_UNITS = load_unit_config()


# ---------------------------------------------------------------------------
# 숫자 변환 함수
# ---------------------------------------------------------------------------
def _number_to_sino_korean(n: int) -> str:
    """Arabic numeral → 한자어 수사 문자열 변환."""
    if n == 0:
        return SINO_KOREAN[0]

    result = []
    units = [
        (1000000000000, "조"),
        (100000000, "억"),
        (10000, "만"),
        (1000, "천"),
        (100, "백"),
        (10, "십"),
    ]

    for value, name in units:
        digit = n // value
        if digit > 0:
            if digit == 1 and value >= 10:
                result.append(name)
            else:
                if digit >= 10:
                    result.append(_number_to_sino_korean(digit))
                else:
                    result.append(SINO_KOREAN[digit])
                result.append(name)
            n %= value

    if n > 0:
        result.append(SINO_KOREAN[n])

    return "".join(result)


def _number_to_native_korean(n: int) -> Optional[str]:
    """Arabic numeral → 고유어 수사 문자열 변환 (1–10 범위만 허용)."""
    if 1 <= n <= 10:
        return NATIVE_KOREAN_COUNTER[n]
    return None


# ---------------------------------------------------------------------------
# 정규식 패턴 빌드 (단위어 목록 기반으로 동적 생성)
# ---------------------------------------------------------------------------
def _build_pattern(
    sino_units: List[str], native_units: List[str]
) -> re.Pattern:
    """단위어 목록을 기반으로 숫자+단위어 매칭 정규식을 빌드."""
    all_units = sorted(
        set(sino_units + native_units),
        key=len,
        reverse=True,
    )
    if not all_units:
        return re.compile(r"(?!)")  # 매칭 불가능 패턴

    unit_group = "|".join(re.escape(u) for u in all_units)
    mult_group = "|".join(re.escape(m) for m in MULTIPLIER_SUFFIXES)
    return re.compile(
        r"(\d+)(" + mult_group + r")?(" + unit_group + r")"
    )


_NUM_UNIT_PATTERN = _build_pattern(SINO_KOREAN_UNITS, NATIVE_KOREAN_UNITS)


def reload_units() -> None:
    """
    단위어 파일을 다시 로드하고 정규식 패턴을 재빌드합니다.
    txt 파일 수정 후 런타임에서 반영하고 싶을 때 호출하세요.
    """
    global SINO_KOREAN_UNITS, NATIVE_KOREAN_UNITS, _NUM_UNIT_PATTERN
    SINO_KOREAN_UNITS, NATIVE_KOREAN_UNITS = load_unit_config()
    _NUM_UNIT_PATTERN = _build_pattern(SINO_KOREAN_UNITS, NATIVE_KOREAN_UNITS)


# ---------------------------------------------------------------------------
# Variant 생성
# ---------------------------------------------------------------------------
def _classify_unit(unit: str) -> str:
    """단위어를 sino / native / both 로 분류."""
    is_sino = unit in SINO_KOREAN_UNITS
    is_native = unit in NATIVE_KOREAN_UNITS
    if is_sino and is_native:
        return "both"
    if is_sino:
        return "sino"
    if is_native:
        return "native"
    return "unknown"


def _generate_number_variants(
    num_str: str, multiplier: Optional[str], unit: str
) -> List[str]:
    """
    숫자+(배수접미사)+단위어 조합에 대해 허용 가능한 variant 목록 반환.

    - 배수접미사가 있으면 항상 한자어 수사만 허용 (만, 억, 조는 한자어 체계)
    - Sino-Korean unit → 아라비아 숫자 원본 + 한자어 수사 variant
    - Native Korean unit → 아라비아 숫자 원본 + 고유어 수사 variant (n ≤ 10)
    - Both → 두 체계 모두 허용
    """
    n = int(num_str)
    mult = multiplier or ""
    original = num_str + mult + unit
    variants = {original}

    if multiplier:
        sino = _number_to_sino_korean(n)
        variants.add(sino + mult + unit)
    else:
        unit_type = _classify_unit(unit)

        if unit_type in ("sino", "both"):
            sino = _number_to_sino_korean(n)
            variants.add(sino + unit)

        if unit_type in ("native", "both"):
            native = _number_to_native_korean(n)
            if native is not None:
                variants.add(native + unit)

    return list(variants)


def _expand_variants(text: str) -> List[str]:
    """
    텍스트 내의 모든 숫자+(배수접미사)+단위어 패턴에 대해 variant 조합을 생성.
    반환값은 가능한 모든 variant 문자열의 리스트.
    """
    matches = list(_NUM_UNIT_PATTERN.finditer(text))

    if not matches:
        return [text]

    segments: List[Tuple[int, int, List[str]]] = []
    for m in matches:
        num_str = m.group(1)
        multiplier = m.group(2)
        unit = m.group(3)
        variants = _generate_number_variants(num_str, multiplier, unit)
        segments.append((m.start(), m.end(), variants))

    results = []
    variant_lists = [seg[2] for seg in segments]

    for combo in product(*variant_lists):
        built = []
        prev_end = 0
        for (start, end, _), variant in zip(segments, combo):
            built.append(text[prev_end:start])
            built.append(variant)
            prev_end = end
        built.append(text[prev_end:])
        results.append("".join(built))

    return results


# ---------------------------------------------------------------------------
# Normalization Pipeline
# ---------------------------------------------------------------------------
_KEEP_RE = re.compile(r"[가-힣ㄱ-ㅎㅏ-ㅣa-zA-Z0-9]")


def remove_punctuation(text: str) -> str:
    """한글, 영문자, 숫자만 유지하고 나머지 제거."""
    return "".join(_KEEP_RE.findall(text))


def remove_spaces(text: str) -> str:
    """모든 공백 제거."""
    return re.sub(r"\s+", "", text)


def normalize(text: str) -> str:
    """Punctuation 제거 + Space 제거."""
    text = remove_punctuation(text)
    text = remove_spaces(text)
    return text


def generate_variants(text: str) -> List[str]:
    """정규화 후 unit-aware variant 생성."""
    normed = normalize(text)
    return _expand_variants(normed)
