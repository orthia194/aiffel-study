import time
from pathlib import Path
from lesson_io import read, write, sha, pair_paths
from release_policy import evaluate_gate


def release(pair_file, rules_file, root, approved=False, purpose='rehearsal'):
    base_file, candidate_file = pair_paths(pair_file)
    base, candidate = read(base_file), read(candidate_file)
    root = Path(root)

    # 작성 1: evaluate_gate를 호출하고 root/gate.json에 판정을 저장합니다.
    rules = read(rules_file)
    gate = evaluate_gate(base, candidate, rules)
    write(root / 'gate.json', gate)

    # 작성 2: 실패이면 판정을 반환해 아래 참조 갱신을 중단합니다.
    if not gate['ok']:
        return gate

    # 승인을 받지 못하면 PermissionError를 발생시킵니다.
    if not approved:
        raise PermissionError('승인되지 않은 후보는 참조를 갱신할 수 없습니다.')

    if purpose not in ['rehearsal', 'measured']:
        raise ValueError('purpose는 rehearsal 또는 measured입니다.')

    # measured는 양쪽 conditions.mode가 gpu인 자료만 허용합니다.
    # 합성 자료의 mode를 바꾸어 실측으로 표시하지 않습니다.
    if purpose == 'measured':
        base_mode = base.get('conditions', {}).get('mode')
        cand_mode = candidate.get('conditions', {}).get('mode')
        if base_mode != 'gpu' or cand_mode != 'gpu':
            raise ValueError('measured 출시는 양쪽 conditions.mode가 gpu인 자료만 허용합니다.')

    record = {
        'release_id': purpose + '-' + sha(candidate_file)[:12] + '-' + sha(rules_file)[:8],
        'purpose': purpose,
        'candidate_model': candidate['model'],
        'candidate_sha256': sha(candidate_file),
        'baseline_sha256': sha(base_file),
        'rules_sha256': sha(rules_file),
        'source_mode': candidate['conditions']['mode'],
        'created_at': time.time(),
    }

    current = root / 'current.json'

    # 작성 3: 같은 release_id가 이미 current라면 changed=False로 반환합니다.
    existing = None
    if current.is_file():
        existing = read(current)
        if existing.get('release_id') == record['release_id']:
            return {'ok': True, 'changed': False, 'release': existing}

    # 작성 4: 기존 current가 있으면 previous에 보관하고 새 기록과 current를 저장합니다.
    if existing is not None:
        write(root / 'previous.json', existing)
    write(root / 'releases' / f"{record['release_id']}.json", record)
    write(current, record)

    return {'ok': True, 'changed': True, 'release': record}


def rollback(root):
    """previous.json을 current.json으로 복원하고 복원한 기록을 반환합니다.
    previous가 없으면 FileNotFoundError를 발생시킵니다. previous는 유지합니다.
    """
    root = Path(root)
    previous = root / 'previous.json'
    if not previous.is_file():
        raise FileNotFoundError(f'복구할 previous.json이 없습니다: {previous}')
    record = read(previous)
    write(root / 'current.json', record)
    return record
