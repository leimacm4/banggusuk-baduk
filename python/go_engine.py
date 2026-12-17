# -*- coding: utf-8 -*-
"""바둑 엔진 (코딩 규칙 ①: 규칙을 번호로 먼저 정리)

규칙:
R1. 보드는 N×N (기본 19). 흑 선공, 교대 착수.
R2. 착수 후: 상대 돌 무리의 '기'(인접 빈 점)가 0이면 잡혀 보드에서 제거.
R3. 자살 수 금지: 놓은 돌 자기 무리의 기가 0이고, 동시에 상대 돌을 잡지 못하면 불법.
R4. 코(단순): 내 돌 하나만 잡고, 놓은 돌도 기 1개인 돌 하나면 그 자리를 바로 못 둔다.
R5. 패스: 양측 모두 패스하면 게임 종료.
R6. 집 계산(면법): 보드 위 자기 돌 + 자기 돌로만 에워싸인 빈 점. 백은 코미 6.5.
R7. 무르기: 직전 상태 스냅샷 스택으로 복원.
"""
from __future__ import annotations
import copy
from dataclasses import dataclass, field

EMPTY, BLACK, WHITE = 0, 1, 2
KOMI = 6.5


@dataclass
class GoGame:
    size: int = 19
    board: list = field(default_factory=list)          # 평탄 리스트, size*size
    to_play: int = BLACK
    captures: dict = field(default_factory=dict)       # {BLACK: 잡은 돌 수, WHITE: ...}
    ko_point: int | None = None                        # 단순코 금지점 (없으면 None)
    pass_count: int = 0
    history: list = field(default_factory=list)        # 무르기용 스냅샷
    move_no: int = 0
    last_move: int | None = None                       # 마지막 착수점 (패스면 None)

    def __post_init__(self):
        if not self.board:
            self.board = [EMPTY] * (self.size * self.size)
        self.captures.setdefault(BLACK, 0)
        self.captures.setdefault(WHITE, 0)

    # ---------- 기본 도구 ----------
    def idx(self, x: int, y: int) -> int:
        return y * self.size + x

    def in_board(self, x: int, y: int) -> bool:
        return 0 <= x < self.size and 0 <= y < self.size

    def neighbors(self, p: int):
        x, y = p % self.size, p // self.size
        if x > 0: yield p - 1
        if x < self.size - 1: yield p + 1
        if y > 0: yield p - self.size
        if y < self.size - 1: yield p + self.size

    def group_and_liberties(self, p: int):
        """p가 속한 같은 색 무리와 그 기(인접 빈 점) 목록."""
        color = self.board[p]
        if color == EMPTY:
            return [], []
        stack, seen = [p], {p}
        libs = set()
        while stack:
            cur = stack.pop()
            for nb in self.neighbors(cur):
                v = self.board[nb]
                if v == EMPTY:
                    libs.add(nb)
                elif v == color and nb not in seen:
                    seen.add(nb)
                    stack.append(nb)
        return list(seen), list(libs)

    # ---------- 수 검증 ----------
    def is_legal(self, p: int, color: int | None = None) -> bool:
        color = color or self.to_play
        if self.board[p] != EMPTY:
            return False
        if p == self.ko_point:
            return False
        self.board[p] = color                      # 임시 배치
        captured = False
        for nb in self.neighbors(p):
            if self.board[nb] != EMPTY and self.board[nb] != color:
                _, libs = self.group_and_liberties(nb)
                if not libs:
                    captured = True
                    break
        if not captured:
            _, libs = self.group_and_liberties(p)
            if not libs:
                self.board[p] = EMPTY
                return False                       # 자살 금지
        self.board[p] = EMPTY
        return True

    # ---------- 착수 ----------
    def play(self, p: int) -> bool:
        """성공 True, 불법수 False (상태 변경 없음)."""
        if not self.is_legal(p):
            return False
        color = self.to_play
        self._snapshot()
        self.board[p] = color
        captured_stones = []
        for nb in self.neighbors(p):
            if self.board[nb] != EMPTY and self.board[nb] != color:
                grp, libs = self.group_and_liberties(nb)
                if not libs:
                    for g in grp:
                        if self.board[g] != EMPTY:
                            self.board[g] = EMPTY
                            captured_stones.append(g)
        self.captures[color] += len(captured_stones)
        # 단순코 판단: 돌 하나만 잡고, 놓은 돌도 기 1개인 돌 하나면 금지점 설정
        self.ko_point = None
        if len(captured_stones) == 1:
            grp, libs = self.group_and_liberties(p)
            if len(grp) == 1 and len(libs) == 1:
                self.ko_point = captured_stones[0]
        self.last_move = p
        self.pass_count = 0
        self.move_no += 1
        self.to_play = WHITE if color == BLACK else BLACK
        return True

    def pass_move(self):
        self._snapshot()
        self.pass_count += 1
        self.last_move = None
        self.ko_point = None
        self.move_no += 1
        self.to_play = WHITE if self.to_play == BLACK else BLACK

    @property
    def game_over(self) -> bool:
        return self.pass_count >= 2

    # ---------- 무르기 ----------
    def _snapshot(self):
        self.history.append((copy.copy(self.board), self.to_play,
                             dict(self.captures), self.ko_point,
                             self.pass_count, self.last_move, self.move_no))

    def undo(self) -> bool:
        if not self.history:
            return False
        (self.board, self.to_play, self.captures, self.ko_point,
         self.pass_count, self.last_move, self.move_no) = self.history.pop()
        return True

    # ---------- 집 계산 (면법, 데드스톤 자동 판정 없음) ----------
    def score(self) -> tuple:
        """(흑집, 백집) 반환. 코미 6.5는 백에게."""
        black_area = sum(1 for v in self.board if v == BLACK)
        white_area = sum(1 for v in self.board if v == WHITE) + KOMI
        seen = set()
        for p in range(self.size * self.size):
            if self.board[p] != EMPTY or p in seen:
                continue
            stack, region = [p], []                 # 빈 영역 탐색
            seen.add(p)
            borders = set()
            while stack:
                cur = stack.pop()
                region.append(cur)
                for nb in self.neighbors(cur):
                    v = self.board[nb]
                    if v == EMPTY:
                        if nb not in seen:
                            seen.add(nb)
                            stack.append(nb)
                    else:
                        borders.add(v)
            if borders == {BLACK}:
                black_area += len(region)
            elif borders == {WHITE}:
                white_area += len(region)
        return black_area, white_area

    # ---------- 데드스톤 자동 판정 ----------
    def _groups(self, board):
        """보드 전체 무리 목록: [(color, [points], {liberties}), ...]"""
        seen = set()
        groups = []
        n = len(board)
        for p in range(n):
            if board[p] == EMPTY or p in seen:
                continue
            color = board[p]
            stack, grp = [p], []
            seen.add(p)
            libs = set()
            while stack:
                cur = stack.pop()
                grp.append(cur)
                x, y = cur % self.size, cur // self.size
                for nx, ny in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
                    if 0 <= nx < self.size and 0 <= ny < self.size:
                        nb = ny * self.size + nx
                        v = board[nb]
                        if v == EMPTY:
                            libs.add(nb)
                        elif v == color and nb not in seen:
                            seen.add(nb)
                            stack.append(nb)
            groups.append((color, grp, libs))
        return groups

    def _eye_spaces(self, board, grp):
        """grp 무리의 '눈(눈거리)' 목록.
        눈 = 빈 점들의 영역인데, 그 영역에 인접한 돌이 전부 grp 소속.
        (내 돌로만 에워싸인 빈 영역 = 내가 못 잡는 눈)"""
        grp_set = set(grp)
        n = len(board)
        seen = set()
        eyes = []
        for p in range(n):
            if board[p] != EMPTY or p in seen:
                continue
            # 빈 영역 탐색
            stack, region = [p], []
            seen.add(p)
            borders_grp = True
            while stack:
                cur = stack.pop()
                region.append(cur)
                x, y = cur % self.size, cur // self.size
                for nx, ny in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
                    if 0 <= nx < self.size and 0 <= ny < self.size:
                        nb = ny * self.size + nx
                        v = board[nb]
                        if v == EMPTY:
                            if nb not in seen:
                                seen.add(nb)
                                stack.append(nb)
                        elif nb not in grp_set:
                            borders_grp = False   #grp 밖 돌이 접함 → 내 눈 아님
            if borders_grp and region:
                eyes.append(region)
        return eyes

    def _benson_alive(self, board):
        """Benson 알고리즘(단순화): '확실하게 산 돌' 무리 포인트 집합.
        각 무리에 '눈(내 돌로만 에워싸인 빈 영역)'이 2개 이상이면 산 돌.
        (눈 2개 = 상대가 못 잡는 확정 생사)"""
        alive = set()
        for color, grp, libs in self._groups(board):
            eyes = self._eye_spaces(board, grp)
            if len(eyes) >= 2:
                alive.update(grp)
        return alive

    def find_dead_stones(self, board=None):
        """데드스톤(죽은 돌) 포인트 집합 반환.
        죽은 돌 = '상대 진영 안에 갇힌 포로' 무리.
        판정: ① 눈(내 돌로만 에워싸인 빈 영역)이 0개
              ② '이 무리를 빼면 기 영역이 테두리(바깥)와 연결된다' → 벽이 아님
                 (=self가 에워싼 벽이 아니라 남의 진영 안에 들어간 포로)
        눈 있거나, 자기 자신이 영역의 벽이면 살림(보수적)."""
        if board is None:
            board = self.board
        n = self.size
        dead = set()
        for color, grp, libs in self._groups(board):
            eyes = self._eye_spaces(board, grp)
            if eyes:
                continue                          # 눈 있음 → 살림
            if not libs:
                dead.update(grp)                  # 기 0 (이론적)
                continue
            # '이 무리를 빼고' 기에서 flood-fill → 테두리 도달하는지
            # 도달 = 이 무리는 벽이 아님(남의 진영 안 포로) → 죽은 돌
            grp_set = set(grp)
            temp = list(board)
            for p in grp:
                temp[p] = EMPTY
            reaches_border = False
            visited = set()
            stack = []
            for lib in libs:
                if temp[lib] == EMPTY and lib not in visited:
                    visited.add(lib)
                    stack.append(lib)
            while stack and not reaches_border:
                cur = stack.pop()
                x, y = cur % n, cur // n
                if x == 0 or y == 0 or x == n - 1 or y == n - 1:
                    reaches_border = True
                    break
                for nx, ny in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
                    if 0 <= nx < n and 0 <= ny < n:
                        nb = ny * n + nx
                        if temp[nb] == EMPTY and nb not in visited:
                            visited.add(nb)
                            stack.append(nb)
            if not reaches_border:
                # 이 무리를 빼도 영역이 테두리까지 못 감 = 남의 진영 안 포로
                dead.update(grp)
        return dead

    def score_with_dead_removal(self) -> tuple:
        """데드스톤 제거 후 집 계산. (흑집, 백집, 제거된흑, 제거된백) 반환."""
        board = self.board[:]
        dead = self.find_dead_stones(board)
        removed_b = sum(1 for p in dead if board[p] == BLACK)
        removed_w = sum(1 for p in dead if board[p] == WHITE)
        for p in dead:
            board[p] = EMPTY
        # 면법으로 점수 계산 (데드스톤 제거된 보드)
        black_area = sum(1 for v in board if v == BLACK)
        white_area = sum(1 for v in board if v == WHITE) + KOMI
        seen = set()
        for p in range(self.size * self.size):
            if board[p] != EMPTY or p in seen:
                continue
            stack, region = [p], []
            seen.add(p)
            borders = set()
            while stack:
                cur = stack.pop()
                region.append(cur)
                for nb in self.neighbors(cur):
                    v = board[nb]
                    if v == EMPTY:
                        if nb not in seen:
                            seen.add(nb)
                            stack.append(nb)
                    else:
                        borders.add(v)
            if borders == {BLACK}:
                black_area += len(region)
            elif borders == {WHITE}:
                white_area += len(region)
        return black_area, white_area, removed_b, removed_w