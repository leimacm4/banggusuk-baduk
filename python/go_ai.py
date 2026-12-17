# -*- coding: utf-8 -*-
"""바둑 AI — 몬테카를로 트리 탐색(MCTS, UCT) + 전술 편향 무작위 국수.

난이도 = 시뮬레이션 횟수: 쉬움 120 / 보통 350 / 어려움 800
추천수: 루트 자식 중 방문 많은 순 상위 N + 승률.
속도 위해 엔진(GoGame)과 별도 경량 함수 사용 (스냅샷 오버헤드 제거).
"""
from __future__ import annotations
import math
import random

EMPTY, BLACK, WHITE = 0, 1, 2
KOMI = 6.5
DIFFICULTY_SIMS = {"쉬움": 250, "보통": 600, "어려움": 1500}


def _opposite(c):
    return WHITE if c == BLACK else BLACK


class _Node:
    __slots__ = ("children", "visits", "wins", "move", "player", "untried")
    # player: 이 노드에서 '다음 수를 둘' 색 (루트 = 지금 둘 쪽)
    # untried: 아직 안 둔 합법 후보 점 목록 (None = 아직 생성 안 됨)

    def __init__(self, move=None, player=BLACK):
        self.children = {}
        self.visits = 0
        self.wins = 0.0        # '이 노드의 수를 둔 색' 기준 승수
        self.move = move       # 이 노드에 도달한 수
        self.player = player
        self.untried = None


def _neighbors_table(size: int):
    nbrs = []
    for p in range(size * size):
        x, y = p % size, p // size
        row = []
        if x > 0: row.append(p - 1)
        if x < size - 1: row.append(p + 1)
        if y > 0: row.append(p - size)
        if y < size - 1: row.append(p + size)
        nbrs.append(row)
    return nbrs


def _group_libs(board, p, nbrs):
    """p 속 같은 색 무리와 기(인접 빈 점) 집합."""
    color = board[p]
    stack, seen = [p], {p}
    lib_set = set()
    while stack:
        cur = stack.pop()
        for nb in nbrs[cur]:
            v = board[nb]
            if v == EMPTY:
                lib_set.add(nb)
            elif v == color and nb not in seen:
                seen.add(nb)
                stack.append(nb)
    return seen, lib_set


def _merged_libs(board, p, color, nbrs):
    """p에 color를 놓았을 때 합쳐진 무리의 기 집합 (보드 변경 없음).
    주의: p 자신은 이미 채워진 점이므로 기가 아니다."""
    stack, seen, lib_set = [p], {p}, set()
    while stack:
        cur = stack.pop()
        for nb in nbrs[cur]:
            if nb == p:
                continue
            v = board[nb]
            if v == EMPTY:
                lib_set.add(nb)
            elif v == color and nb not in seen:
                seen.add(nb)
                stack.append(nb)
    return lib_set


def _is_legal_fast(board, p, color, nbrs, ko):
    """ Dry-run 합법 검사: 보드 변경 없음. """
    if board[p] != EMPTY or p == ko:
        return False
    opp = _opposite(color)
    for nb in nbrs[p]:                      # 잡을 수 있으면 무조건 합법
        if board[nb] == opp:
            _, libs = _group_libs(board, nb, nbrs)
            libs.discard(p)                 # p를 채우면 상대 기가 없어지는지
            if not libs:
                return True
    return len(_merged_libs(board, p, color, nbrs)) > 0   # 자살 금지


def _is_own_eye(board, p, color, nbrs):
    for nb in nbrs[p]:
        if board[nb] != color:
            return False
    return True


def _try_place(board, p, color, nbrs):
    """실제 배치. (합법, 잡힌 돌 목록, 새 코금지지점 또는 None)."""
    if not _is_legal_fast(board, p, color, nbrs, None):
        return False, [], None
    board[p] = color
    opp = _opposite(color)
    captured = []
    for nb in nbrs[p]:
        if board[nb] == opp:
            grp, libs = _group_libs(board, nb, nbrs)
            if not libs:
                for g in grp:
                    if board[g] != EMPTY:
                        board[g] = EMPTY
                        captured.append(g)
    ko = None
    if len(captured) == 1:
        grp, libs = _group_libs(board, p, nbrs)
        if len(grp) == 1 and len(libs) == 1:
            ko = captured[0]
    return True, captured, ko


def _pick_rollout_move(board, color, nbrs, rng, last_move, ko):
    """전술 편향 무작위 수 (빠른 강화판). 못 두면 None(패스).
    ① 마지막 수 주변 아타리 잡기/탈출 ② 접전(무작위 돌 인접, 70%) ③ 완전 무작위(30%)
    주의: 보드 전체 스캔은 너무 느려서 하지 않는다 — 트리 탐색(시뮬 횟수)이 커버."""
    opp = _opposite(color)
    n = len(board)
    # 1) 마지막 수 주변 전술 (아타리 잡기 / 아타리 탈출)
    if last_move is not None and rng.random() < 0.85:
        for nb in nbrs[last_move]:
            if board[nb] == opp:
                _, libs = _group_libs(board, nb, nbrs)
                if len(libs) == 1:
                    lib = next(iter(libs))
                    if _is_legal_fast(board, lib, color, nbrs, ko):
                        return lib
            elif board[nb] == color:
                _, libs = _group_libs(board, nb, nbrs)
                if len(libs) == 1:
                    lib = next(iter(libs))
                    if _is_legal_fast(board, lib, color, nbrs, ko) \
                            and not _is_own_eye(board, lib, color, nbrs):
                        return lib
    # 2) 무작위 (접전 편향: 무작위 점이 돌이면 그 인접 빈 점, 70%)
    for _ in range(12):
        if rng.random() < 0.7:
            p0 = rng.randrange(n)
            if board[p0] != EMPTY:
                cands = [nb for nb in nbrs[p0] if board[nb] == EMPTY and nb != ko]
                p = rng.choice(cands) if cands else rng.randrange(n)
            else:
                p = p0
        else:
            p = rng.randrange(n)
        if board[p] != EMPTY or p == ko:
            continue
        if _is_own_eye(board, p, color, nbrs):
            continue
        if not _is_legal_fast(board, p, color, nbrs, ko):
            continue
        if len(_merged_libs(board, p, color, nbrs)) <= 1 and rng.random() < 0.8:
            continue                        # 자살수 회피
        return p
    return None


def _rollout(board, to_play, nbrs, rng, max_moves=100):
    """무작위 국수 후 면법 점수 (흑, 백+komi)."""
    board = board[:]
    ko, last, passes, moves = None, None, 0, 0
    while moves < max_moves and passes < 2:
        color = to_play
        mv = _pick_rollout_move(board, color, nbrs, rng, last, ko)
        if mv is None:
            passes += 1
            ko, last = None, None
        else:
            ok, _, new_ko = _try_place(board, mv, color, nbrs)
            if ok:
                ko, last, passes = new_ko, mv, 0
            else:
                ko, last, passes = None, None, passes + 1
        moves += 1
        to_play = _opposite(color)
    # 면법 계산 (코미 없음 — 무작위 국수에서는 코미가 노이즈)
    black = sum(1 for v in board if v == BLACK)
    white = sum(1 for v in board if v == WHITE)
    seen = set()
    for p in range(len(board)):
        if board[p] != EMPTY or p in seen:
            continue
        stack, region, borders = [p], [], set()
        seen.add(p)
        while stack:
            cur = stack.pop()
            region.append(cur)
            for nb in nbrs[cur]:
                v = board[nb]
                if v == EMPTY:
                    if nb not in seen:
                        seen.add(nb)
                        stack.append(nb)
                else:
                    borders.add(v)
        # 한 색만 경계하는 빈 점만 진영으로 처리
        if borders == {BLACK}:
            black += len(region)
        elif borders == {WHITE}:
            white += len(region)
    return black, white


def _uct_select(node, c=1.4):
    best, best_v = None, -1e9
    total = node.visits
    for mv, ch in node.children.items():
        if ch.visits == 0:
            return mv                      # 한 번도 안 돌아본 수 우선
        v = ch.wins / ch.visits + c * math.sqrt(math.log(total + 1) / ch.visits)
        if v > best_v:
            best_v, best = v, mv
    return best


def _near_candidates(b, ko, nbrs, n):
    """'기존 돌에서 2칸 이내의 빈 점' 후보 목록. 돌이 없으면 전체 빈 점."""
    near = set()
    for p in range(n):
        if b[p] != EMPTY:
            for nb in nbrs[p]:
                if b[nb] == EMPTY and nb != ko:
                    near.add(nb)              # 돌과 인접(1칸)
                for nb2 in nbrs[nb]:
                    if b[nb2] == EMPTY and nb2 != ko:
                        near.add(nb2)         # 2칸
    return sorted(near) if near else \
        [p for p in range(n) if b[p] == EMPTY and p != ko]


class GoAI:
    def __init__(self, size=19, difficulty="보통", seed=None):
        self.size = size
        self.difficulty = difficulty
        self.sims = DIFFICULTY_SIMS.get(difficulty, 350)
        self.rng = random.Random(seed)
        self.nbrs = _neighbors_table(size)

    def _mcts_root(self, board, to_play, ko=None, last_move=None):
        """현재 보드에서 MCTS 트리를 구축·실행하고 루트 노드를 반환.
        think()와 win_rate()가 함께 사용한다."""
        root = _Node(player=to_play)
        b = board
        n = len(b)
        # 루트 후보 제한: 보드가 크면 모든 수를 다 탐험할 수 없으므로
        # '기존 돌에서 2칸 이내의 빈 점' + '잡을 수 있는 점(적 아타리)'만 후보로.
        if not any(v != EMPTY for v in b):
            # 빈 보드: 별점만 두 후보로 (19×19는 9개 별점)
            lo = 3 if self.size >= 13 else 2
            hi = self.size - 1 - lo
            mid = self.size // 2
            root.untried = [y * self.size + x
                            for x in (lo, mid, hi) for y in (lo, mid, hi)]
        else:
            opp = _opposite(to_play)
            cap_moves = set()
            for p in range(n):
                if b[p] == EMPTY:
                    for nb in self.nbrs[p]:
                        if b[nb] == opp:
                            _, libs = _group_libs(b, nb, self.nbrs)
                            if len(libs) == 1 and p in libs:
                                cap_moves.add(p)      # 이 점으로 잡을 수 있음
            near = set(_near_candidates(b, ko, self.nbrs, n))
            cand = sorted(near | cap_moves)
            root.untried = cand
        for _ in range(self.sims):
            nb = b[:]
            node = root
            path = [root]
            cur_ko, cur_last, cur_player = ko, last_move, to_play
            # 하강: '모든 수가 다 탐험된' 노드에서만 자식으로 내려감
            bad = False
            while node.children and not node.untried:
                mv = _uct_select(node)
                child = node.children[mv]
                ok, _, cur_ko = _try_place(nb, mv, cur_player, self.nbrs)
                if not ok:
                    bad = True             # 이 시뮬레이션은 버림
                    break
                node = child
                path.append(node)
                cur_player = node.player
                cur_last = mv
            if bad:
                continue
            # 확장: 이 노드의 미탐험 수 하나를 자식으로
            # (하위 노드도 '돌 근처 점'으로 후보를 제한 — 그래야 트리가 깊어짐)
            if node.untried is None:
                node.untried = _near_candidates(nb, cur_ko, self.nbrs, len(nb))
            if node.untried:
                i = self.rng.randrange(len(node.untried))
                mv = node.untried.pop(i)
                if _is_legal_fast(nb, mv, cur_player, self.nbrs, cur_ko):
                    child = _Node(move=mv, player=_opposite(cur_player))
                    node.children[mv] = child
                    path.append(child)
                    ok, _, cur_ko = _try_place(nb, mv, cur_player, self.nbrs)
                    if not ok:
                        continue
                    cur_player = _opposite(cur_player)
                    cur_last = mv
                else:
                    # 불법 후보는 버리고 현재 상태에서 국수
                    pass
            # 국수 + 역전파
            bl, bw = _rollout(nb, cur_player, self.nbrs, self.rng)
            winner = BLACK if bl > bw else WHITE
            for nd in path:
                nd.visits += 1
                # wins는 '이 노드의 수를 둔 색' 기준 (부모가 고를 때 그대로 비교 가능)
                if nd.move is not None and _opposite(nd.player) == winner:
                    nd.wins += 1.0
        return root

    def think(self, board, to_play, ko=None, last_move=None, top_n=3):
        """현재 보드에서 MCTS.
        반환: (best_move 또는 None, [(move, 방문수, 승률), ... 상위 top_n])"""
        root = self._mcts_root(board, to_play, ko, last_move)
        # 추천 목록: wins/visits = '이 수를 둔 색(to_play)' 기준 승률 (정상)
        stats = [(mv, ch.visits, ch.wins / ch.visits)
                 for mv, ch in root.children.items() if ch.visits > 0]
        stats.sort(key=lambda t: -t[1])
        best = stats[0][0] if stats else None
        return best, stats[:top_n]

    def win_rate(self, board, to_play, ko=None, last_move=None, sims=None):
        """현재 반상의 '흑 기준' 승률 (0~1)을 MCTS로 추정.
        sims=None이면 난이도 기본값. 시뮬레이션이 적을수록 빠르지만 거칠다.
        보드가 완전히 비었으면 0.5(동률)로 둔다."""
        if not any(v != EMPTY for v in board):
            return 0.5
        old = self.sims
        if sims is not None:
            self.sims = sims
        try:
            root = self._mcts_root(board, to_play, ko, last_move)
        finally:
            self.sims = old
        tot_v = sum(ch.visits for ch in root.children.values())
        if tot_v == 0:
            return 0.5
        # 자식 wins는 '그 수를 둔 색(to_play)' 기준 → to_play 승률
        tp_win = sum(ch.wins for ch in root.children.values()) / tot_v
        return tp_win if to_play == BLACK else 1.0 - tp_win