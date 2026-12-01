from lesson_io import finite_number
from result_checks import compare_results

REQUIRED_RULES = (
    'max_correct_drop',
    'max_flips',
    'max_weight_ratio',
    'max_cjk',
    'slo_ttft',
    'slo_itl',
)


def evaluate_gate(base, candidate, rules):
    """통과하면 {'ok': True, 'reasons': []}, 실패하면 이유 목록을 반환합니다.

    비교 불가, 요청 실패/누락, 정답 감소, flip, 가중치/언어/응답 시간 기준을 검사합니다.
    빠진 측정값을 0으로 바꾸지 않습니다. 이번 단계는 파일을 변경하지 않습니다.
    """
    reasons = []

    if not isinstance(rules, dict):
        return {'ok': False, 'reasons': ['rules가 사전(dict) 형식이 아닙니다.']}

    for key in REQUIRED_RULES:
        if key not in rules or not finite_number(rules[key]):
            reasons.append(f'기준값 누락 또는 오류: {key}')

    if not isinstance(base, dict) or not isinstance(candidate, dict):
        reasons.append('원본 또는 후보 데이터가 사전(dict) 형식이 아닙니다.')
        return {'ok': False, 'reasons': reasons}

    if reasons:
        return {'ok': False, 'reasons': reasons}

    # 1. 조건/문항 비교 및 정답 감소 / flip 검사
    comp = compare_results(base, candidate)
    if not comp['comparable']:
        reasons.extend(comp['reasons'])
    else:
        correct_drop = comp['base_correct'] - comp['candidate_correct']
        if correct_drop > rules['max_correct_drop']:
            reasons.append(
                f"정답 감소 허용 초과: 감소={correct_drop}, 허용={rules['max_correct_drop']}"
            )
        flip_count = len(comp['flips'])
        if flip_count > rules['max_flips']:
            reasons.append(
                f"맞음→틀림 문항 수 초과: {flip_count}개 {comp['flips']}, 허용={rules['max_flips']}"
            )

    # 2. 요청 실패 / 누락 검사 (원본 & 후보)
    for label, record in (('원본', base), ('후보', candidate)):
        if '요청 실패' not in record or not finite_number(record['요청 실패']):
            reasons.append(f'{label} 요청 실패 측정값 누락 또는 오류')
        elif record['요청 실패'] < 0:
            reasons.append(f"{label} 요청 실패 값 오류(음수): {record['요청 실패']}")
        elif record['요청 실패'] > 0:
            reasons.append(f"{label} 요청 실패 발생: {record['요청 실패']}")

    # 3. 가중치 비율 검사
    base_startup = base.get('startup')
    cand_startup = candidate.get('startup')
    base_w = base_startup.get('weights_gib') if isinstance(base_startup, dict) else None
    cand_w = cand_startup.get('weights_gib') if isinstance(cand_startup, dict) else None

    weight_valid = True
    if not isinstance(base_startup, dict) or 'weights_gib' not in base_startup or not finite_number(base_w):
        reasons.append('원본 weights_gib 측정값 누락 또는 오류')
        weight_valid = False
    elif base_w <= 0:
        reasons.append(f'원본 weights_gib 값 오류(0 이하): {base_w}')
        weight_valid = False

    if not isinstance(cand_startup, dict) or 'weights_gib' not in cand_startup or not finite_number(cand_w):
        reasons.append('후보 weights_gib 측정값 누락 또는 오류')
        weight_valid = False
    elif cand_w <= 0:
        reasons.append(f'후보 weights_gib 값 오류(0 이하): {cand_w}')
        weight_valid = False

    if weight_valid:
        ratio = cand_w / base_w
        if ratio > rules['max_weight_ratio']:
            reasons.append(
                f"가중치 비율 초과: {ratio:.4f} > {rules['max_weight_ratio']}"
            )

    # 4. 언어(한자 섞인 답 비율) 검사
    cand_output = candidate.get('output')
    if not isinstance(cand_output, dict) or '한자 섞인 답 비율' not in cand_output:
        reasons.append('후보 한자 섞인 답 비율 측정값 누락')
    else:
        cjk = cand_output['한자 섞인 답 비율']
        if not finite_number(cjk) or cjk < 0 or cjk > 1:
            reasons.append(f'후보 한자 섞인 답 비율 값 오류: {cjk}')
        elif cjk > rules['max_cjk']:
            reasons.append(
                f"한자 섞인 답 비율 초과: {cjk} > {rules['max_cjk']}"
            )

    # 5. 응답 시간 및 커브 실패 검사
    curve = candidate.get('curve')
    if not isinstance(curve, list) or len(curve) == 0:
        reasons.append('후보 curve 측정값이 누락되었거나 비어 있습니다.')
    else:
        for idx, point in enumerate(curve):
            if not isinstance(point, dict):
                reasons.append(f'후보 curve[{idx}] 항목이 사전 형식이 아닙니다.')
                continue

            if '실패' not in point or not finite_number(point['실패']):
                reasons.append(f'후보 curve[{idx}] 실패 값 누락 또는 오류')
            elif point['실패'] < 0:
                reasons.append(f"후보 curve[{idx}] 실패 값 오류(음수): {point['실패']}")
            elif point['실패'] > 0:
                reasons.append(f"후보 curve[{idx}] 요청 실패 발생: {point['실패']}")

            if 'ttft_p99' not in point or not finite_number(point['ttft_p99']) or point['ttft_p99'] < 0:
                reasons.append(f'후보 curve[{idx}] ttft_p99 측정값 누락 또는 오류')
            elif point['ttft_p99'] > rules['slo_ttft']:
                reasons.append(
                    f"후보 curve[{idx}] ttft_p99 초과: {point['ttft_p99']} > {rules['slo_ttft']}"
                )

            if 'chunk_gap_p99' not in point or not finite_number(point['chunk_gap_p99']) or point['chunk_gap_p99'] < 0:
                reasons.append(f'후보 curve[{idx}] chunk_gap_p99 측정값 누락 또는 오류')
            elif point['chunk_gap_p99'] > rules['slo_itl']:
                reasons.append(
                    f"후보 curve[{idx}] chunk_gap_p99 초과: {point['chunk_gap_p99']} > {rules['slo_itl']}"
                )

    return {'ok': len(reasons) == 0, 'reasons': reasons}
