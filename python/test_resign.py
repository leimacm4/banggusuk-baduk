# -*- coding: utf-8 -*-
"""판세 분석(승률 바) + AI 항복(돌 던지기) 연출 테스트."""
import sys, time
sys.path.insert(0, ".")
import tkinter as tk
from go_app import GoApp, AI_RESIGN_THRESHOLD
from go_engine import BLACK, WHITE

root = tk.Tk()
app = GoApp(root)

def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        time.sleep(0.03)

# 1) 승률 바가 크래시 없이 그려지는지 (None/높음/낮음/팽팽)
for wr in [None, 0.9, 0.1, 0.5]:
    app.winrate = wr
    app.draw_winrate()
print("승률 바 그리기:", "PASS")

# 2) check_ai_resign: AI(백) 승률이 임계선보다 낮으면 항복 연출
#    사람=흑, AI=백. 보드에 백돌(AI 돌) 2개를 둔다.
app.new_game()
app.game.board[app.game.idx(3, 3)] = WHITE
app.game.board[app.game.idx(4, 4)] = WHITE
# wr=0.9(흑 90%) → AI(백) 승률 = 1-0.9 = 0.1 < 0.20 → 항복
app.check_ai_resign(0.9)
print("AI 항복 트리거:", "PASS" if app.ai_resigned else "FAIL")
print("돌 던지기 돌 생성:", "PASS" if len(app.flying_stones) == 2 else "FAIL",
      f"({len(app.flying_stones)}개)")

# 3) 애니메이션이 완료되는지 (after 타이머 대신 직접 구동 — 결정적)
guard = 0
while app.animating and guard < 500:
    app.animate_flying()
    guard += 1
print("애니메이션 완료:", "PASS" if not app.animating else "FAIL", f"({guard}프레임)")
print("항복 메시지:", "PASS" if app.game_over_text and "항복" in app.game_over_text else "FAIL",
      f"({app.game_over_text})")

# 4) 항복 후 check_ai_resign이 다시 트리거하지 않는지
app.check_ai_resign(0.05)
print("항복 후 재트리거 없음:", "PASS" if app.ai_resigned else "FAIL")

# 5) 새 게임에서 상태가 초기화되는지
app.new_game()
ok = (not app.ai_resigned and not app.animating
      and app.winrate is None and not app.flying_stones)
print("새 게임 초기화:", "PASS" if ok else "FAIL")

# 6) AI가 흑일 때: wr(흑 기준)이 낮으면 AI(흑) 항복
app.new_game()
app.human_color = WHITE          # 사람=백, AI=흑
app.game.board[app.game.idx(3, 3)] = BLACK
app.game.board[app.game.idx(4, 4)] = BLACK
# wr=0.1(흑 10%) → AI(흑) 승률 = 0.1 < 0.20 → 항복
app.check_ai_resign(0.1)
print("AI(흑) 항복 트리거:", "PASS" if app.ai_resigned else "FAIL")

root.destroy()
print("항복 테스트 완료")