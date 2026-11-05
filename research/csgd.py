"""EMOS for rain with a censored, shifted gamma distribution (Scheuerer and Hamill, 2015, Mon. Wea. Rev. 143, 4578),
the usual alternative to the censored logistic in research/emos.py.

    Y = max(0, Z - delta),   Z ~ Gamma with mean mu and standard deviation sigma
    mu    = softplus(a0 + a . standardised(GFS, ECMWF, ICON, climatology))     (rain in mm, not its square root)
    sigma = softplus(b0) + softplus(b1) * mu + softplus(b2) * spread / sd(spread)
    delta = softplus(d0)

fitted for each lead by maximum likelihood; a dry day contributes P(Z <= delta). Inputs and training truth are those of
the served rain EMOS (IMD gridded rain on the 08:30 window, via research.evaluate.fit_frame).

Self-check: python -m research.csgd
"""
import numpy as np
from scipy import optimize, special, stats

from .emos import SRC, WET


def softplus(x):
    return np.logaddexp(0.0, x)


class CSGD:
    v = "precip"

    def __init__(self, sources=SRC):
        self.sources = list(sources)

    def _X(self, g):
        cols = [g[f"precip_{s}"].values for s in self.sources] + [g["clim_mean_precip"].values]
        X = np.clip(np.column_stack(cols), 0, None)
        return X, X[:, :len(self.sources)].std(axis=1)

    @staticmethod
    def _unpack(p, Z, ss):
        k = Z.shape[1]
        mu = softplus(Z @ p[:k]) + 1e-3
        sigma = softplus(p[k]) + softplus(p[k + 1]) * mu + softplus(p[k + 2]) * ss + 1e-3
        return mu, sigma, softplus(p[k + 3])

    def _fit_lead(self, X, s, y):
        m, sc, s_sd = X.mean(0), X.std(0) + 1e-9, s.std() + 1e-9
        Z, ss = np.column_stack([np.ones(len(X)), (X - m) / sc]), s / s_sd
        wet = y > 0

        def nll(p):
            mu, sigma, delta = self._unpack(p, Z, ss)
            shape, scale = (mu / sigma) ** 2, sigma ** 2 / mu
            ll = np.where(wet, stats.gamma.logpdf(np.where(wet, y, 1.0) + delta, shape, scale=scale),
                          np.log(np.clip(special.gammainc(shape, delta / scale), 1e-300, 1.0)))
            return -ll.mean()

        p0 = np.r_[np.log(np.expm1(max(y.mean(), 0.2))), np.zeros(Z.shape[1] - 1), 0.0, 0.0, -1.0, -1.0]
        return m, sc, s_sd, optimize.minimize(nll, p0, method="L-BFGS-B").x

    def fit(self, df):
        self.par = {}
        for lead, g in df.groupby("lead"):
            X, s = self._X(g)
            y = g["obs_precip"].values
            self.par[int(lead)] = self._fit_lead(X, s, np.where(y < WET, 0.0, np.clip(y, 0, None)))
        return self

    def params(self, df):
        """(mu, sigma, delta) per row."""
        out = np.full((3, len(df)), np.nan)
        for lead, (m, sc, s_sd, p) in self.par.items():
            r = (df.lead == lead).values
            if r.any():
                X, s = self._X(df[r])
                out[0, r], out[1, r], out[2, r] = self._unpack(p, np.column_stack([np.ones(len(X)), (X - m) / sc]), s / s_sd)
        return out

    def predict(self, df, levels):
        mu, sigma, delta = self.params(df)
        shape, scale = (mu / sigma) ** 2, sigma ** 2 / mu
        q = stats.gamma.ppf(np.asarray(levels)[None, :], shape[:, None], scale=scale[:, None]) - delta[:, None]
        return np.clip(q, 0, None)

    def cdf(self, df, t):
        """P(Y <= t) for a threshold t >= 0."""
        mu, sigma, delta = self.params(df)
        return stats.gamma.cdf(t + delta, (mu / sigma) ** 2, scale=sigma ** 2 / mu)


def self_check():
    """On rain drawn from a known censored shifted gamma, the fitted model is calibrated: rain exceeds its 75% and 90%
    quantiles about 25% and 10% of the time, and its chance of a dry day matches the observed share. (A central
    interval is not the test: with a point mass at 0 mm its lower end is 0 on dry-prone days.)"""
    import pandas as pd
    rng = np.random.default_rng(1)
    n = 6000
    signal = rng.gamma(0.8, 6.0, n)
    df = pd.DataFrame({f"precip_{s}": signal * rng.lognormal(0, 0.4, n) for s in SRC})
    df["clim_mean_precip"], df["lead"] = 5.0, 1
    mu, sigma, delta = 0.9 * signal + 0.5, 0.6 * signal + 1.0, 1.5
    z = rng.gamma((mu / sigma) ** 2, sigma ** 2 / mu)
    df["obs_precip"] = np.clip(z - delta, 0, None)
    tr, te = df.iloc[:4000], df.iloc[4000:]
    m = CSGD().fit(tr)
    q = m.predict(te, [0.75, 0.9])
    y = te.obs_precip.values
    above75, above90 = float((y > q[:, 0]).mean()), float((y > q[:, 1]).mean())
    p_dry = float(m.cdf(te, 0.0999).mean())
    assert abs(above75 - 0.25) < 0.03 and abs(above90 - 0.10) < 0.025, (above75, above90)
    assert abs(p_dry - float((y < WET).mean())) < 0.04, (p_dry, (y < WET).mean())
    print(f"csgd self-check passed (rain above the 75% / 90% quantiles {above75:.2f} / {above90:.2f}; "
          f"chance of a dry day {p_dry:.2f} vs {(y < WET).mean():.2f} observed)")


if __name__ == "__main__":
    self_check()
