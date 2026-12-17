# -*- coding: utf-8 -*-
"""GUI 스모크 테스트: 클릭→AI대답→무르기→패스→새게임 자동 진행."""
import sys, time, types
sys.path.insert(0, ".")
import tkinter as tk
from go_app import GoApp, MARGIN, CELL
from go_engine import BLACK, WHITE

root = tk.Tk()
app = GoApp(root)

def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        time.sleep(0.03)

def wait_moves(n, timeout=60):
    end = time.time() + timeout
    while app.game.move_no < n and time.time() < end:
        root.update()
        time.sleep(0.03)
    return app.game.move_no >= n

def click(x, y):
    cx, cy = MARGIN + x * CELL, MARGIN + y * CELL
    app.on_click(types.SimpleNamespace(x=cx, y=cy))

# 1) 사람 흑 (3,3) 클릭 → AI(백) 응답 대기
click(3, 3)
ok = wait_moves(2)
print("클릭→AI대답:", "PASS" if ok else "FAIL", f"({app.game.move_no}수)")
assert app.game.board[app.game.idx(3, 3)] == BLACK

# 2) 추천수가 계산되는지 (사람 차례, 켜짐)
end = time.time() + 30
while not app.suggestions and time.time() < end:
    root.update(); time.sleep(0.05)
print("추천수 표시:", "PASS" if app.suggestions else "FAIL", app.suggestions[:1])

# 3) 무르기 → 2수 감소, 사람 차례
before = app.game.move_no
app.undo()
print("무르기:", "PASS" if app.game.move_no == before - 2 else "FAIL",
      f"({before}→{app.game.move_no})")
print("무르기 후 사람 차례:", "PASS" if app.game.to_play == BLACK else "FAIL")

# 4) 다시 두기 + 패스 → AI 응답 후 상태 확인
click(15, 15)
ok = wait_moves(2)          # 무르기 후 0수 → 사람 1 + AI 1 = 2수
print("재클릭→AI대답:", "PASS" if ok else "FAIL")
app.pass_move()
print("패스 처리:", "PASS" if app.game.pass_count >= 1 else "FAIL")
pump(2.0)   # AI 응답 대기 — AI가 실제 수를 두면 pass_count는 0으로 리셋됨(정상)
print("패스 후 AI 응답:", "PASS" if not app.thinking and app.game.move_no >= 4 else "FAIL",
      f"({app.game.move_no}수)")

# 5) 새 게임 (내 색: 백) → AI(흑)가 먼저 두는지
app.color_var.set("백(후공)")
app.new_game()
ok = wait_moves(1, timeout=60)
black_stones = sum(1 for v in app.game.board if v == BLACK)
print("새게임(백) AI 선공:", "PASS" if ok and black_stones == 1 else "FAIL",
      f"(흑 돌 {black_stones}개)")

root.destroy()
print("스모크 완료")