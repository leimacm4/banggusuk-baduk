# -*- coding: utf-8 -*-
"""바둑 창 앱 (tkinter) — 코딩 규칙 ①: 규칙을 번호로 먼저 정리

기능 규칙:
F1. 19×19 바둑판. 사람은 흑 선공(선택 가능), AI가 상대.
F2. 착수: 빈 교점을 클릭. 합법수만 놓임 (잡기·자살금지·코는 엔진이 판정).
F3. AIthink는 백그라운드 스레드 — 창이 멈추지 않게.
F4. 추천수: 사람이 둘 차례일 때 후보 3곳을 번호(1·2·3)로 표시 + 승률 목록.
F5. 무르기: 사람+AI 수 2개를 함께 되돌림. AI 생각 중에는 금지.
F6. 패스: 양쪽 패스하면 종료 → 면법 + 데드스톤 자동 판정 점수 표시.
F7. 항복: 확인 후 종료.
F8. 새 게임: 난이도(쉬움/보통/어려움)·색(흑/백) 선택 후 시작.
"""
import tkinter as tk
from tkinter import messagebox
import threading
import queue
import subprocess
import random
import math
import os

from go_engine import GoGame, BLACK, WHITE, EMPTY
from go_ai import GoAI

CELL = 32          # 격자 간격(px)
MARGIN = 40        # 보드 테두리 여백
STONE_R = 14       # 돌 반지름
COL_LABELS = "ABCDEFGHJKLMNOPQRST"   # 바둑 관행: I 제외
DIFFS = ["쉬움", "보통", "어려움"]
AI_RESIGN_THRESHOLD = 0.20   # AI 승률이 이 값보다 낮으면 항복 연출


def coord_name(size, p):
    """점 번호 → 'D4' 같은 이름."""
    x, y = p % size, p // size
    return f"{COL_LABELS[x]}{size - y}"


class GoApp:
    def __init__(self, root):
        self.root = root
        root.title("바둑 — AI 대국")
        size = self.size = 19
        self.board_px = 2 * MARGIN + (size - 1) * CELL

        # ---- 게임 상태 ----
        self.game = GoGame(size=size)
        self.human_color = BLACK
        self.ai = None
        self.thinking = False          # AI 수 계산 중
        self.sugg_thread = None
        self.sugg_gen = 0              # 추천 스레드 세대(취소용)
        self.suggestions = []          # [(move, visits, winrate), ...]
        self.hover = None
        self.game_over_text = None
        # ---- 판세 분석 (승률) ----
        self.winrate = None            # 흑 기준 승률 0~1 (None=미계산)
        self.analysis_gen = 0          # 분석 스레드 세대(취소용)
        # ---- AI 항복 연출 (돌 던지기) ----
        self.flying_stones = []        # 날아가는 AI 돌 [{x,y,vx,vy,color}, ...]
        self.animating = False
        self.ai_resigned = False

        # ---- 보드 캔버스 ----
        self.canvas = tk.Canvas(root, width=self.board_px, height=self.board_px,
                                bg="#d9a45b", highlightthickness=0)
        self.canvas.grid(row=0, column=0, padx=(10, 4), pady=10)
        self.canvas.bind("<Button-1>", self.on_click)
        self.canvas.bind("<Motion>", self.on_motion)
        self.canvas.bind("<Leave>", self.on_leave)

        # ---- 옆 패널 ----
        panel = tk.Frame(root, bg="#f0e6d2")
        panel.grid(row=0, column=1, sticky="ns", padx=(4, 10), pady=10)

        tk.Label(panel, text="난이도", bg="#f0e6d2",
                 font=("Apple SD Gothic Neo", 12, "bold")).pack(anchor="w", pady=(8, 2))
        self.diff_var = tk.StringVar(value="보통")
        tk.OptionMenu(panel, self.diff_var, *DIFFS).pack(anchor="w", padx=4)

        tk.Label(panel, text="내 색", bg="#f0e6d2",
                 font=("Apple SD Gothic Neo", 12, "bold")).pack(anchor="w", pady=(10, 2))
        self.color_var = tk.StringVar(value="흑(선공)")
        tk.OptionMenu(panel, self.color_var, "흑(선공)", "백(후공)").pack(anchor="w", padx=4)

        self.show_sugg = tk.BooleanVar(value=True)
        tk.Checkbutton(panel, text="추천수 보기", variable=self.show_sugg,
                       bg="#f0e6d2", command=self.refresh_suggestions,
                       font=("Apple SD Gothic Neo", 12)).pack(anchor="w", pady=(10, 2))

        for text, cmd in [("새 게임", self.new_game), ("무르기", self.undo),
                          ("패스", self.pass_move), ("항복", self.resign)]:
            tk.Button(panel, text=text, command=cmd, width=12,
                      font=("Apple SD Gothic Neo", 12)).pack(pady=3)

        tk.Label(panel, text="추천수", bg="#f0e6d2",
                 font=("Apple SD Gothic Neo", 12, "bold")).pack(anchor="w", pady=(12, 2))
        self.sugg_label = tk.Label(panel, text="", bg="#f0e6d2", justify="left",
                                   font=("Apple SD Gothic Neo", 11))
        self.sugg_label.pack(anchor="w")

        tk.Label(panel, text="판세 분석", bg="#f0e6d2",
                 font=("Apple SD Gothic Neo", 12, "bold")).pack(anchor="w", pady=(12, 2))
        self.wr_canvas = tk.Canvas(panel, width=180, height=46, bg="#f0e6d2",
                                   highlightthickness=0)
        self.wr_canvas.pack(anchor="w")

        self.status = tk.Label(panel, text="", bg="#f0e6d2", justify="left",
                               font=("Apple SD Gothic Neo", 11), wraplength=180)
        self.status.pack(anchor="w", pady=(14, 4))

        self.draw_board()
        self.draw_winrate()
        self.update_status()
        # 스레드 결과는 queue로 받음(스레드에서 위젯 호출은 안전하지 않음)
        self.result_queue = queue.Queue()
        self.root.after(80, self._poll)
        # 초기 판세 분석 (빈 보드 → 팽팽)
        self.start_analysis()
        # 사람 = 백이면 AI(흑)가 먼저 둔다
        if self.human_color == WHITE:
            self.root.after(200, self.ai_move_async)

    def _poll(self):
        """큐에 쌓인 스레드 결과를 메인 스레드에서 처리."""
        try:
            while True:
                kind, payload = self.result_queue.get_nowait()
                if kind == "ai":
                    gen, mv = payload
                    if gen == self.sugg_gen and not self.ai_resigned:
                        self.thinking = False
                        if mv is None:
                            self.game.pass_move()
                        else:
                            self.game.play(mv)
                        self.after_move()
                elif kind == "sugg":
                    gen, stats = payload
                    if gen == self.sugg_gen:
                        self.suggestions = stats
                        lines = [f"{i+1}. {coord_name(self.size, mv)}"
                                 f"  ({int(v)}회, 승률 {w*100:.0f}%)"
                                 for i, (mv, v, w) in enumerate(stats[:3])]
                        self.sugg_label.config(text="\n".join(lines) if lines else "")
                        self.draw_board()
                elif kind == "analysis":
                    gen, wr = payload
                    if gen == self.analysis_gen:
                        self.winrate = wr
                        self.draw_winrate()
                        self.check_ai_resign(wr)
        except queue.Empty:
            pass
        self.root.after(80, self._poll)

    # ---------- 그리기 ----------
    def px(self, p):
        x, y = p % self.size, p // self.size
        return MARGIN + x * CELL, MARGIN + y * CELL

    def draw_board(self):
        c = self.canvas
        c.delete("all")
        n = self.size
        # 격자
        for i in range(n):
            off = MARGIN + i * CELL
            c.create_line(MARGIN, off, MARGIN + (n - 1) * CELL, off, fill="#3a2b18")
            c.create_line(off, MARGIN, off, MARGIN + (n - 1) * CELL, fill="#3a2b18")
        # 좌표
        for i in range(n):
            off = MARGIN + i * CELL
            c.create_text(MARGIN - 22, off, text=str(n - i), fill="#5a4326",
                          font=("Helvetica", 9))
            c.create_text(off, MARGIN - 24, text=COL_LABELS[i], fill="#5a4326",
                          font=("Helvetica", 9))
        # 별점 (19×19)
        if n == 19:
            for sx, sy in [(3, 3), (3, 9), (3, 15), (9, 3), (9, 9),
                           (9, 15), (15, 3), (15, 9), (15, 15)]:
                cx, cy = self.px(sy * n + sx)
                c.create_oval(cx - 3, cy - 3, cx + 3, cy + 3, fill="#3a2b18")
        # 코 금지점
        if self.game.ko_point is not None:
            cx, cy = self.px(self.game.ko_point)
            c.create_rectangle(cx - 5, cy - 5, cx + 5, cy + 5, outline="#c0392b", width=2)
        # 돌 (애니메이션 중엔 AI 돌은 보드에 안 그림 — 날아가므로)
        ai_color = WHITE if self.human_color == BLACK else BLACK
        for p in range(n * n):
            v = self.game.board[p]
            if v == EMPTY:
                continue
            if self.animating and v == ai_color:
                continue
            cx, cy = self.px(p)
            if v == BLACK:
                c.create_oval(cx - STONE_R, cy - STONE_R, cx + STONE_R, cy + STONE_R,
                              fill="#111111", outline="#000000")
                c.create_oval(cx - 6, cy - 8, cx - 1, cy - 3, fill="#444444")  # 광택
            else:
                c.create_oval(cx - STONE_R, cy - STONE_R, cx + STONE_R, cy + STONE_R,
                              fill="#f7f3e8", outline="#8a7a55")
                c.create_oval(cx - 6, cy - 8, cx - 1, cy - 3, fill="#ffffff")
        # 날아가는 돌 (AI 항복 연출) — 가장 위에 그림
        for s in self.flying_stones:
            x, y = s["x"], s["y"]
            if s["color"] == BLACK:
                c.create_oval(x - STONE_R, y - STONE_R, x + STONE_R, y + STONE_R,
                              fill="#111111", outline="#000000")
                c.create_oval(x - 6, y - 8, x - 1, y - 3, fill="#444444")
            else:
                c.create_oval(x - STONE_R, y - STONE_R, x + STONE_R, y + STONE_R,
                              fill="#f7f3e8", outline="#8a7a55")
                c.create_oval(x - 6, y - 8, x - 1, y - 3, fill="#ffffff")
        # 데드스톤 표시 (종료 시 죽은 돌에 X)
        if self.game.game_over and not self.game_over_text:
            for p in self.game.find_dead_stones():
                cx, cy = self.px(p)
                r = 8
                col = "#ff5b5b" if self.game.board[p] == BLACK else "#c0392b"
                c.create_line(cx - r, cy - r, cx + r, cy + r, fill=col, width=3)
                c.create_line(cx - r, cy + r, cx + r, cy - r, fill=col, width=3)
        # 마지막 수 표시
        if self.game.last_move is not None:
            cx, cy = self.px(self.game.last_move)
            v = self.game.board[self.game.last_move]
            c.create_oval(cx - 5, cy - 5, cx + 5, cy + 5,
                          outline="#e74c3c" if v == BLACK else "#c0392b", width=2)
        # 추천수 마커 (1·2·3)
        colors = ["#e74c3c", "#e67e22", "#f1c40f"]
        for i, (mv, _v, _w) in enumerate(self.suggestions[:3]):
            if self.game.board[mv] != EMPTY:
                continue
            cx, cy = self.px(mv)
            c.create_oval(cx - 11, cy - 11, cx + 11, cy + 11,
                          fill=colors[i], outline="#3a2b18")
            c.create_text(cx, cy, text=str(i + 1), fill="#1a1a1a",
                          font=("Helvetica", 11, "bold"))
        # 호버 유령돌
        if self.hover is not None and self.game.board[self.hover] == EMPTY \
                and not self.thinking and self.game.to_play == self.human_color \
                and self.game.is_legal(self.hover):
            cx, cy = self.px(self.hover)
            col = "#6b5637" if self.human_color == BLACK else "#e8e0cd"
            c.create_oval(cx - STONE_R + 3, cy - STONE_R + 3,
                          cx + STONE_R - 3, cy + STONE_R - 3, fill=col, outline="")

    # ---------- 입력 ----------
    def point_at(self, event):
        x = round((event.x - MARGIN) / CELL)
        y = round((event.y - MARGIN) / CELL)
        if 0 <= x < self.size and 0 <= y < self.size:
            cx, cy = self.px(y * self.size + x)
            if abs(event.x - cx) <= CELL // 2 and abs(event.y - cy) <= CELL // 2:
                return y * self.size + x
        return None

    def on_click(self, event):
        if self.thinking or self.game.game_over or self.game_over_text:
            return
        if self.game.to_play != self.human_color:
            return
        p = self.point_at(event)
        if p is None or not self.game.play(p):
            return
        self.suggestions = []
        self.after_move()

    def on_motion(self, event):
        p = self.point_at(event)
        if p != self.hover:
            self.hover = p
            self.draw_board()

    def on_leave(self, event):
        self.hover = None
        self.draw_board()

    # ---------- 수 진행 ----------
    def after_move(self):
        """사람 수 후: 그리기 + 상태 + AI 차례면 AI 생각 시작."""
        self.draw_board()
        self.update_status()
        self.start_analysis()          # 판세 분석 (승률 바)
        if not self.game.game_over and self.game.to_play != self.human_color:
            self.ai_move_async()
        else:
            self.refresh_suggestions()

    def ai_move_async(self):
        if self.thinking or self.game.game_over or self.game_over_text:
            return
        self.thinking = True
        self.suggestions = []
        self.sugg_label.config(text="")
        self.draw_board()
        self.update_status()
        gen = self.sugg_gen
        diff = self.diff_var.get()          # tkinter 변수는 메인 스레드에서만 읽기
        threading.Thread(target=self._ai_work, args=(gen, diff), daemon=True).start()

    def _ai_work(self, gen, diff):
        ai = GoAI(size=self.size, difficulty=diff)
        g = self.game
        mv, _stats = ai.think(g.board, g.to_play, ko=g.ko_point,
                              last_move=g.last_move, top_n=1)
        self.result_queue.put(("ai", (gen, mv)))

    def pass_move(self):
        if self.thinking or self.game.game_over:
            return
        if self.game.to_play != self.human_color:
            return
        self.game.pass_move()
        self.suggestions = []
        self.after_move()

    def undo(self):
        if self.thinking or not self.game.history:
            return
        # 사람+AI 한 수씩(2스냅샷) 되돌리기 — 가능한 만큼
        self.game.undo()
        if self.game.history and self.game.to_play != self.human_color:
            self.game.undo()
        self.sugg_gen += 1
        self.suggestions = []
        self.after_move()

    def resign(self):
        if self.game_over_text or self.game.game_over:
            return
        if not messagebox.askyesno("항복", "정말 항복할까?"):
            return
        self.game_over_text = "항복 종료 — AI(상대) 승"
        self.thinking = False
        self.sugg_gen += 1
        self.suggestions = []
        self.draw_board()
        self.update_status()

    def new_game(self):
        self.sugg_gen += 1
        self.analysis_gen += 1          # 진행 중이던 판세 분석 취소
        self.thinking = False
        self.game = GoGame(size=self.size)
        self.human_color = BLACK if self.color_var.get().startswith("흑") else WHITE
        self.ai = GoAI(size=self.size, difficulty=self.diff_var.get())
        self.suggestions = []
        self.game_over_text = None
        # 항복 연출·승률 상태 초기화
        self.winrate = None
        self.flying_stones = []
        self.animating = False
        self.ai_resigned = False
        self.draw_board()
        self.draw_winrate()
        self.update_status()
        if self.human_color == WHITE:
            self.root.after(200, self.ai_move_async)
        else:
            self.refresh_suggestions()

    # ---------- 추천수 ----------
    def refresh_suggestions(self):
        self.sugg_gen += 1
        gen = self.sugg_gen
        self.suggestions = []
        if not self.show_sugg.get() or self.game.game_over \
                or self.game.to_play != self.human_color or self.thinking:
            self.sugg_label.config(text="")
            self.draw_board()
            return
        g_snapshot = (self.game.board[:], self.game.ko_point, self.game.last_move)
        color = self.game.to_play
        diff = self.diff_var.get()
        def work():
            ai = GoAI(size=self.size, difficulty=diff)
            _mv, stats = ai.think(g_snapshot[0], color, ko=g_snapshot[1],
                                  last_move=g_snapshot[2], top_n=3)
            self.result_queue.put(("sugg", (gen, stats)))
        self.sugg_thread = threading.Thread(target=work, daemon=True)
        self.sugg_thread.start()
        self.sugg_label.config(text="추천 계산 중…")

    # ---------- 판세 분석 (승률 바) ----------
    def draw_winrate(self):
        """승률 바를 wr_canvas에 그린다 (흑 기준)."""
        c = self.wr_canvas
        c.delete("all")
        if self.winrate is None:
            c.create_text(90, 16, text="판세 분석 중…", fill="#8a7a55",
                          font=("Apple SD Gothic Neo", 11))
            return
        wr = self.winrate                       # 흑 기준 0~1
        bx, by, bw, bh = 5, 6, 170, 18
        # 배경: 흰색 (백 승률 영역)
        c.create_rectangle(bx, by, bx + bw, by + bh, fill="#f7f3e8",
                           outline="#8a7a55")
        # 흑 승률 영역: 왼쪽부터 검은색
        black_w = bw * wr
        if black_w > 0:
            c.create_rectangle(bx, by, bx + black_w, by + bh, fill="#111111",
                               outline="")
        # 경계선
        c.create_line(bx + black_w, by, bx + black_w, by + bh,
                      fill="#e74c3c", width=2)
        # 라벨
        if wr > 0.55:
            label = f"흑 우세 {wr*100:.0f}%"
        elif wr < 0.45:
            label = f"백 우세 {(1-wr)*100:.0f}%"
        else:
            label = f"팽팽 {wr*100:.0f}%"
        c.create_text(90, 36, text=label, fill="#3a2b18",
                      font=("Apple SD Gothic Neo", 11, "bold"))

    def start_analysis(self):
        """한 수 후 백그라운드에서 승률 계산 (판세 분석)."""
        self.analysis_gen += 1
        gen = self.analysis_gen
        if self.game.game_over or self.game_over_text:
            self.winrate = None
            self.draw_winrate()
            return
        board = self.game.board[:]
        to_play = self.game.to_play
        ko = self.game.ko_point
        last = self.game.last_move
        def work():
            ai = GoAI(size=self.size, difficulty="보통")
            wr = ai.win_rate(board, to_play, ko=ko, last_move=last, sims=300)
            self.result_queue.put(("analysis", (gen, wr)))
        self.winrate = None                     # 계산 중 초기화
        self.draw_winrate()
        threading.Thread(target=work, daemon=True).start()

    # ---------- 효과음 ----------
    def play_sound(self, name):
        """효과음 재생 (비동기). 앱 폴더의 로컬 WAV를 먼저 찾고,
        없으면 macOS 내장 소리(/System/Library/Sounds)로 대체."""
        # 1) 로컬 WAV (앱과 같은 폴더)
        local = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             f"{name}.wav")
        if os.path.exists(local):
            try:
                subprocess.Popen(["afplay", local],
                                 stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
                return
            except Exception:
                pass
        # 2) macOS 내장 소리
        try:
            path = f"/System/Library/Sounds/{name}.aiff"
            subprocess.Popen(["afplay", path],
                             stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        except Exception:
            pass

    def check_ai_resign(self, wr):
        """AI 승률이 임계선보다 낮아지면 항복 연출 시작.
        wr은 흑 기준 승률 → AI가 백이면 1-wr,흑이면 wr."""
        if self.ai_resigned or self.animating or self.game.game_over \
                or self.game_over_text:
            return
        ai_color = WHITE if self.human_color == BLACK else BLACK
        ai_wr = wr if ai_color == BLACK else 1.0 - wr
        if ai_wr < AI_RESIGN_THRESHOLD:
            self.start_stone_throw()

    # ---------- AI 항복 연출 (돌 던지기) ----------
    def start_stone_throw(self):
        """AI가 항복: AI 돌들이 보드 밖으로 날아가는 애니메이션."""
        if self.animating or self.ai_resigned:
            return
        self.ai_resigned = True
        self.animating = True
        ai_color = WHITE if self.human_color == BLACK else BLACK
        cx0, cy0 = self.board_px / 2, self.board_px / 2
        self.flying_stones = []
        for p in range(self.size * self.size):
            if self.game.board[p] == ai_color:
                cx, cy = self.px(p)
                # 보드 중심에서 바깥 방향으로 + 랜덤 각도
                ang = math.atan2(cy - cy0, cx - cx0) + random.uniform(-0.6, 0.6)
                speed = random.uniform(9, 20)
                self.flying_stones.append({
                    "x": cx, "y": cy,
                    "vx": math.cos(ang) * speed,
                    "vy": math.sin(ang) * speed - random.uniform(5, 12),  # 위로
                    "color": ai_color,
                })
        self.play_sound("resign_crash")
        self.animate_flying()

    def animate_flying(self):
        """날아가는 돌 애니메이션 루프."""
        if not self.flying_stones:
            self.animating = False
            self._finish_ai_resign()
            return
        gravity = 0.7
        alive = []
        for s in self.flying_stones:
            s["x"] += s["vx"]
            s["y"] += s["vy"]
            s["vy"] += gravity
            if (-60 < s["x"] < self.board_px + 60
                    and -150 < s["y"] < self.board_px + 250):
                alive.append(s)
        self.flying_stones = alive
        self.draw_board()
        if alive:
            self.root.after(30, self.animate_flying)
        else:
            self.animating = False
            self._finish_ai_resign()

    def _finish_ai_resign(self):
        self.game_over_text = "AI 항복 — 내 승리! 🎉"
        self.draw_board()
        self.update_status()

    # ---------- 상태 ----------
    def update_status(self):
        g = self.game
        if self.game_over_text:
            self.status.config(text=f"🏁 {self.game_over_text}")
            return
        if g.game_over:
            b, w, rm_b, rm_w = g.score_with_dead_removal()
            who = "흑 승" if b > w else ("백 승" if w > b else "무승부")
            rm = ""
            if rm_b or rm_w:
                rm = f"\n(죽은 돌 제거: 흑 {rm_b}개 · 백 {rm_w}개)"
            self.status.config(
                text=f"🏁 종료 — 흑 {b} vs 백 {w} (코미 6.5)\n{who}{rm}\n"
                     f"(면법 + 데드스톤 자동 판정)")
            return
        turn = "흑" if g.to_play == BLACK else "백"
        mine = "내 차례" if g.to_play == self.human_color else "AI 생각 중…"
        self.status.config(
            text=f"{g.move_no}수째 · {turn}({mine})\n"
                 f"흑 집은 돌: {g.captures[BLACK]} · 백 잡은 돌: {g.captures[WHITE]}")


def main():
    root = tk.Tk()
    GoApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()