from lesson_io import read, pair_paths

REQUIRED_CONDITIONS = ('mode', 'question_hash', 'questions', 'levels', 'output_tokens')


def compare_results(base, candidate):
    """조건·문항을 검증한 뒤 정답 수와 맞음→틀림 문항을 반환합니다.

    반환 키: comparable, reasons, base_correct, candidate_correct, flips
    비교할 수 없으면 두 정답 수와 flips는 None으로 반환합니다.
    필요한 조건: mode, question_hash, questions, levels, output_tokens
    fp는 모델마다 다르므로 비교에서 제외합니다. 다른 조건은 같아야 합니다.
    correct는 같은 문항 ID를 가진 비어 있지 않은 bool 사전이어야 합니다.
    """
    reasons = []

    if not isinstance(base, dict) or not isinstance(candidate, dict):
        reasons.append('입력이 사전(dict) 형식이 아닙니다.')
        return {
            'comparable': False,
            'reasons': reasons,
            'base_correct': None,
            'candidate_correct': None,
            'flips': None,
        }

    # 1. conditions 검증
    base_cond = base.get('conditions')
    cand_cond = candidate.get('conditions')

    if not isinstance(base_cond, dict) or not isinstance(cand_cond, dict):
        reasons.append('conditions가 없거나 사전 형식이 아닙니다.')
    else:
        for key in REQUIRED_CONDITIONS:
            if key not in base_cond or base_cond[key] is None:
                reasons.append(f'원본 필수 조건 누락: {key}')
            if key not in cand_cond or cand_cond[key] is None:
                reasons.append(f'후보 필수 조건 누락: {key}')

        all_cond_keys = (set(base_cond.keys()) | set(cand_cond.keys())) - {'fp'}
        for key in sorted(all_cond_keys):
            if key not in base_cond or key not in cand_cond:
                if key not in REQUIRED_CONDITIONS:
                    reasons.append(f'조건 키 불일치(한쪽 누락): {key}')
            elif base_cond[key] != cand_cond[key] or (
                isinstance(base_cond[key], bool) != isinstance(cand_cond[key], bool)
            ):
                reasons.append(f'조건 불일치: {key} ({base_cond[key]} != {cand_cond[key]})')

    # 2. correct 검증
    base_corr = base.get('correct')
    cand_corr = candidate.get('correct')

    if not isinstance(base_corr, dict) or not base_corr:
        reasons.append('원본 correct가 비어 있거나 사전이 아닙니다.')
    if not isinstance(cand_corr, dict) or not cand_corr:
        reasons.append('후보 correct가 비어 있거나 사전이 아닙니다.')

    if isinstance(base_corr, dict) and base_corr and isinstance(cand_corr, dict) and cand_corr:
        if set(base_corr.keys()) != set(cand_corr.keys()):
            reasons.append('원본과 후보의 문항 ID 구성이 다릅니다.')
        else:
            invalid_base = [k for k, v in base_corr.items() if not isinstance(v, bool)]
            invalid_cand = [k for k, v in cand_corr.items() if not isinstance(v, bool)]
            if invalid_base:
                reasons.append(f'원본 correct 값이 bool이 아닙니다: {invalid_base}')
            if invalid_cand:
                reasons.append(f'후보 correct 값이 bool이 아닙니다: {invalid_cand}')

    # 3. 비교 불가 시 조기 반환
    if reasons:
        return {
            'comparable': False,
            'reasons': reasons,
            'base_correct': None,
            'candidate_correct': None,
            'flips': None,
        }

    # 4. 정답 수 및 맞음→틀림 문항 계산
    base_correct = sum(1 for v in base_corr.values() if v)
    candidate_correct = sum(1 for v in cand_corr.values() if v)
    flips = [q for q in base_corr if base_corr[q] and not cand_corr[q]]

    return {
        'comparable': True,
        'reasons': [],
        'base_correct': base_correct,
        'candidate_correct': candidate_correct,
        'flips': flips,
    }
