# -*- coding: utf-8 -*-
"""데드스톤 X 표시 렌더링 테스트: 종료 상태 + 죽은 돌 → draw_board 크래시 없음 + X 그림."""
import sys, time
sys.path.insert(0, ".")
import tkinter as tk
from go_app import GoApp
from go_engine import BLACK, WHITE

root = tk.Tk()
app = GoApp(root)
g = app.game
n = g.size  # 19

# 19x19 중앙(8~12행/열)에 흑 오각형 틀 + 안에 백 돌 1개
for x in range(8, 13):
    for y in range(8, 13):
        if x in (8, 12) or y in (8, 12):
            g.board[y * n + x] = BLACK
g.board[10 * n + 10] = WHITE

g.pass_count = 2   # game_over는 pass_count>=2일 때 True
g.last_move = None

dead = g.find_dead_stones()
white_pt = 10 * n + 10
ok_dead = white_pt in dead
ok_ring_alive = not any(g.board[p] == BLACK and p in dead for p in range(n * n))
print("백 포로가 데드스톤:", "PASS" if ok_dead else "FAIL")
print("흑 틀은 살림:", "PASS" if ok_ring_alive else "FAIL")

# draw_board 크래시 없는지 + X(line, #c0392b) 개수 = 죽은 백 돌 수 x 2
try:
    app.draw_board()
    root.update()
    x_lines = [i for i in app.canvas.find_all()
               if app.canvas.type(i) == "line"
               and app.canvas.itemcget(i, "fill") == "#c0392b"]
    n_white_dead = sum(1 for p in dead if g.board[p] == WHITE)
    ok_draw = len(x_lines) == n_white_dead * 2
    print("draw_board 크래시 없음 + X 그림:", "PASS" if ok_draw else "FAIL",
          f"(X line {len(x_lines)}개, 죽은 백 {n_white_dead}개)")
except Exception as e:
    print("draw_board 크래시 없음 + X 그림: FAIL", e)

root.destroy()
sys.exit(0 if (ok_dead and ok_ring_alive) else 1)