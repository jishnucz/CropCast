"""Neural post-processors: a quantile MLP (QRNN) and a small Transformer over NWP-model tokens.

Both output all quantile levels at once, made non-crossing by construction (base + cumulative softplus steps),
and are trained with the pinball loss. CPU is enough: inputs are a few dozen numbers per sample.
"""
import numpy as np
import torch
from torch import nn

from .config import QUANTILES

SRC = ["gfs", "ecmwf", "icon"]
CONTEXT = ["lead", "sin_doy", "cos_doy", "latitude", "longitude", "elevation_m"]
LV = torch.tensor(QUANTILES, dtype=torch.float32)
EPOCHS, BATCH, LR = 25, 1024, 2e-3
torch.set_num_threads(max(1, torch.get_num_threads()))


class MonotoneHead(nn.Module):
    def __init__(self, d):
        super().__init__()
        self.lin = nn.Linear(d, len(QUANTILES))

    def forward(self, h):
        z = self.lin(h)
        return torch.cat([z[:, :1], z[:, :1] + torch.cumsum(nn.functional.softplus(z[:, 1:]), dim=1)], dim=1)


class QRNN(nn.Module):
    def __init__(self, n_in):
        super().__init__()
        self.body = nn.Sequential(nn.Linear(n_in, 64), nn.GELU(), nn.Dropout(0.1), nn.Linear(64, 64), nn.GELU())
        self.head = MonotoneHead(64)

    def forward(self, x):
        return self.head(self.body(x))


class ModelTokenTransformer(nn.Module):
    """One token per NWP model ([forecast, forecast - climatology] + model embedding) and one context token."""

    def __init__(self, n_ctx, d=32):
        super().__init__()
        self.tok = nn.Linear(2, d)
        self.model_emb = nn.Parameter(torch.randn(len(SRC), d) * 0.02)
        self.ctx = nn.Linear(n_ctx, d)
        layer = nn.TransformerEncoderLayer(d, nhead=4, dim_feedforward=64, dropout=0.1, batch_first=True)
        self.enc = nn.TransformerEncoder(layer, num_layers=2)
        self.head = MonotoneHead(d)

    def forward(self, x):
        fc, ctx = x[:, :2 * len(SRC)].view(-1, len(SRC), 2), x[:, 2 * len(SRC):]
        h = torch.cat([self.ctx(ctx)[:, None], self.tok(fc) + self.model_emb], dim=1)
        return self.head(self.enc(h)[:, 0])


def _inputs(df, v, kind):
    clim = df[f"clim_mean_{v}"].values
    if kind == "transformer":
        fc = np.stack([np.stack([df[f"{v}_{s}"].values, df[f"{v}_{s}"].values - clim], 1) for s in SRC], 1)
        return np.concatenate([fc.reshape(len(df), -1), df[CONTEXT].values, clim[:, None]], 1).astype(np.float32)
    cols = [f"{v}_{s}" for s in SRC]
    X = np.column_stack([df[cols].values, df[cols].mean(1), df[cols].std(1), df[CONTEXT].values, clim])
    return X.astype(np.float32)


class NeuralPostprocessor:
    def __init__(self, kind, v, seed=0):
        self.kind, self.v, self.seed = kind, v, seed

    def fit(self, df):
        torch.manual_seed(self.seed)
        X, y = _inputs(df, self.v, self.kind), df[f"obs_{self.v}"].values.astype(np.float32)
        self.mx, self.sx = X.mean(0), X.std(0) + 1e-6
        self.my, self.sy = y.mean(), y.std() + 1e-6
        X, y = torch.from_numpy((X - self.mx) / self.sx), torch.from_numpy((y - self.my) / self.sy)
        n_ctx = X.shape[1] - 2 * len(SRC)
        self.net = ModelTokenTransformer(n_ctx) if self.kind == "transformer" else QRNN(X.shape[1])
        opt = torch.optim.AdamW(self.net.parameters(), lr=LR, weight_decay=1e-4)
        sched = torch.optim.lr_scheduler.OneCycleLR(opt, LR, total_steps=EPOCHS * int(np.ceil(len(X) / BATCH)))
        self.net.train()
        for _ in range(EPOCHS):
            for idx in torch.randperm(len(X)).split(BATCH):
                q = self.net(X[idx])
                err = y[idx, None] - q
                loss = torch.maximum(LV * err, (LV - 1) * err).mean()
                opt.zero_grad()
                loss.backward()
                opt.step()
                sched.step()
        return self

    @torch.no_grad()
    def predict(self, df):
        self.net.eval()
        X = torch.from_numpy((_inputs(df, self.v, self.kind) - self.mx) / self.sx)
        q = self.net(X).numpy() * self.sy + self.my
        return np.clip(q, 0, None) if self.v == "precip" else q


if __name__ == "__main__":
    # self-check: on synthetic data with known quantiles the network recovers the median and stays non-crossing
    import pandas as pd
    rng = np.random.default_rng(0)
    n = 40000  # similar to one CV training fold
    d = pd.DataFrame({f"tmax_{s}": rng.normal(30, 2, n) for s in SRC})
    for c in CONTEXT:
        d[c] = rng.normal(0, 1, n)
    d["clim_mean_tmax"] = 30.0
    d["obs_tmax"] = d[[f"tmax_{s}" for s in SRC]].mean(1) + rng.normal(0, 1, n)
    for kind in ("qrnn", "transformer"):
        q = NeuralPostprocessor(kind, "tmax").fit(d).predict(d)
        assert (np.diff(q, axis=1) >= -1e-5).all(), kind
        mae = np.abs(q[:, len(QUANTILES) // 2] - d.obs_tmax).mean()
        assert mae < 1.0, (kind, mae)  # noise MAE is ~0.80
        print(kind, "ok, median MAE", round(float(mae), 3))
