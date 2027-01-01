"""What can show from the plot: everything that rises over all that stands nearer, seen from anywhere the page lets you go without leaving the plot."""
import math

import numpy as np

MIDDLE, AROUND, HIGHEST = (-6.0, 8.0), 40.0, 14.0  # land.ts leaves out the trees that cannot show as long as the eye is inside this
STEP = math.radians(0.25)


def eyes(ground):
    """Places to look from, standing, higher, and as high as it goes: the middle, three rings round it and the jetty. `ground` gives the height of the ground."""
    spots = [MIDDLE, (-12.2, 31.2), *((MIDDLE[0] + AROUND * r * math.cos(a + 2 * r), MIDDLE[1] + AROUND * r * math.sin(a + 2 * r)) for r in (0.3, 0.65, 0.97) for a in np.arange(8) * math.tau / 8)]
    return [(x, y, z) for x, y in spots for z in (max(float(ground(np.array([x]), np.array([y]))[0]), 0.6) + 1.7, 9.0, HIGHEST)]


def over_all_nearer(things, blocking, places):
    """`things` are rows of x, y, how high they reach, and half their width; `blocking` the same for what hides the things behind it. True for every thing that shows from one of the places."""
    shows = np.zeros(len(things), bool)
    for eye in places:
        d = blocking[:, :2] - eye[:2]
        r = np.maximum(np.hypot(d[:, 0], d[:, 1]), 0.5)
        middle, half = np.arctan2(d[:, 1], d[:, 0]) + math.pi, np.arctan(blocking[:, 3] / r)
        first, last = np.ceil((middle - half) / STEP - 0.5).astype(int), np.floor((middle + half) / STEP - 0.5).astype(int)
        last = np.maximum(last, first)
        count = last - first + 1
        of = np.repeat(np.arange(len(blocking)), count)
        bin_ = (first[of] + np.arange(len(of)) - np.repeat(np.cumsum(count) - count, count)) % round(math.tau / STEP)
        key = bin_ * 1e6 + r[of]
        order = np.argsort(key)
        key, slope = key[order], ((blocking[:, 2] - eye[2]) / r)[of][order]
        top = np.maximum.accumulate(slope + bin_[order] * 1e4)  # the steepest so far, for each direction by itself
        d = things[:, :2] - eye[:2]
        r = np.maximum(np.hypot(d[:, 0], d[:, 1]), 0.5)
        middle, half, rise = np.arctan2(d[:, 1], d[:, 0]) + math.pi, np.arctan(things[:, 3] / r), (things[:, 2] - eye[2]) / r
        for side in (-0.7, 0, 0.7):
            bin_ = np.floor((middle + side * half) / STEP).astype(int) % round(math.tau / STEP)
            at = np.searchsorted(key, bin_ * 1e6 + r * 0.995) - 1
            nearer = np.where((at >= 0) & (key[at] >= bin_ * 1e6), top[at] - bin_ * 1e4, -9.0)
            shows |= rise > nearer - 0.002
    return shows
