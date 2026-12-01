import copy
from lesson_data import example_pair, DEFAULT_RULES
from release_policy import evaluate_gate


def test_my_boundary():
    """공개 테스트와 다른 경계 사례 하나를 만들고 기대 판정을 assert로 확인합니다."""
    # 입력 변경: 후보의 startup.weights_gib를 4.0에서 4.5로 변경해
    # 가중치 비율(4.5 / 10.0 = 0.45)이 규칙 상한(max_weight_ratio = 0.45)과 정확히 같게 만듦.
    # 기대 판정 이유: 규칙은 '0.45 이하(<=)'를 허용하므로, 경계값과 정확히 일치하는 경우는
    # 차단되지 않고 ok=True, reasons=[]로 통과해야 타당함(>= 오구현 방지).
    base, candidate = example_pair()
    boundary_candidate = copy.deepcopy(candidate)
    boundary_candidate['startup']['weights_gib'] = 4.5

    result = evaluate_gate(base, boundary_candidate, DEFAULT_RULES)
    assert result['ok'] is True
    assert result['reasons'] == []
