"""B9 model families: M1 logistic, M2 numpy GBT, M3 CRG-CAE ensemble.

All models standardize inputs with statistics fitted only on their training rows
(fold-local preprocessing), so nothing leaks across the walk-forward boundary.
Every model exposes the same prediction contract:

    predict(X) -> {p_long, p_short, p_flat, expected_return, q10, q50, q90,
                   uncertainty}

with probabilities calibrated to sum to 1 per row. No sklearn/scipy: the GBT is
a self-contained histogram gradient-boosted regression tree.
"""
from __future__ import annotations

import numpy as np

CLIP = 8.0


# --------------------------------------------------------------------------- #
# Preprocessing
# --------------------------------------------------------------------------- #
class Standardizer:
    def __init__(self, clip: float = CLIP):
        self.clip = clip
        self.mean = None
        self.std = None

    def fit(self, X: np.ndarray) -> "Standardizer":
        self.mean = X.mean(axis=0)
        std = X.std(axis=0)
        std[std < 1e-9] = 1.0
        self.std = std
        return self

    def transform(self, X: np.ndarray) -> np.ndarray:
        return np.clip((X - self.mean) / self.std, -self.clip, self.clip)


# --------------------------------------------------------------------------- #
# M1 — multinomial logistic ridge (softmax), deterministic gradient descent
# --------------------------------------------------------------------------- #
def _softmax(z: np.ndarray) -> np.ndarray:
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / np.clip(e.sum(axis=1, keepdims=True), 1e-12, None)


class SoftmaxLogistic:
    def __init__(self, l2: float = 1.0, iters: int = 300, lr: float = 0.5, n_classes: int = 3):
        self.l2 = l2
        self.iters = iters
        self.lr = lr
        self.k = n_classes
        self.W = None

    def fit(self, Xs: np.ndarray, y: np.ndarray) -> "SoftmaxLogistic":
        n, f = Xs.shape
        design = np.hstack([np.ones((n, 1)), Xs])
        W = np.zeros((f + 1, self.k))
        Y = np.zeros((n, self.k))
        Y[np.arange(n), y] = 1.0
        pen = np.ones((f + 1, 1)) * self.l2
        pen[0] = 0.0
        for _ in range(self.iters):
            p = _softmax(design @ W)
            grad = design.T @ (p - Y) / n + pen * W / n
            W -= self.lr * grad
        self.W = W
        return self

    def proba(self, Xs: np.ndarray) -> np.ndarray:
        design = np.hstack([np.ones((Xs.shape[0], 1)), Xs])
        return _softmax(design @ self.W)


# --------------------------------------------------------------------------- #
# Ridge regressor (closed form) for expected return + residual quantiles
# --------------------------------------------------------------------------- #
class RidgeRegressor:
    def __init__(self, l2: float = 1.0):
        self.l2 = l2
        self.beta = None
        self.resid_std = 1e-6

    def fit(self, Xs: np.ndarray, y: np.ndarray) -> "RidgeRegressor":
        n, f = Xs.shape
        design = np.hstack([np.ones((n, 1)), Xs])
        a = design.T @ design + self.l2 * np.eye(f + 1)
        a[0, 0] -= self.l2
        self.beta = np.linalg.solve(a, design.T @ y)
        self.resid_std = float(np.std(y - design @ self.beta)) or 1e-6
        return self

    def predict(self, Xs: np.ndarray) -> np.ndarray:
        design = np.hstack([np.ones((Xs.shape[0], 1)), Xs])
        return design @ self.beta


# --------------------------------------------------------------------------- #
# M2 — self-contained histogram gradient-boosted regression trees
# --------------------------------------------------------------------------- #
class _Node:
    __slots__ = ("feature", "threshold_bin", "left", "right", "value")

    def __init__(self):
        self.feature = -1
        self.threshold_bin = -1
        self.left = None
        self.right = None
        self.value = 0.0


class GBTRegressor:
    def __init__(self, n_trees=120, max_depth=3, lr=0.05, bins=32, min_leaf=64, subsample=0.8, seed=0):
        self.n_trees = n_trees
        self.max_depth = max_depth
        self.lr = lr
        self.bins = bins
        self.min_leaf = min_leaf
        self.subsample = subsample
        self.seed = seed
        self.base = 0.0
        self.trees: list[_Node] = []
        self.edges = None

    def _bin(self, X: np.ndarray) -> np.ndarray:
        n, f = X.shape
        codes = np.empty((n, f), dtype=np.int16)
        for j in range(f):
            codes[:, j] = np.clip(np.searchsorted(self.edges[j], X[:, j], side="right"), 0, self.bins - 1)
        return codes

    def _fit_edges(self, X: np.ndarray) -> None:
        qs = np.linspace(0.0, 1.0, self.bins + 1)[1:-1]
        self.edges = [np.quantile(X[:, j], qs) for j in range(X.shape[1])]

    def _build(self, codes, grad, idx, depth):
        node = _Node()
        node.value = float(grad[idx].mean()) if idx.size else 0.0
        if depth >= self.max_depth or idx.size < 2 * self.min_leaf:
            return node
        best_gain, best_f, best_b = 0.0, -1, -1
        g = grad[idx]
        total_sum = g.sum()
        total_cnt = idx.size
        parent = total_sum * total_sum / total_cnt
        for j in range(codes.shape[1]):
            cj = codes[idx, j]
            sums = np.bincount(cj, weights=g, minlength=self.bins)
            cnts = np.bincount(cj, minlength=self.bins).astype(np.float64)
            left_sum = np.cumsum(sums)[:-1]
            left_cnt = np.cumsum(cnts)[:-1]
            right_sum = total_sum - left_sum
            right_cnt = total_cnt - left_cnt
            ok = (left_cnt >= self.min_leaf) & (right_cnt >= self.min_leaf)
            if not ok.any():
                continue
            gain = np.where(ok, left_sum ** 2 / np.clip(left_cnt, 1, None)
                            + right_sum ** 2 / np.clip(right_cnt, 1, None) - parent, 0.0)
            b = int(np.argmax(gain))
            if gain[b] > best_gain:
                best_gain, best_f, best_b = float(gain[b]), j, b
        if best_f < 0:
            return node
        mask = codes[idx, best_f] <= best_b
        node.feature = best_f
        node.threshold_bin = best_b
        node.left = self._build(codes, grad, idx[mask], depth + 1)
        node.right = self._build(codes, grad, idx[~mask], depth + 1)
        return node

    def _predict_tree(self, node: _Node, codes: np.ndarray) -> np.ndarray:
        out = np.empty(codes.shape[0])
        stack = [(node, np.arange(codes.shape[0]))]
        while stack:
            nd, idx = stack.pop()
            if nd.feature < 0:
                out[idx] = nd.value
                continue
            mask = codes[idx, nd.feature] <= nd.threshold_bin
            stack.append((nd.left, idx[mask]))
            stack.append((nd.right, idx[~mask]))
        return out

    def fit(self, X: np.ndarray, y: np.ndarray) -> "GBTRegressor":
        rng = np.random.default_rng(self.seed)
        self._fit_edges(X)
        codes = self._bin(X)
        self.base = float(y.mean())
        pred = np.full(y.shape[0], self.base)
        n = y.shape[0]
        m = max(self.min_leaf * 2, int(self.subsample * n))
        for _ in range(self.n_trees):
            resid = y - pred
            if m < n:
                sub = rng.choice(n, size=m, replace=False)
            else:
                sub = np.arange(n)
            tree = self._build(codes, resid, sub, 0)
            pred += self.lr * self._predict_tree(tree, codes)
            self.trees.append(tree)
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        codes = self._bin(X)
        out = np.full(X.shape[0], self.base)
        for tree in self.trees:
            out += self.lr * self._predict_tree(tree, codes)
        return out


# --------------------------------------------------------------------------- #
# Shared: map an expected return + confidence to calibrated 3-class probs
# --------------------------------------------------------------------------- #
def _edge_to_proba(expected: np.ndarray, scale: float, barrier: float) -> np.ndarray:
    """Smoothly map a signed expected return into (p_short, p_flat, p_long)."""
    scale = max(scale, 1e-9)
    z = expected / scale
    # logistic mass on direction, flat mass grows when |expected| < barrier
    p_dir = 1.0 / (1.0 + np.exp(-4.0 * (np.abs(expected) - barrier) / scale))
    up = 1.0 / (1.0 + np.exp(-2.0 * z))
    p_long = p_dir * up
    p_short = p_dir * (1.0 - up)
    p_flat = 1.0 - p_dir
    stacked = np.clip(np.column_stack([p_short, p_flat, p_long]), 1e-9, None)
    return stacked / stacked.sum(axis=1, keepdims=True)


# --------------------------------------------------------------------------- #
# Model wrappers with a uniform predict contract
# --------------------------------------------------------------------------- #
class M1Logistic:
    family = "M1"

    def __init__(self, config: dict):
        m = config["models"]["m1_logistic"]
        self.l2 = float(m["l2_lambda"])
        self.iters = int(m["max_iterations"]) * 6
        self.std = Standardizer(float(config["features"]["clip_sigma"]))
        self.clf = SoftmaxLogistic(self.l2, self.iters)
        self.reg = RidgeRegressor(self.l2)

    def fit(self, X, y_cls, y_reg):
        self.std.fit(X)
        Xs = self.std.transform(X)
        self.clf.fit(Xs, y_cls)
        self.reg.fit(Xs, y_reg)
        return self

    def predict(self, X):
        Xs = self.std.transform(X)
        p = self.clf.proba(Xs)
        expected = self.reg.predict(Xs)
        s = self.reg.resid_std
        conf = p.max(axis=1)
        return {
            "p_short": p[:, 0], "p_flat": p[:, 1], "p_long": p[:, 2],
            "expected_return": expected,
            "q10": expected - 1.2816 * s, "q50": expected, "q90": expected + 1.2816 * s,
            "uncertainty": 1.0 - conf,
        }


class M2GBT:
    family = "M2"

    def __init__(self, config: dict, seed: int = 0):
        m = config["models"]["m2_gbt"]
        self.std = Standardizer(float(config["features"]["clip_sigma"]))
        self.gbt = GBTRegressor(
            n_trees=int(m["max_trees"]), max_depth=int(m["max_depth"]),
            lr=float(m["learning_rate"]), bins=int(m["histogram_bins"]),
            min_leaf=int(m["min_leaf"]), subsample=float(m["subsample"]), seed=seed)
        self.barrier = 0.0
        self.scale = 1e-6

    def fit(self, X, y_cls, y_reg, barrier: float = 0.0):
        self.std.fit(X)
        Xs = self.std.transform(X)
        self.gbt.fit(Xs, y_reg)
        self.scale = float(np.std(y_reg)) or 1e-6
        self.barrier = barrier
        return self

    def predict(self, X):
        Xs = self.std.transform(X)
        expected = self.gbt.predict(Xs)
        proba = _edge_to_proba(expected, self.scale, self.barrier)
        s = self.scale
        conf = proba.max(axis=1)
        return {
            "p_short": proba[:, 0], "p_flat": proba[:, 1], "p_long": proba[:, 2],
            "expected_return": expected,
            "q10": expected - 1.2816 * s, "q50": expected, "q90": expected + 1.2816 * s,
            "uncertainty": 1.0 - conf,
        }


REGIMES = ("TREND", "MEAN_REVERSION", "HIGH_VOLATILITY", "LOW_LIQUIDITY", "NEUTRAL")


def detect_regime(feat: dict) -> np.ndarray:
    """Causal per-bar regime from already-causal features (indices by name)."""
    names = feat["names"]
    X = feat["X"]
    idx = {n: i for i, n in enumerate(names)}
    eff = X[:, idx["efficiency16"]]
    rv = X[:, idx["rv16"]]
    volz = X[:, idx.get("quote_vol_z32", idx["rv16"])]
    ac = X[:, idx["autocorr1_32"]]
    rv_hi = np.nanpercentile(rv, 75)
    regime = np.full(X.shape[0], REGIMES.index("NEUTRAL"), dtype=np.int64)
    regime[np.abs(eff) > 0.35] = REGIMES.index("TREND")
    regime[(np.abs(eff) <= 0.35) & (ac < -0.05)] = REGIMES.index("MEAN_REVERSION")
    regime[rv > rv_hi] = REGIMES.index("HIGH_VOLATILITY")
    regime[volz < -1.5] = REGIMES.index("LOW_LIQUIDITY")
    return regime


class M3CrgCae:
    """Causal Regime-Gated Cost-Aware Ensemble of M1 and M2 experts."""
    family = "CRG-CAE"

    def __init__(self, config: dict, seed: int = 0):
        self.config = config
        self.m1 = M1Logistic(config)
        self.m2 = M2GBT(config, seed=seed)
        self.weights = None  # per-regime expert weights from TRAIN-fold utility only

    def fit(self, X, y_cls, y_reg, regime, barrier: float = 0.0):
        self.m1.fit(X, y_cls, y_reg)
        self.m2.fit(X, y_cls, y_reg, barrier=barrier)
        # weight each expert per regime by TRAIN-fold directional utility (causal: train only)
        w = np.ones((len(REGIMES), 2))
        p1 = self.m1.predict(X)
        p2 = self.m2.predict(X)
        direction_true = np.sign(y_reg)
        for r in range(len(REGIMES)):
            mask = regime == r
            if mask.sum() < 50:
                continue
            for e, pe in enumerate((p1, p2)):
                pred_dir = np.sign(pe["p_long"][mask] - pe["p_short"][mask])
                util = float(np.mean(pred_dir * direction_true[mask]))
                w[r, e] = max(util, 0.0) + 1e-3
        self.weights = w / w.sum(axis=1, keepdims=True)
        return self

    def predict(self, X, regime):
        p1 = self.m1.predict(X)
        p2 = self.m2.predict(X)
        n = X.shape[0]
        w = self.weights[regime]  # (n, 2)
        out = {}
        for key in ("p_short", "p_flat", "p_long", "expected_return", "q10", "q50", "q90"):
            out[key] = w[:, 0] * p1[key] + w[:, 1] * p2[key]
        stacked = np.clip(np.column_stack([out["p_short"], out["p_flat"], out["p_long"]]), 1e-9, None)
        stacked /= stacked.sum(axis=1, keepdims=True)
        out["p_short"], out["p_flat"], out["p_long"] = stacked[:, 0], stacked[:, 1], stacked[:, 2]
        # uncertainty rises with expert disagreement and low confidence
        disagree = np.abs((p1["p_long"] - p1["p_short"]) - (p2["p_long"] - p2["p_short"]))
        out["uncertainty"] = np.clip(0.5 * (1.0 - stacked.max(axis=1)) + 0.5 * disagree, 0.0, 1.0)
        return out
