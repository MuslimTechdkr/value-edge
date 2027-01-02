"""Recherche NBA : comparaison saison après saison. Chaque saison est prévue avec les seules saisons d'avant.

Usage : python nba_comparaison.py variables.pkl rapport.json. Matchs déjà consultés : développement uniquement, aucune valeur d'examen.
"""
import json
import pickle
import sys

import numpy as np
from scipy.optimize import minimize, minimize_scalar
from scipy.stats import norm
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from nba_variables import GROUPS

TESTS, ALPHAS, SEED, DRAWS = range(2022, 2027), (10, 100, 1000, 5000), 20270102, 4000
R = [r for r in pickle.load(open(sys.argv[1], "rb")) if r["season"] >= 2020]
S = np.array([r["season"] for r in R])
Y = np.array([r["margin"] for r in R], float)
W = Y > 0
WEEK = np.array([r["day"].isocalendar()[0] * 100 + r["day"].isocalendar()[1] for r in R])
logit = lambda p: np.log(p / (1 - p))
sig = lambda z: 1 / (1 + np.exp(-z))
NOW = np.array([logit(r["modele"]) for r in R])
col = lambda names: np.array([[r[k] for k in names] for r in R])
ALL = [k for g in GROUPS.values() for k in g]
loss = lambda p, w: -np.log(np.clip(np.where(w, p, 1 - p), 1e-6, 1))


def ridge(X, train, test):
    """Force de régularisation choisie sur la dernière saison d'apprentissage."""
    last = S[train].max()
    a, b = train & (S < last), train & (S == last)
    fit = lambda alpha, m: make_pipeline(StandardScaler(), Ridge(alpha)).fit(X[m], Y[m])
    alpha = min(ALPHAS, key=lambda v: np.mean((fit(v, a).predict(X[b]) - Y[b]) ** 2))
    model = fit(alpha, train)
    return model.predict(X[train]), model.predict(X[test]), model.predict


def probit(gap, won):
    scale = minimize_scalar(lambda s: loss(norm.cdf(gap / s), won).mean(), bounds=(5, 30), method="bounded").x
    return lambda g: norm.cdf(g / scale)


def platt(gap, won):
    m = LogisticRegression(C=1e6).fit(gap[:, None], won)
    return lambda g: m.predict_proba(g[:, None])[:, 1]


def isotonic(gap, won):
    m = IsotonicRegression(y_min=.02, y_max=.98, out_of_bounds="clip").fit(gap, won)
    return m.predict


def walk(make):
    """`make(train, test)` rend (chances, écarts) de la saison testée."""
    p, gap = np.full(len(R), np.nan), np.full(len(R), np.nan)
    for s in TESTS:
        t = S == s
        p[t], gap[t] = make(S < s, t)
    return p, gap


def by_ridge(names):
    X = col(names)

    def make(train, test):
        inside, out, _ = ridge(X, train, test)
        return probit(inside, W[train])(out), out
    return make


def by_logit(names):
    X = col(names)

    def make(train, test):
        last = S[train].max()
        fit = lambda c, m: make_pipeline(StandardScaler(), LogisticRegression(C=c, max_iter=2000)).fit(X[m], W[m])
        c = min((.001, .01, .1, 1), key=lambda v: loss(fit(v, train & (S < last)).predict_proba(X[train & (S == last)])[:, 1], W[train & (S == last)]).mean())
        p = fit(c, train).predict_proba(X[test])[:, 1]
        return p, np.full(test.sum(), np.nan)
    return make


def by_trees(names):
    X = col(names)

    def make(train, test):
        m = HistGradientBoostingRegressor(max_iter=150, learning_rate=.04, max_leaf_nodes=8, min_samples_leaf=80, l2_regularization=20, random_state=1)
        last = S[train].max()
        inner = m.fit(X[train & (S < last)], Y[train & (S < last)]).predict(X[train & (S == last)])
        link = probit(inner, W[train & (S == last)])
        out = m.fit(X[train], Y[train]).predict(X[test])
        return link(out), out
    return make


def added(names):
    """Modèle du site + variables : l'ajout est freiné, le modèle garde son échelle."""
    X = col(names)

    def make(train, test):
        mu, sd = X[train].mean(0), X[train].std(0) + 1e-9
        Z = (X - mu) / sd

        def fit(power, m):
            f = lambda b: loss(sig(NOW[m] + Z[m] @ b), W[m]).sum() + power * b @ b
            return minimize(f, np.zeros(Z.shape[1]), jac=lambda b: Z[m].T @ (sig(NOW[m] + Z[m] @ b) - W[m]) + 2 * power * b).x
        last = S[train].max()
        a, b = train & (S < last), train & (S == last)
        power = min((10, 100, 1000, 1e5), key=lambda v: loss(sig(NOW[b] + Z[b] @ fit(v, a)), W[b]).mean())
        z = NOW[test] + Z[test] @ fit(power, train)
        slope = np.polyfit(NOW[train], Y[train], 1)
        return sig(z), np.polyval(slope, z)
    return make


def ece(p, w):
    b = np.minimum(9, (p * 10).astype(int))
    return sum(abs(p[b == i].sum() - w[b == i].sum()) for i in range(10)) / len(p)


def score(p, gap, m):
    w, rng = W[m], np.random.default_rng(SEED)
    q, real = p[m], ~np.isnan(gap[m]).any()
    limit = np.quantile([ece(q, rng.random(len(q)) < q) for _ in range(1000)], .95)
    return {"n": int(m.sum()), "bons": int(((q > .5) == w).sum()), "brier": 2 * float(np.mean((q - w) ** 2)), "log_loss": float(loss(q, w).mean()),
            "ece": float(ece(q, w)), "ece_limite": float(limit), "mae": float(np.abs(gap[m] - Y[m]).mean()) if real else None,
            "rmse": float(np.sqrt(np.mean((gap[m] - Y[m]) ** 2))) if real else None}


def versus(p, q, m):
    """Gain de p sur q en perte logarithmique, tirages appariés par semaine. Positif : p est meilleur."""
    d, weeks = loss(q[m], W[m]) - loss(p[m], W[m]), np.unique(WEEK[m], return_inverse=True)[1]
    total, size = np.bincount(weeks, d), np.bincount(weeks)
    pick = np.random.default_rng(SEED).integers(0, len(size), (DRAWS, len(size)))
    return [float(d.mean()), *map(float, np.quantile(total[pick].sum(1) / size[pick].sum(1), (.025, .975)))]


def bins(p, m):
    fav, won = np.maximum(p[m], 1 - p[m]), (p[m] > .5) == W[m]
    return [[a, int(k.sum()), float(fav[k].mean()), float(won[k].mean())] for a, b in ((.5, .6), (.6, .7), (.7, .8), (.8, 1.01)) for k in [(fav >= a) & (fav < b)] if k.any()]


def main(path):
    test = np.isin(S, TESTS)
    basic = GROUPS["elo"] + GROUPS["forme"] + GROUPS["repos"]
    runs = {"Modèle du site": walk(added(["elo"])), "N0 fréquence domicile": walk(lambda a, t: (np.full(t.sum(), W[a].mean()), np.full(t.sum(), Y[a].mean()))),
            "N1 Elo": walk(by_ridge(["elo"])), "N2 logistique, tout": walk(by_logit(ALL)), "N3 Ridge + probit (sept variables)": walk(by_ridge(basic)),
            "N4 statistiques avancées": walk(by_ridge(GROUPS["stats"] + GROUPS["repos"])),
            "N4 bis stats + absents": walk(by_ridge(GROUPS["stats"] + GROUPS["repos"] + GROUPS["absents"])),
            "Ridge, tout": walk(by_ridge(ALL)), "Arbres, tout": walk(by_trees(ALL))}

    def site(a, t):
        return sig(NOW[t]), np.polyval(np.polyfit(NOW[a], Y[a], 1), NOW[t])
    runs["Modèle du site"] = walk(site)
    base = runs["Modèle du site"][0]
    for share in (.5,):
        for other in ("N2 logistique, tout", "Ridge, tout", "Arbres, tout"):
            runs[f"N5 site + {other}"] = (sig((1 - share) * logit(base) + share * logit(np.clip(runs[other][0], .01, .99))), np.full(len(R), np.nan))
    runs["N5 les quatre"] = (sig(np.mean([logit(np.clip(runs[k][0], .01, .99)) for k in ("Modèle du site", "N2 logistique, tout", "Ridge, tout", "Arbres, tout")], 0)), np.full(len(R), np.nan))
    for g in GROUPS:
        runs[f"Site + {g}"] = walk(added(GROUPS[g]))
    for k in GROUPS["forme"]:
        runs[f"Site + {k}"] = walk(added([k]))
    runs["Site + tout"] = walk(added(ALL))
    out = {"modeles": {k: {**score(p, g, test), "gain": versus(p, base, test), "saisons": {s: {**score(p, g, S == s), "gain": versus(p, base, S == s)} for s in TESTS},
                           "courbe": bins(p, test)} for k, (p, g) in runs.items()}}
    whole = runs["Ridge, tout"][0]
    out["ablation"] = {g: versus(walk(by_ridge([k for k in ALL if k not in GROUPS[g]]))[0], whole, test) for g in GROUPS}
    X, cal = col(ALL), {}
    for name, make in (("probit", probit), ("platt", platt), ("isotone", isotonic)):
        def run(train, t, make=make):
            last = S[train].max()
            a, b = train & (S < last), train & (S == last)
            _, gap, predict = ridge(X, a, b) if len(set(S[a])) > 1 else (None, None, make_pipeline(StandardScaler(), Ridge(1000)).fit(X[a], Y[a]).predict)
            return make(predict(X[b]), W[b])(predict(X[t])), np.full(t.sum(), np.nan)
        p, g = walk(run)
        cal[name] = score(p, g, test)
    out["calibration"] = cal
    json.dump(out, open(path, "w"), indent=1, ensure_ascii=False)
    return out


if __name__ == "__main__":
    o = main(sys.argv[2])
    for k, v in o["modeles"].items():
        print(f"{k:36}", v["n"], v["bons"], *(f"{v[c]:.4f}" if v[c] is not None else "-" for c in ("brier", "log_loss", "ece", "ece_limite", "mae", "rmse")), [round(1e4 * a) for a in v["gain"]], [round(1e4 * s["gain"][0]) for s in v["saisons"].values()])
    print({k: [round(1e4 * a) for a in v] for k, v in o["ablation"].items()})
    print({k: (v["bons"], round(v["log_loss"], 4), round(v["ece"], 4)) for k, v in o["calibration"].items()})
