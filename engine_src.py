# tiny-checkers engine v1 — working version (pre-golf).
# Bitboard alpha-beta + TT + iterative deepening under fixed node budget.
import json
import os
import sys
import urllib.request

ENV = os.environ.get("MAKEFUN_ENV_URL") or sys.exit("no MAKEFUN_ENV_URL")
FILES = "abcdefgh"

def rankof(sq):
    return sq >> 2

def fileof(sq):
    return ((sq & 3) << 1) | ((sq >> 2) & 1)

DR = (1, 1, -1, -1)
DF = (-1, 1, -1, 1)
STEP = [-1] * 128
JUMP = [-1] * 128
JMID = [-1] * 128
for sq in range(32):
    r, f = rankof(sq), fileof(sq)
    for d in range(4):
        r1, f1 = r + DR[d], f + DF[d]
        if 0 <= r1 < 8 and 0 <= f1 < 8:
            STEP[sq * 4 + d] = r1 * 4 + (f1 >> 1)
        r2, f2 = r1 + DR[d], f1 + DF[d]
        if 0 <= r2 < 8 and 0 <= f2 < 8:
            JUMP[sq * 4 + d] = r2 * 4 + (f2 >> 1)
            JMID[sq * 4 + d] = r1 * 4 + (f1 >> 1)

CROWN = (0xF0000000, 0x0000000F)
FULL = 0xFFFFFFFF

_ADV = (0, 0, 2, 4, 7, 11, 16, 0)
MANPST = [0] * 32
KINGPST = [0] * 32
for sq in range(32):
    r, f = rankof(sq), fileof(sq)
    m = _ADV[r]
    if 2 <= r <= 5 and 2 <= f <= 5:
        m += 3
    if f == 0 or f == 7:
        m -= 1
    if r == 0:
        m += 8 if f in (2, 6) else 4 if f == 4 else 0
    MANPST[sq] = m
    c = min(f, 7 - f) + min(r, 7 - r)
    KINGPST[sq] = 3 * c - 6

MANV = 100
KINGV = 130
MATE = 100000
INF = MATE + 200

import random as _r
_zr = _r.Random(625341585)
ZP = [[[_zr.getrandbits(64) for _ in range(32)] for _ in range(2)] for _ in range(2)]
ZS = _zr.getrandbits(64)


def pack(frm, to, cr, taken):
    return frm | (to << 5) | (cr << 10) | (taken << 11)


def gen(us, them, kings, side):
    occ = us | them
    crown = CROWN[side]
    mf = 0 if side == 0 else 2
    caps = []

    def jumps(start, sq, king, first, last, occm, themm, taken):
        any_cont = False
        base = sq << 2
        for d in range(first, last + 1):
            land = JUMP[base + d]
            if land < 0 or (occm >> land) & 1:
                continue
            mid = JMID[base + d]
            if not ((themm >> mid) & 1):
                continue
            any_cont = True
            t = taken | (1 << mid)
            if (not king) and ((crown >> land) & 1):
                caps.append(pack(start, land, 1, t))
            else:
                jumps(start, land, king, first, last, occm & ~(1 << mid), themm & ~(1 << mid), t)
        if not any_cont and taken:
            caps.append(pack(start, sq, 0, taken))

    pcs = us
    while pcs:
        lsb = pcs & -pcs
        sq = lsb.bit_length() - 1
        pcs ^= lsb
        king = (kings >> sq) & 1
        first = 0 if king else mf
        last = 3 if king else mf + 1
        jumps(sq, sq, king, first, last, occ & ~lsb, them, 0)
    if caps:
        return caps
    out = []
    pcs = us
    while pcs:
        lsb = pcs & -pcs
        sq = lsb.bit_length() - 1
        pcs ^= lsb
        king = (kings >> sq) & 1
        first = 0 if king else mf
        last = 3 if king else mf + 1
        base = sq << 2
        for d in range(first, last + 1):
            to = STEP[base + d]
            if to >= 0 and not ((occ >> to) & 1):
                out.append(pack(sq, to, 1 if (not king) and ((crown >> to) & 1) else 0, 0))
    return out


def evaluate(black, white, kings, side):
    mat = 0
    pos = 0
    nb = nw = 0
    m = black
    while m:
        lsb = m & -m
        sq = lsb.bit_length() - 1
        m ^= lsb
        nb += 1
        if (kings >> sq) & 1:
            mat += KINGV
            pos += KINGPST[sq]
        else:
            mat += MANV
            pos += MANPST[sq]
    m = white
    while m:
        lsb = m & -m
        sq = lsb.bit_length() - 1
        m ^= lsb
        nw += 1
        if (kings >> sq) & 1:
            mat -= KINGV
            pos -= KINGPST[31 - sq]
        else:
            mat -= MANV
            pos -= MANPST[31 - sq]
    pieces = nb + nw
    trade = (mat * (24 - pieces)) // 96 if mat >= 0 else -((-mat * (24 - pieces)) // 96)
    score = mat + pos + trade
    return score if side == 0 else -score


# transposition table shared by every search of the whole trial, keyed by the
# position's full zobrist hash plus its no-capture count, so positions already
# solved in an earlier move (or game) are found at once. 64 bits of hash make a
# false hit practically impossible, and every entry is verified by depth/flag
# before use. The ply cap is not in the key: within 64 plies of it the scores
# could differ, but the cap so rarely binds that the depth gained dwarfs it.
TT = {}


class Search:
    __slots__ = ("black", "white", "kings", "side", "quiet", "gameply", "plycap",
                 "nodes", "limit", "aborted", "h")

    def __init__(self, black, white, kings, side, quiet, gameply, plycap):
        self.black = black
        self.white = white
        self.kings = kings
        self.side = side
        self.quiet = quiet
        self.gameply = gameply
        self.plycap = plycap
        self.nodes = 0
        self.limit = 0
        self.aborted = False
        h = 0
        m = black
        while m:
            lsb = m & -m
            sq = lsb.bit_length() - 1
            m ^= lsb
            h ^= ZP[0][1 if (kings >> sq) & 1 else 0][sq]
        m = white
        while m:
            lsb = m & -m
            sq = lsb.bit_length() - 1
            m ^= lsb
            h ^= ZP[1][1 if (kings >> sq) & 1 else 0][sq]
        if side:
            h ^= ZS
        self.h = h

    def negamax(self, depth, alpha, beta, ply):
        self.nodes += 1
        if self.limit and self.nodes >= self.limit:
            self.aborted = True
            return 0
        if self.quiet >= 40:
            return 0
        side = self.side
        us = self.black if side == 0 else self.white
        them = self.white if side == 0 else self.black
        moves = gen(us, them, self.kings, side)
        if not moves:
            return -MATE + ply
        if self.gameply >= self.plycap:
            return 0
        capture = moves[0] >> 11 != 0
        if ply >= 64 or (depth <= 0 and not capture):
            return evaluate(self.black, self.white, self.kings, side)
        if depth < 0:
            depth = 0
        h = (self.h, self.quiet)
        ent = TT.get(h)
        ttmove = -1
        if ent is not None:
            edepth, eflag, escore, emove = ent
            if edepth >= depth:
                if eflag == 1:
                    return escore
                if eflag == 2 and escore >= beta:
                    return escore
                if eflag == 3 and escore <= alpha:
                    return escore
            ttmove = emove
        kings = self.kings

        def keyf(mv):
            if mv == ttmove:
                return 1 << 24
            t = mv >> 11
            if t:
                pc = bin(t).count("1")
                kc = bin(t & kings).count("1")
                return (pc * 4 + kc) << 12
            return ((mv >> 10) & 1) << 8

        moves.sort(key=keyf, reverse=True)
        alpha0 = alpha
        best = -INF
        bestmove = moves[0]
        for mv in moves:
            frm = mv & 31
            to = (mv >> 5) & 31
            taken = mv >> 11
            fb = 1 << frm
            tb = 1 << to
            ob, ow, ok, oquiet, oh = self.black, self.white, self.kings, self.quiet, self.h
            wasking = (ok >> frm) & 1
            hh = oh ^ ZP[side][wasking][frm]
            nowking = wasking or ((mv >> 10) & 1)
            hh ^= ZP[side][nowking][to]
            tt = taken
            while tt:
                lsb = tt & -tt
                csq = lsb.bit_length() - 1
                tt ^= lsb
                hh ^= ZP[side ^ 1][(ok >> csq) & 1][csq]
            hh ^= ZS
            if side == 0:
                self.black = (self.black & ~fb & FULL) | tb
                self.white = self.white & ~taken & FULL
            else:
                self.white = (self.white & ~fb & FULL) | tb
                self.black = self.black & ~taken & FULL
            nk = ok & ~taken & FULL
            if wasking:
                nk = (nk & ~fb & FULL) | tb
            elif (mv >> 10) & 1:
                nk |= tb
            self.kings = nk
            self.quiet = 0 if taken else self.quiet + 1
            self.side = side ^ 1
            self.gameply += 1
            self.h = hh
            score = -self.negamax(depth - 1, -beta, -alpha, ply + 1)
            self.black, self.white, self.kings, self.quiet, self.h = ob, ow, ok, oquiet, oh
            self.side = side
            self.gameply -= 1
            if self.aborted:
                return 0
            if score > best:
                best = score
                bestmove = mv
            if score > alpha:
                alpha = score
            if alpha >= beta:
                break
        flag = 3 if best <= alpha0 else (2 if best >= beta else 1)
        TT[h] = (depth, flag, best, bestmove)
        return best

    def root(self, maxdepth, nodes):
        side = self.side
        us = self.black if side == 0 else self.white
        them = self.white if side == 0 else self.black
        moves = gen(us, them, self.kings, side)
        if len(moves) == 1:
            return moves[0], 0, 1
        bestmove = moves[0]
        bestscore = 0
        bestdepth = 0
        for d in range(1, maxdepth + 1):
            self.limit = 0 if d == 1 else nodes
            alpha = -INF
            scored = []
            for mv in moves:
                frm = mv & 31
                to = (mv >> 5) & 31
                taken = mv >> 11
                fb = 1 << frm
                tb = 1 << to
                ob, ow, ok, oquiet, oh = self.black, self.white, self.kings, self.quiet, self.h
                wasking = (ok >> frm) & 1
                hh = oh ^ ZP[side][wasking][frm]
                nowking = wasking or ((mv >> 10) & 1)
                hh ^= ZP[side][nowking][to]
                tt = taken
                while tt:
                    lsb = tt & -tt
                    csq = lsb.bit_length() - 1
                    tt ^= lsb
                    hh ^= ZP[side ^ 1][(ok >> csq) & 1][csq]
                hh ^= ZS
                if side == 0:
                    self.black = (self.black & ~fb & FULL) | tb
                    self.white = self.white & ~taken & FULL
                else:
                    self.white = (self.white & ~fb & FULL) | tb
                    self.black = self.black & ~taken & FULL
                nk = ok & ~taken & FULL
                if wasking:
                    nk = (nk & ~fb & FULL) | tb
                elif (mv >> 10) & 1:
                    nk |= tb
                self.kings = nk
                self.quiet = 0 if taken else self.quiet + 1
                self.side = side ^ 1
                self.gameply += 1
                self.h = hh
                sc = -self.negamax(d - 1, -INF, -alpha, 1)
                self.black, self.white, self.kings, self.quiet, self.h = ob, ow, ok, oquiet, oh
                self.side = side
                self.gameply -= 1
                if self.aborted:
                    break
                scored.append((sc, mv))
                if sc > alpha:
                    alpha = sc
            if self.aborted:
                self.aborted = False
                break
            scored.sort(key=lambda t: -t[0])
            moves = [mv for _, mv in scored]
            bestmove = moves[0]
            bestscore = scored[0][0]
            bestdepth = d
            if bestscore >= MATE - 64:
                break
        return bestmove, bestscore, bestdepth


# ------------------------------------------------------------- env interface
def parse_position(text):
    squares, side, quiet = text.split()
    black = white = kings = 0
    for i, ch in enumerate(squares):
        if ch == ".":
            continue
        if ch in "bB":
            black |= 1 << i
        else:
            white |= 1 << i
        if ch in "BW":
            kings |= 1 << i
    return black, white, kings, 0 if side == "b" else 1, int(quiet)


def sqname(sq):
    return FILES[fileof(sq)] + str(rankof(sq) + 1)


def gen_paths(us, them, kings, side):
    """Path-aware generation for env move text."""
    occ = us | them
    crown = CROWN[side]
    mf = 0 if side == 0 else 2
    caps = []

    def jumps(start, sq, king, first, last, occm, themm, taken, path):
        any_cont = False
        for d in range(first, last + 1):
            land = JUMP[sq * 4 + d]
            if land < 0 or (occm >> land) & 1:
                continue
            mid = JMID[sq * 4 + d]
            if not ((themm >> mid) & 1):
                continue
            any_cont = True
            t = taken | (1 << mid)
            if (not king) and ((crown >> land) & 1):
                caps.append((start, land, t, 1, path + [land]))
            else:
                jumps(start, land, king, first, last, occm & ~(1 << mid), themm & ~(1 << mid), t, path + [land])
        if not any_cont and taken:
            caps.append((start, sq, taken, 0, path))

    pcs = us
    while pcs:
        lsb = pcs & -pcs
        sq = lsb.bit_length() - 1
        pcs ^= lsb
        king = (kings >> sq) & 1
        first = 0 if king else mf
        last = 3 if king else mf + 1
        jumps(sq, sq, king, first, last, occ & ~lsb, them, 0, [sq])
    if caps:
        return caps
    out = []
    pcs = us
    while pcs:
        lsb = pcs & -pcs
        sq = lsb.bit_length() - 1
        pcs ^= lsb
        king = (kings >> sq) & 1
        first = 0 if king else mf
        last = 3 if king else mf + 1
        for d in range(first, last + 1):
            to = STEP[sq * 4 + d]
            if to >= 0 and not ((occ >> to) & 1):
                out.append((sq, to, 0, 1 if (not king) and ((crown >> to) & 1) else 0, [sq, to]))
    return out


def post(path, body):
    req = urllib.request.Request(ENV + path, data=json.dumps(body).encode(),
                                 headers={"content-type": "application/json"})
    return json.load(urllib.request.urlopen(req))


NODEBUDGET = int(os.environ.get("CK_NODES", "12000"))
MAXDEPTH = int(os.environ.get("CK_DEPTH", "64"))


def main():
    while True:
        g = post("/game", {})
        if g.get("status") == "done":
            return
        gn = g["game"]
        while g.get("status") == "your_move":
            legal = g["legal_moves"]
            if len(legal) == 1:
                mvtext = legal[0]
            else:
                b, w, k, side, q = parse_position(g["position"])
                us = b if side == 0 else w
                them = w if side == 0 else b
                s = Search(b, w, k, side, q, g["plies"], g["max_plies"])
                mv, sc, d = s.root(MAXDEPTH, NODEBUDGET)
                paths = gen_paths(us, them, k, side)
                mvtext = None
                target = (mv & 31, (mv >> 5) & 31, mv >> 11)
                for frm, to, taken, crowns, path in paths:
                    if (frm, to, taken) == target:
                        mvtext = "".join(sqname(x) for x in path)
                        break
                if mvtext is None or mvtext not in legal:
                    mvtext = legal[0]
            g = post("/move", {"game": gn, "move": mvtext})


if __name__ == "__main__":
    main()
