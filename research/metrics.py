"""Scoring functions. Forecasts are arrays of quantiles, shape (n, len(levels))."""
import numpy as np
import pandas as pd
from scipy import stats


def qs_crps(y, q, levels):
    """Quantile score averaged over levels, times 2 - a CRPS approximation; equals MAE for a point forecast."""
    y = np.asarray(y)[:, None]
    lv = np.asarray(levels)[None, :]
    pin = np.where(y >= q, lv * (y - q), (1 - lv) * (q - y))
    return 2 * pin.mean(axis=1)


def prob_exceed(q, levels, t, op):
    """P(Y >= t) or P(Y < t) from quantiles by linear interpolation of the CDF; tails get half the outer mass."""
    lv = np.asarray(levels)
    lo, hi = lv[0] / 2, 1 - (1 - lv[-1]) / 2
    cdf = np.array([np.interp(t, row, lv, left=lo, right=hi) if row[-1] > row[0] else (lo if t < row[0] else hi)
                    for row in q])
    return 1 - cdf if op == ">=" else cdf


def brier(p, o):
    return np.mean((p - o) ** 2)


def roc_auc(p, o):
    o = np.asarray(o, bool)
    if o.all() or not o.any():
        return np.nan
    r = stats.rankdata(p)
    return (r[o].sum() - o.sum() * (o.sum() + 1) / 2) / (o.sum() * (~o).sum())


def relative_economic_value(p, o, clim_rate, ratios):
    """Cost-loss relative economic value (Richardson 2000) at each cost/loss ratio, using the best threshold."""
    o = np.asarray(o, bool)
    out = []
    for a in ratios:
        e_clim = min(a, clim_rate)
        e_perf = clim_rate * a
        best = -np.inf
        for t in np.linspace(0.05, 0.95, 19):
            act = p >= t
            hits, fa, miss = (act & o).mean(), (act & ~o).mean(), (~act & o).mean()
            e_fc = (hits + fa) * a + miss
            if e_clim > e_perf:
                best = max(best, (e_clim - e_fc) / (e_clim - e_perf))
        out.append(best)
    return np.array(out)


def bss_ci(p, p_ref, o, dates, block=7, n=1000, seed=0):
    """95% CI of the Brier skill score 1 - BS(p)/BS(p_ref), resampling whole days in 7-day blocks (cases on the same
    day, at nearby locations and leads, are not independent). Rare events give wide intervals, as they should."""
    se, sr = pd.Series((p - o) ** 2), pd.Series((p_ref - o) ** 2)
    a, b = se.groupby(dates).sum().values, sr.groupby(dates).sum().values
    rng = np.random.default_rng(seed)
    nb = int(np.ceil(len(a) / block))
    starts = rng.integers(0, max(1, len(a) - block + 1), size=(n, nb))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]).reshape(n, -1)[:, :len(a)]
    num, den = a[idx].sum(axis=1), b[idx].sum(axis=1)
    bss = 1 - num[den > 0] / den[den > 0]
    return [float(x) for x in np.percentile(bss, [2.5, 97.5])] if len(bss) else [float("nan")] * 2


def block_bootstrap_ci(d, block=7, n=2000, seed=0):
    """95% CI of the mean of a daily series d via moving-block bootstrap."""
    d = np.asarray(d)
    rng = np.random.default_rng(seed)
    nb = int(np.ceil(len(d) / block))
    starts = rng.integers(0, len(d) - block + 1, size=(n, nb))
    means = np.array([np.concatenate([d[s:s + block] for s in row])[:len(d)].mean() for row in starts])
    return np.percentile(means, [2.5, 97.5])


def diebold_mariano(d, lag=7):
    """Two-sided DM test on a daily loss-difference series with Newey-West variance."""
    d = np.asarray(d)
    n, mean = len(d), np.mean(d)
    e = d - mean  # demeaned only for the variance; the statistic uses the raw mean
    v = e @ e / n
    for k in range(1, lag + 1):
        v += 2 * (1 - k / (lag + 1)) * (e[k:] @ e[:-k]) / n
    stat = mean / np.sqrt(v / n) if v > 0 else 0.0
    return stat, 2 * (1 - stats.norm.cdf(abs(stat)))


if __name__ == "__main__":
    lv = np.linspace(0.05, 0.95, 19)
    y = np.array([3.0, -1.0])
    point = np.repeat(np.array([[1.0], [1.0]]), len(lv), axis=1)
    assert np.allclose(qs_crps(y, point, lv), np.abs(y - 1.0))
    # normal(0,1) quantiles: QS-CRPS within 5% of the exact CRPS (0.2337 at y=0) on the 19-level grid
    qn = stats.norm.ppf(lv)[None, :]
    assert abs(qs_crps(np.array([0.0]), qn, lv)[0] / 0.2337 - 1) < 0.05
    assert abs(prob_exceed(qn, lv, 0.0, ">=")[0] - 0.5) < 1e-9
    assert roc_auc(np.array([0.1, 0.9]), np.array([0, 1])) == 1.0
    rng = np.random.default_rng(1)
    assert diebold_mariano(rng.normal(0.5, 1, 500))[1] < 0.001  # clear loss difference is detected
    assert diebold_mariano(rng.normal(0.0, 1, 500))[1] > 0.01   # no difference is not flagged
    assert relative_economic_value(np.array([0.0, 1.0]), np.array([0, 1]), 0.5, [0.5])[0] == 1.0
    print("metrics self-check ok")
