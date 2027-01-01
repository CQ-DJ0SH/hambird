"""A small router for two copper layers on a fixed grid, for the signal nets of a board whose RF and power
paths are drawn by hand. It knows nothing of KiCad: pads come in as rectangles in millimetres, tracks and vias
go out as lists. Tracks run along the grid only (no diagonals), so two tracks in neighbouring cells always keep
the same distance.

The grid pitch, the track width and the clearance belong together: pitch - width has to be at least the
clearance. A via keeps the four cells beside it for its own net.
"""
from __future__ import annotations

import heapq

TOP, BOTTOM = 0, 1
FREE, WALL = 0, -1


class Grid:
    def __init__(self, width: float, height: float, pitch: float, track: float, clearance: float) -> None:
        self.pitch, self.track, self.clearance = pitch, track, clearance
        self.nx, self.ny = int(width / pitch) + 1, int(height / pitch) + 1
        # who owns a cell: FREE, WALL, or the number of a net
        self.cell = [[[FREE] * self.nx for _ in range(self.ny)] for _ in (TOP, BOTTOM)]
        self.vias: dict[tuple[int, int], int] = {}
        self.through: dict[tuple[int, int], int] = {}       # cells inside a through-hole pad: both layers are one
        self.cost = [[[1.0] * self.nx for _ in range(self.ny)] for _ in (TOP, BOTTOM)]

    def xy(self, ix: int, iy: int) -> tuple[float, float]:
        return ix * self.pitch, iy * self.pitch

    def cells(self, x0: float, y0: float, x1: float, y1: float, grow: float = 0.0):
        """The cells whose centre lies in the rectangle, grown by `grow` on every side."""
        p = self.pitch
        ax, bx = max(0, int(-(-(x0 - grow) // p))), min(self.nx - 1, int((x1 + grow) // p))
        ay, by = max(0, int(-(-(y0 - grow) // p))), min(self.ny - 1, int((y1 + grow) // p))
        for iy in range(ay, by + 1):
            for ix in range(ax, bx + 1):
                yield ix, iy

    def block(self, layers, x0, y0, x1, y1, grow: float = 0.0, net: int = WALL) -> None:
        """Keeps every other net out of the rectangle: a wall, or copper of `net`."""
        for ix, iy in self.cells(x0, y0, x1, y1, grow):
            for layer in layers:
                if self.cell[layer][iy][ix] in (FREE, net):
                    self.cell[layer][iy][ix] = net
                elif net != WALL and self.cell[layer][iy][ix] != WALL:
                    self.cell[layer][iy][ix] = WALL        # two nets claim it: nobody may pass

    def pad(self, net: int, layers, x0, y0, x1, y1) -> list[tuple[int, int, int]]:
        """Enters a pad: the cells a track of its net may end in (its centre line wholly on the pad), and around
        it the room other nets have to keep clear. Returns the cells to end in."""
        reach = self.clearance + self.track / 2
        self.block(layers, x0, y0, x1, y1, reach, net)
        inner = self.track / 2 - 0.01
        ends = [(layer, ix, iy) for ix, iy in self.cells(x0 + inner, y0 + inner, x1 - inner, y1 - inner) for layer in layers]
        if len(layers) == 2:
            for _, ix, iy in ends:
                self.through[(ix, iy)] = net
        return ends

    def _via_ok(self, net: int, ix: int, iy: int) -> bool:
        if not (1 <= ix < self.nx - 1 and 1 <= iy < self.ny - 1):
            return False
        for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):       # a via keeps the cells beside it for its own net
            if any(self.cell[layer][iy + dy][ix + dx] not in (FREE, net) for layer in (TOP, BOTTOM)):
                return False
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                other = self.vias.get((ix + dx, iy + dy))
                if other is not None and (other != net or (dx, dy) != (0, 0)):
                    return False
                if self.through.get((ix + dx, iy + dy), net) != net:
                    return False
        return True

    def route(self, net: int, sources, targets, via_cost: float = 12.0, layers=(TOP, BOTTOM), soft=None, soft_vias=None, soft_cost: float = 40.0):
        """The cheapest path from any cell of `sources` to any of `targets`, as a list of (layer, ix, iy), or None.
        A change of layer in the list is a via, unless the cell lies in a through-hole pad of the net.

        With `soft` (cells) and `soft_vias` (places) the path may also run over those cells of other nets, at a
        price: that shows which tracks stand in the way. Such a path cannot be entered as it is."""
        targets = set(targets)
        if not targets or not sources:
            return None
        tx = [t[1] for t in targets]; ty = [t[2] for t in targets]
        box = (min(tx), max(tx), min(ty), max(ty))

        def ahead(ix, iy):
            return max(box[0] - ix, 0, ix - box[1]) + max(box[2] - iy, 0, iy - box[3])

        best, came, heap = {}, {}, []
        for s in sources:
            best[s] = 0.0
            heapq.heappush(heap, (ahead(s[1], s[2]), 0.0, s, None))
        while heap:
            _, g, at, direction = heapq.heappop(heap)
            if g > best.get(at, 1e18):
                continue
            if at in targets:
                path = [at]
                while path[-1] in came:
                    path.append(came[path[-1]])
                return path[::-1]
            layer, ix, iy = at
            steps = [(layer, ix + 1, iy, 0), (layer, ix - 1, iy, 0), (layer, ix, iy + 1, 1), (layer, ix, iy - 1, 1)]
            other = 1 - layer
            if other in layers:
                if self.through.get((ix, iy)) == net or self.vias.get((ix, iy)) == net:
                    steps.append((other, ix, iy, -1))
                elif self._via_ok(net, ix, iy):
                    steps.append((other, ix, iy, -2))
            for nl, nx_, ny_, way in steps:
                if not (0 <= nx_ < self.nx and 0 <= ny_ < self.ny) or nl not in layers:
                    continue
                extra = 0.0
                if self.cell[nl][ny_][nx_] not in (FREE, net):
                    if soft is None or way < 0 or (nl, nx_, ny_) not in soft:
                        continue
                    extra = soft_cost
                if way >= 0:
                    step = extra + self.cost[nl][ny_][nx_] + (0.4 if direction is not None and direction != way and direction >= 0 else 0.0)
                    foreign = self.vias.get((nx_, ny_))
                    if foreign is not None and foreign != net:
                        if soft_vias is None or (nx_, ny_) not in soft_vias:
                            continue
                        step += soft_cost
                else:
                    step = 0.1 if way == -1 else via_cost
                ng = g + step
                nxt = (nl, nx_, ny_)
                if ng < best.get(nxt, 1e18):
                    best[nxt] = ng
                    came[nxt] = at
                    heapq.heappush(heap, (ng + ahead(nx_, ny_), ng, nxt, way if way >= 0 else direction))
        return None

    def commit(self, net: int, path) -> tuple[list, list]:
        """Enters a path found by route(): returns its straight pieces [(layer, x0, y0, x1, y1)] and vias [(x, y)]."""
        tracks, vias = [], []
        start, way = path[0], None
        for prev, cur in zip(path, path[1:]):
            step = (cur[0] - prev[0], cur[1] - prev[1], cur[2] - prev[2])
            if step != way:
                if start != prev:
                    tracks.append((start[0], *self.xy(start[1], start[2]), *self.xy(prev[1], prev[2])))
                start, way = prev, step
            if step[0]:                                             # a change of layer
                at = (cur[1], cur[2])
                if self.through.get(at) != net and at not in self.vias:
                    self.vias[at] = net
                    vias.append(self.xy(*at))
                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        for layer in (TOP, BOTTOM):
                            if self.cell[layer][at[1] + dy][at[0] + dx] == FREE:
                                self.cell[layer][at[1] + dy][at[0] + dx] = net
                start, way = cur, None
        if start != path[-1]:
            tracks.append((start[0], *self.xy(start[1], start[2]), *self.xy(path[-1][1], path[-1][2])))
        for layer, ix, iy in path:
            self.cell[layer][iy][ix] = net
        return tracks, vias
