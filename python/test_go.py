# -*- coding: utf-8 -*-
"""바둑 앱 자동 검사 (코딩 규칙 ②③④).

손으로 따라가는 예시 (규칙 ④):
  5×5 보드, 백 돌 (0,0) 하나.
  흑 (1,0) → 백 기 {(0,1)} 하나 남음.
  흑 (0,1) → 백 기 0 → 잡힘. 보드 (0,0)=빈 점, 흑이 잡은 돌 수 = 1.
  이 예시를 test_capture에서 코드 결과와 비교.
"""
import sys, time
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from go_engine import GoGame, EMPTY, BLACK, WHITE, KOMI
from go_ai import GoAI

FAIL = 0

def check(name, cond):
    global FAIL
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAIL += 1

# ---------- 1. 돌 잡기 (손추적 예시와 비교) ----------
g = GoGame(size=5)
g.board[g.idx(0, 0)] = WHITE
g.to_play = BLACK
check("잡기1: 흑 (1,0) 합법", g.play(g.idx(1, 0)))
check("잡기1: 백 (4,4) 합법", g.play(g.idx(4, 4)))
check("잡기1: 흑 (0,1) 합법", g.play(g.idx(0, 1)))
check("잡기1: 백 (0,0) 제거됨", g.board[g.idx(0, 0)] == EMPTY)
check("잡기1: 흑이 잡은 돌 수 = 1", g.captures[BLACK] == 1)

# ---------- 2. 자살 수 금지 ----------
g = GoGame(size=5)
g.board[g.idx(1, 0)] = WHITE
g.board[g.idx(0, 1)] = WHITE
g.to_play = BLACK
check("자살: 흑 (0,0) 불법", not g.play(g.idx(0, 0)))
check("자살: 보드 변경 없음", g.board[g.idx(0, 0)] == EMPTY and g.to_play == BLACK)

# ---------- 3. 단순코 ----------
# 코 형상 (5×5):
#   row0: . 흑 백 .
#   row1: 흑 백 x 백     x=(2,1)
#   row2: . 흑 백 .
# 백 (1,1)의 기는 (2,1) 하나 (주변은 흑 3개).
# 흑 (2,1)을 두면 백 (1,1) 기 0 → 잡힘.
# 흑 (2,1) 그룹: 인접 (2,0)=백, (1,1)=빈점, (2,2)=백, (3,1)=백 → 기 1개, 돌 1개 → 코!
g = GoGame(size=5)
for (x, y) in [(1, 0), (0, 1), (1, 2)]:
    g.board[g.idx(x, y)] = BLACK
for (x, y) in [(2, 0), (2, 2), (3, 1)]:
    g.board[g.idx(x, y)] = WHITE
g.board[g.idx(1, 1)] = WHITE
g.to_play = BLACK
check("코: 흑 (2,1)로 백 (1,1) 잡음", g.play(g.idx(2, 1)))
check("코: 백 (1,1) 제거", g.board[g.idx(1, 1)] == EMPTY)
check("코: 금지점 = (1,1)", g.ko_point == g.idx(1, 1))
check("코: 백은 (1,1) 즉시 못 둠", not g.is_legal(g.idx(1, 1), WHITE))
# 백이 다른 곳에 두고, 흑도 두면 코 풀림
g.play(g.idx(4, 4))          # 백
g.play(g.idx(0, 4))          # 흑
check("코: 한 수 뒤 (1,1) 합법", g.is_legal(g.idx(1, 1), WHITE))

# ---------- 4. 패스 2번 = 종료 ----------
g = GoGame(size=5)
g.pass_move()
check("종료: 한쪽 패스는 아직", not g.game_over)
g.pass_move()
check("종료: 양쪽 패스 -> 종료", g.game_over)

# ---------- 5. 집 계산 (면법) ----------
g = GoGame(size=5)
# 흑이 열0,1 전부, 백이 열3,4 전부 → 열2는 중립
for y in range(5):
    g.board[g.idx(0, y)] = BLACK
    g.board[g.idx(1, y)] = BLACK
    g.board[g.idx(3, y)] = WHITE
    g.board[g.idx(4, y)] = WHITE
black, white = g.score()
check("집: 흑 = 돌10 = 10", black == 10)
check("집: 백 = 돌10 + 코미6.5 = 16.5", abs(white - (10 + KOMI)) < 1e-9)
# 열2를 절반씩 채우면 중립 없음
g.board[g.idx(2, 0)] = BLACK
g.board[g.idx(2, 1)] = BLACK
g.board[g.idx(2, 2)] = WHITE
g.board[g.idx(2, 3)] = WHITE
g.board[g.idx(2, 4)] = BLACK
black, white = g.score()
check("집: 빈 점 없으면 돌 수만", black == 13 and abs(white - (12 + KOMI)) < 1e-9)

# ---------- 6. 무르기 ----------
g = GoGame(size=5)
g.play(g.idx(2, 2))                 # 흑 1수
snap_board = g.board[:]
g.play(g.idx(0, 0))                 # 백 1수
g.undo()                            # 백 수 취소 → 흑 차례, snaps_board와 동일
check("무르기1: 보드 복원", g.board == snap_board and g.to_play == WHITE)
check("무르기1: 히스토리 1개 남음", len(g.history) == 1)
g.undo()                            # 흑 수까지 취소
check("무르기2: 처음 상태", g.board == [EMPTY] * 25 and g.to_play == BLACK)
check("무르기2: 히스토리 비었음", not g.history)

# ---------- 7. AI: 합법수 + 추천 ----------
ai = GoAI(size=9, difficulty="쉬움", seed=42)
g = GoGame(size=9)
t0 = time.time()
best, stats = ai.think(g.board, BLACK, top_n=3)
dt = time.time() - t0
check("AI: 수 반환", best is not None and g.is_legal(best, BLACK))
check("AI: 추천 3개, 방문수 내림차순",
      len(stats) == 3 and stats[0][1] >= stats[1][1] >= stats[2][1])
check("AI: 승률 0~1", all(0.0 <= s[2] <= 1.0 for s in stats))
print(f"  (9×9 쉬움 1수={dt:.2f}s)")

# ---------- 8. 전술 단위 검사: 아타리 잡기 (국수 정책) ----------
# 5×5, 백 (4,4) 아타리(기 (4,3) 하나), 흑 마지막 수 (3,4)
# → 국수 정책이 (4,3)=idx19 를 잡는 수로 골라야 함 (편향 확률 0.85)
import random as _random
from go_ai import _pick_rollout_move, _neighbors_table
b5 = [EMPTY] * 25
b5[24] = WHITE
b5[23] = BLACK
nbrs5 = _neighbors_table(5)
rng5 = _random.Random(3)
picks = [_pick_rollout_move(b5[:], BLACK, nbrs5, rng5, 23, None) for _ in range(30)]
check("전술: 아타리 잡기 19 반복 선택", picks.count(19) >= 8)

# ---------- 8b. 통합 검사: AI vs AI 9×9 한 판 ----------
# 모든 수가 합법적으로 진행되고, 판이 정상 종료/진행되는지
g = GoGame(size=9)
ai_b = GoAI(size=9, difficulty="쉬움", seed=11)
ai_w = GoAI(size=9, difficulty="쉬움", seed=22)
legal_ok = True
moves_played = 0
for _ in range(120):
    if g.game_over:
        break
    color = g.to_play
    ai = ai_b if color == BLACK else ai_w
    mv, _ = ai.think(g.board, color, ko=g.ko_point, last_move=g.last_move, top_n=1)
    if mv is None:
        g.pass_move()
    else:
        if not g.play(mv):
            legal_ok = False
            break
    moves_played += 1
check("통합: 120수까지 전부 합법", legal_ok)
check("통합: 수두 기록 일치", g.move_no == moves_played)
black_s, white_s = g.score()
check("통합: 점수 계산됨", black_s > 0 and white_s > 0)
print(f"  (통합: {moves_played}수 진행, 흑 {black_s} vs 백 {white_s})")

# ---------- 9. 19×19 한 수 시간 (보통) ----------
ai3 = GoAI(size=19, difficulty="보통", seed=1)
g = GoGame(size=19)
t0 = time.time()
best, _ = ai3.think(g.board, BLACK, top_n=3)
dt = time.time() - t0
check("AI: 19×19 합법수", best is not None and g.is_legal(best, BLACK))
print(f"  (19×19 보통 첫수={dt:.2f}s)")

print()
print("전부 통과" if FAIL == 0 else f"실패 {FAIL}개")
sys.exit(1 if FAIL else 0)