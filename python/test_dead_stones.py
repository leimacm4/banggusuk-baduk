# -*- coding: utf-8 -*-
"""데드스톤 판정 테스트 — '상대 진영 안의 포로(눈 0 + 기 영역 경계가 상대뿐)'

검사할 것 (코딩 규칙 ①):
D1. 명백히 죽은 돌 (흑 영역 안의 백 돌무리, 눈 0) → 데드스톤
D2. 확정 산 돌 (눈 2개) → 살림
D3. 큰 흑 돌무리 (눈 0 but 양쪽 다 빈 점) → 살림 (오탐 금지)
D4. 점수: 죽은 돌 제거 후 흑집이 올라가야 함
D5. AI 대국 후 전체 보드 → 크래시 없이 돈다
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from go_engine import GoGame, EMPTY, BLACK, WHITE

PASS = 0
FAIL = 0

def check(name, cond):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        print(f"  FAIL  {name}")

print("=== D1. 죽은 백 돌 (흑 영역 안, 눈 0) ===")
# 9x9: 흑이 둘레를 다 두르고, 안에 백 돌 2개
stones = []
for x in range(9):
    stones.append((x, 0, BLACK))
    stones.append((x, 8, BLACK))
for y in range(1, 8):
    stones.append((0, y, BLACK))
    stones.append((8, y, BLACK))
stones.append((4, 4, WHITE))
stones.append((4, 5, WHITE))
g = GoGame(size=9)
for x, y, c in stones:
    g.board[y * 9 + x] = c
dead = g.find_dead_stones()
check("백 돌무리가 데드스톤으로 잡힘",
      (4 + 4 * 9) in dead and (4 + 5 * 9) in dead)
check("흑 돌은 데드스톤 아님",
      not any(g.board[p] == BLACK and p in dead for p in range(81)))

print("=== D2. 확정 산 돌 (눈 2개) ===")
# 5x5: 흑 무리가 (1,1)과 (3,1) 두 눈을 에워쌈
g2 = GoGame(size=5)
for x, y, c in [
    (0,0,BLACK),(1,0,BLACK),(2,0,BLACK),(3,0,BLACK),(4,0,BLACK),
    (0,1,BLACK),           (2,1,BLACK),           (4,1,BLACK),
    (0,2,BLACK),(1,2,BLACK),(2,2,BLACK),(3,2,BLACK),(4,2,BLACK),
]:
    g2.board[y * 5 + x] = c
# 눈: (1,1) 인접 (0,1),(2,1),(1,0),(1,2) 전부 흑 / (3,1) 인접 전부 흑
dead2 = g2.find_dead_stones()
black_pts = [y*5+x for y in range(5) for x in range(5) if g2.board[y*5+x] == BLACK]
check("눈 2개 흑 무리는 살림", not any(p in dead2 for p in black_pts))

print("=== D3. 큰 흑 돌무리 (눈 0, 양쪽 빈 점) -> 살림 ===")
# 9x9: 흑 두 줄 (2,4)..(6,4) — 위아래 다 빈 점
g3 = GoGame(size=9)
for x in range(2, 7):
    g3.board[4 * 9 + x] = BLACK
dead3 = g3.find_dead_stones()
check("눈 없는 큰 흑 줄은 살림 (오탐 금지)",
      not any(4 * 9 + x in dead3 for x in range(2, 7)))

print("=== D4. 점수: 죽은 돌 제거 후 ===")
b_before, w_before = g.score()
b_after, w_after, rm_b, rm_w = g.score_with_dead_removal()
check("제거된 백 돌 = 2", rm_w == 2)
check("제거된 흑 돌 = 0", rm_b == 0)
check("흑집 증가 (죽은 백 자리 + 빈 영역)", b_after > b_before)
check("백집은 코미만", w_after == 6.5)
print(f"    (변전: 흑 {b_before} / 백 {w_before}) -> (변후: 흑 {b_after} / 백 {w_after})")

print("=== D5. AI 대국 후 전체 보드 ===")
from go_ai import GoAI
import random
random.seed(42)
g5 = GoGame(size=9)
ai = GoAI(size=9)
for i in range(60):
    mv, _ = ai.think(g5.board, g5.to_play, g5.ko_point, g5.last_move, top_n=1)
    if mv is None:
        g5.pass_move()
    else:
        g5.play(mv)
    if g5.game_over:
        break
try:
    d5 = g5.find_dead_stones()
    b5, w5, rb5, rw5 = g5.score_with_dead_removal()
    check("60수 대국 후 데드스톤 판정 크래시 없음", True)
    check("점수 반환 형식 맞음", isinstance(b5, (int, float)) and isinstance(w5, (int, float)))
    print(f"    (흑 {b5} vs 백 {w5}, 제거: 흑{rb5} 백{rw5})")
except Exception as e:
    check("60수 대국 후 데드스톤 판정 크래시 없음", False)
    print(f"    오류: {e}")

print(f"\n결과: {PASS} PASS / {FAIL} FAIL")
sys.exit(1 if FAIL else 0)