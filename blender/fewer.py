"""A grid of heights as few triangles: small ones where the ground is uneven and seen from close by, large ones elsewhere, without gaps between them.

The square is cut along its diagonal, every half again through the middle of its long side, and so on. A cut is made where the ground is further from
the straight line than it may be there, and wherever a smaller cut inside it has to be made, so that the triangles always meet.
"""
import numpy as np


def triangles(height, allowed):
    """Row and column of every corner that is used, and the triangles between them. `height` and `allowed`, how far off it may be at every point, have 2^k + 1 rows and columns."""
    n = height.shape[0]
    assert height.shape == (n, n) and (n - 1) & (n - 2) == 0, "the grid needs 2^k + 1 rows and columns"
    need = np.zeros((n, n), "f4")  # how many times further off than allowed the ground would be without a cut here
    z, allowed = height.astype("f4"), np.maximum(allowed.astype("f4"), 1e-6)
    s = 1
    while s < n - 1:
        d = 2 * s
        # the middles of sides that run along the grid
        for turn in (False, True):
            h, e, a = (v.T if turn else v for v in (z, need, allowed))
            here = e[::d, s::d]
            off = np.abs(h[::d, s::d] - (h[::d, :-1:d] + h[::d, d::d]) / 2) / a[::d, s::d]
            if s > 1:
                q = s // 2
                for down in (-q, q):
                    for right in (-q, q):
                        rows = np.arange(0, n, d) + down
                        ok = (rows >= 0) & (rows < n)
                        off[ok] = np.maximum(off[ok], e[rows[ok]][:, s + right :: d][:, : off.shape[1]])
            here[...] = np.maximum(here, off)
        # the middles of squares; which of the two diagonals is the long side goes by turns
        centre = z[s::d, s::d]
        k = (np.add.outer(np.arange(centre.shape[0]), np.arange(centre.shape[1])) & 1).astype(bool)
        line = np.where(k, z[:-1:d, d::d] + z[d::d, :-1:d], z[:-1:d, :-1:d] + z[d::d, d::d]) / 2
        off = np.abs(centre - line) / allowed[s::d, s::d]
        need[s::d, s::d] = np.maximum.reduce([off, need[:-1:d, s::d], need[d::d, s::d], need[s::d, :-1:d], need[s::d, d::d]])
        s = d
    top = n - 1
    corner = lambda r, c: r * n + c
    todo = np.array([[corner(0, 0), corner(top, top), corner(0, top)], [corner(top, top), corner(0, 0), corner(top, 0)]], "i8")  # the long side first, then the point over it
    done, flat = [], need.ravel()
    while len(todo):
        a, b, c = todo.T
        r, q = a // n + b // n, a % n + b % n
        can = ((r | q) & 1) == 0
        middle = np.where(can, (r // 2) * n + q // 2, 0)
        cut = can & (flat[middle] > 1)
        done.append(todo[~cut])
        a, b, c, m = a[cut], b[cut], c[cut], middle[cut]
        todo = np.concatenate([np.stack([c, a, m], 1), np.stack([b, c, m], 1)])
    faces = np.concatenate(done)
    return faces


def compact(faces, keep):
    """Only the faces for which `keep` is true, with their corners numbered anew. Returns the old number of every corner, and the faces."""
    used, index = np.unique(faces[keep], return_inverse=True)
    return used, index.reshape(-1, 3)
