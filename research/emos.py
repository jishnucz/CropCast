"""EMOS benchmarks, the standard statistical post-processing reference (fitted separately for each lead day):

- temperature: non-homogeneous Gaussian regression (Gneiting et al. 2005, Mon. Wea. Rev. 133, 1098), fitted by
  minimum CRPS. Mean = a + b . (GFS, ECMWF, ICON, climatology); variance = c + d * (variance of the three models).
- rain: heteroscedastic censored logistic regression on the square-root scale (Messner et al. 2014, Mon. Wea. Rev.
  142, 448; the `crch` model), fitted by maximum likelihood with left-censoring at 0 mm.

Self-check: python -m research.emos
"""
import numpy as np
from scipy import optimize, stats

from .config import QUANTILES

LV = np.array(QUANTILES)
SRC = ["gfs", "ecmwf", "icon"]
WET = 0.1  # mm; drier days count as censored at zero


def _crps_gauss(y, mu, sd):
    z = (y - mu) / sd
    return sd * (z * (2 * stats.norm.cdf(z) - 1) + 2 * stats.norm.pdf(z) - 1 / np.sqrt(np.pi))


class EMOS:
    """`sources`: the NWP models used (any non-empty subset of SRC), so a fallback can be fitted for a missing model."""

    def __init__(self, v, sources=SRC):
        self.v, self.sources = v, list(sources)

    def _X(self, g):
        self.sources = getattr(self, "sources", SRC)  # models pickled before `sources` existed used all three
        cols = [g[f"{self.v}_{s}"].values for s in self.sources] + [g[f"clim_mean_{self.v}"].values]
        X = np.sqrt(np.clip(np.column_stack(cols), 0, None)) if self.v == "precip" else np.column_stack(cols)
        return X, X[:, :len(self.sources)].std(axis=1)

    def _fit_lead(self, X, s, y):
        m, sc = X.mean(0), X.std(0) + 1e-9
        Z = np.column_stack([np.ones(len(X)), (X - m) / sc])
        b0, *_ = np.linalg.lstsq(Z, y, rcond=None)
        k = Z.shape[1]
        if self.v == "precip":
            ls = np.log(s + 0.05)

            def nll(p):
                mu, sd = Z @ p[:k], np.exp(p[k] + p[k + 1] * ls)
                cens = y <= 0
                ll = np.where(cens, stats.logistic.logcdf(-mu / sd), stats.logistic.logpdf((y - mu) / sd) - np.log(sd))
                return -ll.mean()

            p0 = np.r_[b0, np.log(np.std(y - Z @ b0) * 0.55), 0.0]
            p = optimize.minimize(nll, p0, method="L-BFGS-B").x
        else:
            s2 = s ** 2

            def crps(p):
                return _crps_gauss(y, Z @ p[:k], np.sqrt(np.exp(p[k]) + np.exp(p[k + 1]) * s2)).mean()

            p0 = np.r_[b0, np.log(np.var(y - Z @ b0)), np.log(0.1)]
            p = optimize.minimize(crps, p0, method="L-BFGS-B").x
        return m, sc, p

    def fit(self, df):
        self.par = {}
        for lead, g in df.groupby("lead"):
            X, s = self._X(g)
            y = g[f"obs_{self.v}"].values
            if self.v == "precip":
                y = np.where(y < WET, 0.0, np.sqrt(np.clip(y, 0, None)))
            self.par[int(lead)] = self._fit_lead(X, s, y)
        return self

    def params(self, df):
        """Location and scale of the predictive distribution per row (rain: of sqrt(rain), censored at 0)."""
        mu, sd = np.full(len(df), np.nan), np.full(len(df), np.nan)
        for lead, (m, sc, p) in self.par.items():
            r = (df.lead == lead).values
            if not r.any():
                continue
            X, s = self._X(df[r])
            k = X.shape[1] + 1
            mu[r] = np.column_stack([np.ones(len(X)), (X - m) / sc]) @ p[:k]
            sd[r] = np.exp(p[k] + p[k + 1] * np.log(s + 0.05)) if self.v == "precip" else np.sqrt(np.exp(p[k]) + np.exp(p[k + 1]) * s ** 2)
        return mu, sd

    def cdf(self, mu, sd, t):
        """P(Y <= t) for a threshold t (scalar or array broadcast against mu)."""
        return cdf(self.v, mu, sd, t)

    def predict(self, df, levels=LV):
        mu, sd = self.params(df)
        return ppf(self.v, mu[:, None], sd[:, None], np.asarray(levels)[None, :])


def cdf(v, mu, sd, t):
    """Predictive CDF. Rain: censored logistic on sqrt(rain); amounts below WET count as 0 mm."""
    if v == "precip":
        t = np.asarray(t, float)
        return np.where(t < 0, 0.0, stats.logistic.cdf((np.sqrt(np.clip(t, 0, None)) - mu) / sd))
    return stats.norm.cdf((t - mu) / sd)


def ppf(v, mu, sd, p):
    """Predictive quantile at probability p."""
    if v == "precip":
        return np.clip(mu + sd * stats.logistic.ppf(p), 0, None) ** 2
    return mu + sd * stats.norm.ppf(p)


def _self_check():
    """Synthetic data with a known answer: EMOS must recover the bias and the spread-skill link."""
    import pandas as pd
    rng = np.random.default_rng(0)
    n = 6000
    truth = 30 + 2 * rng.standard_normal(n)
    spread = rng.uniform(0.2, 2.0, n)
    df = pd.DataFrame({"lead": 1, "clim_mean_tmax": 30.0, "obs_tmax": truth + spread * rng.standard_normal(n)})
    for i, s in enumerate(SRC):
        df[f"tmax_{s}"] = truth - 1.5 + spread * rng.standard_normal(n) * (0.5 + 0.25 * i)
    q = EMOS("tmax").fit(df).predict(df)
    cover = ((df.obs_tmax.values >= q[:, 0]) & (df.obs_tmax.values <= q[:, -1])).mean()
    assert abs(np.median(q[:, 9] - df.obs_tmax.values)) < 0.15, "bias not removed"
    assert 0.86 < cover < 0.94, cover
    assert np.corrcoef(q[:, -1] - q[:, 0], spread)[0, 1] > 0.5, "spread not used"
    two = EMOS("tmax", ["gfs", "icon"]).fit(df)  # fallback with a model missing still works and is calibrated
    q2 = two.predict(df)
    assert 0.85 < ((df.obs_tmax.values >= q2[:, 0]) & (df.obs_tmax.values <= q2[:, -1])).mean() < 0.95
    mu, sd = two.params(df)
    assert np.allclose(two.cdf(mu, sd, q2[:, 9]), 0.5, atol=1e-9)  # cdf and quantiles agree

    rain = np.where(rng.random(n) < 0.5, 0.0, rng.gamma(1.2, 8, n))
    df = pd.DataFrame({"lead": 1, "clim_mean_precip": 5.0, "obs_precip": rain})
    for s in SRC:
        df[f"precip_{s}"] = np.clip(rain * rng.uniform(0.5, 1.5, n) + rng.gamma(0.3, 2, n) - 0.5, 0, None)
    q = EMOS("precip").fit(df).predict(df)
    assert (q >= 0).all() and (np.diff(q, axis=1) >= -1e-9).all()
    cover = ((rain >= q[:, 0]) & (rain <= q[:, -1])).mean()
    assert cover > 0.85, cover
    print("emos self-check passed (temperature coverage and rain censoring)")


if __name__ == "__main__":
    _self_check()
