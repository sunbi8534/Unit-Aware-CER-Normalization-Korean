# Unit-Aware CER Normalization for Korean ASR Evaluation

한국어 음성인식(ASR) 시스템의 공정한 평가를 위한 **Unit-Aware CER Normalization** 프레임워크입니다.

기존 Character Error Rate(CER) 계산은 한국어의 숫자 표현 방식 차이, 띄어쓰기 불일치, 문장부호 차이로 인해 실제 음성인식 성능보다 과도한 오류율을 산출할 수 있습니다. 본 프레임워크는 한국어의 언어적 특성을 반영한 정규화 파이프라인을 통해 이 문제를 해결합니다.

## Normalization Pipeline

| 단계 | 내용 | 예시 |
|------|------|------|
| 1. Punctuation Removal | 문장부호 및 특수문자 제거 | `안녕하세요!` → `안녕하세요` |
| 2. Space Removal | 모든 공백 제거 | `감사 합니다` → `감사합니다` |
| 3. Unit-Aware Number Variant Matching | 단위어 기반 숫자 variant 생성 | `3잔` ↔ `세잔` |

## 단위어 분류 기준

단위어 분류는 `units/` 폴더의 txt 파일로 관리됩니다. 필요에 따라 자유롭게 수정할 수 있습니다.

```
units/
├── sino_korean_units.txt     # 한자어 수사 단위어
└── native_korean_units.txt   # 고유어 수사 단위어
```

각 파일은 한 줄에 하나의 단위어를 작성하며, `#`으로 시작하는 주석과 빈 줄은 무시됩니다.

### Sino-Korean Units (`units/sino_korean_units.txt`)

한자어 수사만 허용되는 단위어입니다. 화폐, 날짜 등 명확히 한자어 수사만 쓰이는 경우만 포함합니다.

| 단위어 | 예시 |
|--------|------|
| 원, 년, 월, 일, 분, 초, 퍼센트 | `30만원` ↔ `삼십만원` |
| 호, 층, 도, 세 | `3층` ↔ `삼층` |
| 미터, 킬로미터, 그램, 킬로그램, 리터 등 | `100미터` ↔ `백미터` |

### Native Korean Units (`units/native_korean_units.txt`)

고유어 수사만 허용되는 단위어입니다 (n ≤ 10). 명확히 고유어 수사만 쓰이는 경우만 포함합니다.

| 단위어 | 예시 |
|--------|------|
| 잔, 병, 사람, 벌, 개, 마리, 대 | `3잔` ↔ `세잔` |
| 살, 시간 | `5시간` ↔ `다섯시간` |
| 송이, 그루, 켤레, 자루, 척, 쌍 등 | `2마리` ↔ `두마리` |

### 양쪽 모두 자연스러운 단위어

번, 명, 장, 권, 시 등 한자어/고유어 수사가 모두 자연스럽게 사용되는 단위어는 어느 목록에도 포함하지 않습니다. 이 경우 숫자 variant matching이 적용되지 않으며, 표기 차이는 그대로 CER에 반영됩니다.

| 단위어 | 한자어 예시 | 고유어 예시 | 분류 |
|--------|------------|------------|------|
| 번 | 삼번 | 세번 | 양쪽 모두 자연스러움 → 미포함 |
| 명 | 오명 | 다섯명 | 양쪽 모두 자연스러움 → 미포함 |
| 시 | 삼시 | 세시 | 양쪽 모두 자연스러움 → 미포함 |

### 단위어 수정 방법

txt 파일을 직접 편집하면 됩니다. 예를 들어 "명"을 고유어 수사 단위어로 추가하고 싶다면:

```bash
# units/native_korean_units.txt 에 한 줄 추가
echo "명" >> units/native_korean_units.txt
```

Python API에서 런타임 중 반영이 필요하다면:

```python
from normalizer import reload_units
reload_units()  # txt 파일 변경사항 즉시 반영
```

### 배수 접미사 처리 (만, 억, 조)

숫자와 단위어 사이에 배수 접미사(만, 억, 조)가 있는 경우, 항상 한자어 수사만 허용됩니다.

| Reference | Hypothesis | Proposed CER | 이유 |
|-----------|------------|:------------:|------|
| `30만원` | `삼십만원` | 0% | 한자어 수사 허용 |
| `30만원` | `서른만원` | >0% | 고유어 수사 비허용 (언어 규칙 위반) |

## 설치

Python 3.7 이상이 필요합니다. 외부 의존성은 없습니다.

```bash
git clone https://github.com/your-repo/Unit-Aware-CER-Normalization-Korean.git
cd Unit-Aware-CER-Normalization-Korean
```

## 사용법

### JSONL 파일 기반 평가 (권장)

Ground truth JSONL과 Prediction JSONL을 준비합니다. 두 파일은 `id`로 매칭됩니다.

**Ground truth JSONL 형식** (`id`, `ground_truth` 필드):

```json
{"id": "utt_001", "ground_truth": "3잔 주세요"}
{"id": "utt_002", "ground_truth": "30만원입니다"}
```

**Prediction JSONL 형식** (`id`, `pred_text` 필드):

```json
{"id": "utt_001", "pred_text": "세잔 주세요"}
{"id": "utt_002", "pred_text": "삼십만원입니다"}
```

**JSONL 모드 평가 규칙:**

| Ground Truth | Prediction | 동작 |
|---|---|---|
| 숫자 표기 (`3잔`) | 한국어 표기 (`세잔`) | GT의 variant를 생성하여 매칭 → CER 0% |
| 숫자 표기 (`3잔`) | 숫자 표기 (`3잔`) | 그대로 비교 → CER 0% |
| 한국어 표기 (`삼십만원`) | 한국어 표기 (`삼십만원`) | 그대로 비교 → CER 0% |
| 숫자 표기 (`30만원`) | 잘못된 표기 (`서른만원`) | GT의 variant에 포함 안됨 → CER >0% |

```bash
# Unit-Aware CER 평가 (문장별 상세 결과 포함)
python3 evaluate.py --gt-jsonl examples/ground_truth.jsonl --pred-jsonl examples/predictions.jsonl --verbose

# --compare: Conventional CER과 Unit-Aware CER을 나란히 비교 출력
python3 evaluate.py --gt-jsonl examples/ground_truth.jsonl --pred-jsonl examples/predictions.jsonl --compare --verbose

# 상세 결과를 JSONL 파일로 저장
python3 evaluate.py --gt-jsonl examples/ground_truth.jsonl --pred-jsonl examples/predictions.jsonl --verbose --output-jsonl results.jsonl
```

### txt 파일 기반 평가

Reference 파일과 Hypothesis 파일을 준비합니다 (한 줄에 한 문장).

```bash
# Unit-Aware CER 평가
python3 evaluate.py --ref examples/ref.txt --hyp examples/hyp.txt --verbose

# Conventional CER과 Unit-Aware CER 비교
python3 evaluate.py --ref examples/ref.txt --hyp examples/hyp.txt --compare --verbose

# Conventional CER만 계산 (정규화 비적용)
python3 evaluate.py --ref examples/ref.txt --hyp examples/hyp.txt --no-normalize --verbose
```

### 단일 문장 평가

```bash
python3 evaluate.py --ref-text "3잔" --hyp-text "세잔" --compare
python3 evaluate.py --ref-text "30만원" --hyp-text "서른만원" --compare
```

### Python API 사용

```python
from cer import corpus_cer, unit_aware_cer, gt_aware_cer
from normalizer import generate_variants, normalize

# GT-only 단방향 평가 (JSONL 모드와 동일한 로직)
edit_dist, ref_len = gt_aware_cer("3잔", "세잔")
print(f"Edit Distance: {edit_dist}, Ref Length: {ref_len}")  # 0, 2

# 양방향 variant matching 평가
edit_dist, ref_len = unit_aware_cer("3잔", "세잔")
print(f"Edit Distance: {edit_dist}, Ref Length: {ref_len}")  # 0, 2

# Corpus-level 평가 (GT-only 모드)
refs = ["3잔", "30만원", "감사합니다"]
hyps = ["세잔", "삼십만원", "감사 합니다"]
result = corpus_cer(refs, hyps, use_normalization=True, mode="gt_only")
print(f"CER: {result['cer']:.2%}")  # 0.00%

# Variant 확인
print(generate_variants("3잔"))    # ['3잔', '세잔']
print(generate_variants("30만원"))  # ['30만원', '삼십만원']
```

## CER 계산 방식

Corpus-level micro-average 방식으로 계산됩니다:

```
CER = Σ d(rᵢ, hᵢ) / Σ |rᵢ|
```

여기서 `d(rᵢ, hᵢ)`는 reference와 hypothesis 간의 Levenshtein edit distance, `|rᵢ|`는 reference 길이입니다.

Unit-Aware CER에서는 가능한 variant 조합 중 최소 edit distance를 선택합니다:

```
(rᵢ, hᵢ) = argmin         d(r, h)
            (r,h) ∈ V(rᵢ) × V(hᵢ)
```

여기서 `V(·)`는 unit-aware normalization을 통해 생성된 valid variant 집합입니다.

## 프로젝트 구조

```
.
├── normalizer.py       # 정규화 파이프라인 (Punctuation/Space Removal, Variant Matching)
├── cer.py              # CER 계산 (Levenshtein distance, corpus-level micro-average)
├── evaluate.py         # CLI 인터페이스 (txt / JSONL 모드)
├── units/
│   ├── sino_korean_units.txt     # 한자어 수사 단위어 (편집 가능)
│   └── native_korean_units.txt   # 고유어 수사 단위어 (편집 가능)
├── examples/
│   ├── ground_truth.jsonl        # 예제 ground truth JSONL
│   ├── predictions.jsonl         # 예제 prediction JSONL
│   ├── ref.txt                   # 예제 reference (txt)
│   └── hyp.txt                   # 예제 hypothesis (txt)
├── requirements.txt
└── README.md
```

## 참고 논문

> 장민호, 윤지원. "한국어 음성인식을 위한 Unit-Aware CER Normalization 평가 규칙." 대한전자공학회, 2026.

## License

MIT License
