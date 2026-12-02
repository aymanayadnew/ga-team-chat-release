#!/usr/bin/env python3
"""
ga_engine.py - numeric Genetic Algorithm engine for the ga-team plugin.

Standard library only (runs anywhere Python 3.8+ runs). Operator set follows
common genetic-algorithm operator terminology and the MATLAB GA toolbox
vocabulary:

  coding      : real | binary | gray
  crossover   : single_point | two_point | scattered | intermediate |
                heuristic | arithmetic | staggered1 | staggered2 | random
  mutation    : bitwise | swap | invert | scramble | creep | gaussian | random
  rate        : <number> | ascending (2/N -> 10/N) | descending (1/N -> 0)
  scaling     : rank | proportional | top | shift_linear
  selection   : tournament | roulette | stochastic_uniform | remainder | uniform
  penalty     : none | static | dynamic | adaptive | ayad | self_adaptive
  boundary    : clamp | reflect
  stopping    : generations (count) | target | stall_generations | stop_when "<expression>"
                (stop_when without "generations" runs until the condition, capped by max_generations=500)
  extras      : elitism, crossover fraction, 1 or 2 offspring per pair,
                sub-populations with migration, Monte Carlo robust fitness,
                Monte Carlo seed restarts, 1-D neural-network surrogate pre-screen.

Usage
  python ga_engine.py run SPEC.json [--set ga.population=80 ...] [--out result.json]
  python ga_engine.py restarts SPEC.json --seeds 10
  python ga_engine.py surrogate --history H.json --candidates C.json
  python ga_engine.py run SPEC.json --stop-when "best <= 1.1 and feasible or stall >= 15"
  python ga_engine.py select EVALS.json          # text mode: deterministic selection from agent scores
  python ga_engine.py stop --until "best >= 8.5 and all_feasible" --stats '{"generation": 2, "best": 8.6, ...}'
  python ga_engine.py stop-names                 # names usable in --stop-when / --until
  python ga_engine.py tune SPEC.json --grid crossover=arithmetic,heuristic mutation=gaussian,creep --seeds 5
  python ga_engine.py demo

SPEC.json
  {
    "sense": "minimize",
    "variables": [{"name": "d1", "type": "real", "low": 0, "high": 10},
                  {"name": "n",  "type": "int",  "low": 1, "high": 14},
                  {"name": "t",  "type": "choice", "choices": [1, 2, 3]}],
    "objective": "d1**2 + n*t",
    "constraints": [{"name": "min_head", "expr": "5 - d1"}],     # g(x) <= 0
    "uncertainty": {"d1": 0.2},                                   # optional MC noise
    "ga": {"population": 50, "generations": 100}
  }
"""
import argparse
import ast
import copy
import json
import math
import random
import statistics
import sys
import time

# ----------------------------------------------------------------- expressions
SAFE = {k: getattr(math, k) for k in dir(math) if not k.startswith("_")}
SAFE.update(abs=abs, min=min, max=max, sum=sum, pow=pow, len=len, range=range,
            round=round, float=float, int=int)

FORMULA_NODES = (
    ast.Expression, ast.Constant, ast.Name, ast.Load, ast.Store,
    ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare, ast.IfExp,
    ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow,
    ast.UAdd, ast.USub, ast.Not, ast.And, ast.Or,
    ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.In, ast.NotIn,
    ast.Call, ast.keyword, ast.Subscript, ast.Index, ast.Slice, ast.Tuple, ast.List,
    ast.GeneratorExp, ast.ListComp, ast.comprehension,
)


def compile_expr(src):
    """Compile a formula with arithmetic, data indexing and named math calls."""
    if not isinstance(src, str) or not src.strip() or len(src) > 2048:
        raise ValueError("A formula must be a non-empty expression of at most 2048 characters")
    try:
        tree = ast.parse(src.strip(), mode="eval")
    except SyntaxError as error:
        raise ValueError(f"Invalid formula: {error.msg}") from None
    for node in ast.walk(tree):
        if not isinstance(node, FORMULA_NODES):
            raise ValueError(f"Unsupported formula syntax: {type(node).__name__}")
        if isinstance(node, ast.Name) and node.id.startswith("_"):
            raise ValueError("Formula names cannot start with an underscore")
        if isinstance(node, ast.Call) and (
                not isinstance(node.func, ast.Name) or not callable(SAFE.get(node.func.id))):
            raise ValueError("Formulas may call only built-in math functions")
        if isinstance(node, ast.keyword) and node.arg is None:
            raise ValueError("Formulas do not support keyword unpacking")
    code = compile(tree, "<formula>", "eval")

    def f(env):
        return eval(code, {**SAFE, **env, "__builtins__": {}})  # noqa: S307 (validated AST)
    return f


# ---------------------------------------------------------------- bits / gray
def int_to_bits(n, nb):
    return [(n >> i) & 1 for i in reversed(range(nb))]


def bits_to_int(bits):
    v = 0
    for b in bits:
        v = (v << 1) | b
    return v


def to_gray(n):
    return n ^ (n >> 1)


def from_gray(g):
    n, s = g, g >> 1
    while s:
        n ^= s
        s >>= 1
    return n


# ------------------------------------------------------------------ variables
class Var:
    def __init__(self, d):
        self.name = d["name"]
        self.type = d.get("type", "real")
        if self.type == "choice":
            self.choices = list(d["choices"])
            self.levels = len(self.choices)
            self.low, self.high = 0, self.levels - 1
        elif self.type == "int":
            self.low, self.high = int(d["low"]), int(d["high"])
            self.levels = self.high - self.low + 1
        else:
            self.low, self.high = float(d["low"]), float(d["high"])
            step = d.get("step")
            self.levels = int(round((self.high - self.low) / step)) + 1 if step else int(d.get("levels", 1024))
        self.bits = max(1, math.ceil(math.log2(self.levels))) if self.levels > 1 else 1

    @property
    def discrete(self):
        return self.type in ("choice", "int")

    def real_bounds(self):
        return (0.0, float(self.levels - 1)) if self.discrete else (self.low, self.high)

    def level_to_value(self, lv):
        lv = min(max(int(lv), 0), self.levels - 1)          # redundant binary states clamp to the last level
        if self.type == "choice":
            return self.choices[lv]
        if self.type == "int":
            return self.low + lv
        return self.low + (self.high - self.low) * lv / (self.levels - 1) if self.levels > 1 else self.low

    def real_to_value(self, r):
        if self.discrete:
            return self.level_to_value(round(r))
        return min(max(r, self.low), self.high)

    def step(self):
        lo, hi = self.real_bounds()
        return 1.0 if self.discrete else (hi - lo) / max(1, self.levels - 1)


# -------------------------------------------------------------------- problem
class Problem:
    def __init__(self, spec):
        self.spec = spec
        self.vars = [Var(v) for v in spec["variables"]]
        self.sense = spec.get("sense", "minimize")
        self.obj = compile_expr(spec["objective"])
        self.cons = []
        for i, c in enumerate(spec.get("constraints", [])):
            if isinstance(c, str):
                c = {"name": f"g{i}", "expr": c}
            self.cons.append((c.get("name", f"g{i}"), compile_expr(c["expr"])))
        self.uncertainty = spec.get("uncertainty") or {}
        self.n_evals = 0

    def _env(self, values):
        env = {v.name: val for v, val in zip(self.vars, values)}
        env["x"] = list(values)
        return env

    def _eval_once(self, values):
        self.n_evals += 1
        env = self._env(values)
        f = float(self.obj(env))
        if self.sense == "maximize":
            f = -f
        viol = [max(0.0, float(g(env))) for _, g in self.cons]
        return f, viol

    def evaluate(self, values, rng, mc_samples=1, mc_lambda=1.0):
        """Return (objective in minimize-sense, violations, mc_std).
        With uncertainty + mc_samples>1 the objective is mean + lambda*std (robust fitness)."""
        if not self.uncertainty or mc_samples <= 1:
            f, v = self._eval_once(values)
            return f, v, 0.0
        fs, vs = [], []
        for _ in range(mc_samples):
            pert = []
            for var, val in zip(self.vars, values):
                sd = self.uncertainty.get(var.name)
                if sd and isinstance(val, (int, float)) and not var.type == "choice":
                    val = val + rng.gauss(0, sd)
                pert.append(val)
            f, v = self._eval_once(pert)
            fs.append(f)
            vs.append(v)
        sd = statistics.pstdev(fs)
        viol = [sum(col) / len(col) for col in zip(*vs)] if vs and vs[0] else []
        return statistics.mean(fs) + mc_lambda * sd, viol, sd


# ---------------------------------------------------------------------- codec
class Codec:
    def __init__(self, prob, coding, boundary="clamp"):
        self.p, self.coding, self.boundary = prob, coding, boundary
        self.seg, i = [], 0
        for v in prob.vars:
            self.seg.append((i, i + v.bits))
            i += v.bits

    @property
    def is_real(self):
        return self.coding == "real"

    def enc_level(self, v, lv):
        n = to_gray(lv) if self.coding == "gray" else lv
        return int_to_bits(n, v.bits)

    def dec_level(self, bits):
        n = bits_to_int(bits)
        return from_gray(n) if self.coding == "gray" else n

    def random(self, rng):
        if self.is_real:
            return [rng.uniform(*v.real_bounds()) for v in self.p.vars]
        g = []
        for v in self.p.vars:
            g += self.enc_level(v, rng.randrange(v.levels))
        return g

    def levels(self, g):
        return [self.dec_level(g[a:b]) for (a, b) in self.seg]

    def decode(self, g):
        if self.is_real:
            return [v.real_to_value(r) for v, r in zip(self.p.vars, g)]
        return [v.level_to_value(lv) for v, lv in zip(self.p.vars, self.levels(g))]

    def features(self, g):
        """Normalised 1-D feature vector (input layer of the surrogate network)."""
        out = []
        if self.is_real:
            for r, v in zip(g, self.p.vars):
                lo, hi = v.real_bounds()
                out.append((r - lo) / ((hi - lo) or 1.0))
        else:
            for lv, v in zip(self.levels(g), self.p.vars):
                out.append(min(lv, v.levels - 1) / max(1, v.levels - 1))
        return out

    def repair(self, g):
        """Boundary conditions: keep every gene inside its bounds."""
        if not self.is_real:
            return g
        out = []
        for r, v in zip(g, self.p.vars):
            lo, hi = v.real_bounds()
            if self.boundary == "reflect" and hi > lo:
                span = hi - lo
                r = (r - lo) % (2 * span)
                r = lo + (r if r <= span else 2 * span - r)
            out.append(min(max(r, lo), hi))
        return out


# ------------------------------------------------------------------ crossover
REAL_ONLY_X = {"intermediate", "heuristic", "arithmetic", "staggered1", "staggered2"}


def _two_cuts(n, rng):
    if n < 2:
        return 0, n
    m, k = sorted(rng.sample(range(n + 1), 2))
    return m, k


def x_single_point(a, b, rng, cfg):
    k = rng.randrange(1, len(a)) if len(a) > 1 else 0
    return a[:k] + b[k:], b[:k] + a[k:]


def x_two_point(a, b, rng, cfg):
    m, k = _two_cuts(len(a), rng)
    return a[:m] + b[m:k] + a[k:], b[:m] + a[m:k] + b[k:]


def x_scattered(a, b, rng, cfg):
    mask = [rng.random() < 0.5 for _ in a]
    return ([x if m else y for x, y, m in zip(a, b, mask)],
            [y if m else x for x, y, m in zip(a, b, mask)])


def x_intermediate(a, b, rng, cfg):          # child = p1 + rand*ratio*(p2-p1)
    ratio = cfg.get("intermediate_ratio", 1.0)
    return ([x + rng.random() * ratio * (y - x) for x, y in zip(a, b)],
            [y + rng.random() * ratio * (x - y) for x, y in zip(a, b)])


def x_heuristic(a, b, rng, cfg):             # child = p2 + R*(p1-p2), p1 fitter
    R = cfg.get("heuristic_ratio", 1.2)
    return ([y + R * (x - y) for x, y in zip(a, b)],
            [y + rng.uniform(1.0, R) * (x - y) for x, y in zip(a, b)])


def x_arithmetic(a, b, rng, cfg):
    w = rng.random()
    return ([w * x + (1 - w) * y for x, y in zip(a, b)],
            [(1 - w) * x + w * y for x, y in zip(a, b)])


def x_staggered1(a, b, rng, cfg):            # p1 | average | p1
    avg = [(x + y) / 2 for x, y in zip(a, b)]
    m, k = _two_cuts(len(a), rng)
    c1 = a[:m] + avg[m:k] + a[k:]
    c2 = b[:m] + avg[m:k] + b[k:]
    return c1, c2


def x_staggered2(a, b, rng, cfg):            # p1 | average | p1 | average
    avg = [(x + y) / 2 for x, y in zip(a, b)]
    n = len(a)
    cuts = sorted(rng.sample(range(n + 1), 3)) if n >= 3 else [0, n, n]
    m, k, z = cuts
    c1 = a[:m] + avg[m:k] + a[k:z] + avg[z:]
    c2 = b[:m] + avg[m:k] + b[k:z] + avg[z:]
    return c1, c2


CROSSOVERS = {"single_point": x_single_point, "two_point": x_two_point, "scattered": x_scattered,
              "intermediate": x_intermediate, "heuristic": x_heuristic, "arithmetic": x_arithmetic,
              "staggered1": x_staggered1, "staggered2": x_staggered2}


# ------------------------------------------------------------------- mutation
def m_bitwise(g, rng, codec, rate, cfg, frac):
    g = list(g)
    if codec.is_real:
        for i, v in enumerate(codec.p.vars):
            if rng.random() < rate:
                g[i] = rng.uniform(*v.real_bounds())
    else:
        for i in range(len(g)):
            if rng.random() < rate:
                g[i] ^= 1
    return g


def m_swap(g, rng, codec, rate, cfg, frac):
    g = list(g)
    if len(g) > 1:
        i, j = rng.sample(range(len(g)), 2)
        g[i], g[j] = g[j], g[i]
    return g


def m_invert(g, rng, codec, rate, cfg, frac):
    m, k = _two_cuts(len(g), rng)
    return g[:m] + list(reversed(g[m:k])) + g[k:]


def m_scramble(g, rng, codec, rate, cfg, frac):
    m, k = _two_cuts(len(g), rng)
    mid = list(g[m:k])
    rng.shuffle(mid)
    return list(g[:m]) + mid + list(g[k:])


def m_creep(g, rng, codec, rate, cfg, frac):
    """Modified creep: every gene may step one level up or down."""
    g = list(g)
    if codec.is_real:
        for i, v in enumerate(codec.p.vars):
            if rng.random() < rate:
                g[i] += v.step() * rng.choice((-1, 1))
        return g
    for v, (a, b) in zip(codec.p.vars, codec.seg):
        if rng.random() < rate:
            lv = min(max(codec.dec_level(g[a:b]) + rng.choice((-1, 1)), 0), v.levels - 1)
            g[a:b] = codec.enc_level(v, lv)
    return g


def m_gaussian(g, rng, codec, rate, cfg, frac):
    if not codec.is_real:
        return m_bitwise(g, rng, codec, rate, cfg, frac)
    scale = cfg.get("gauss_scale", 0.3) * (1 - cfg.get("gauss_shrink", 0.8) * frac)
    out = []
    for r, v in zip(g, codec.p.vars):
        lo, hi = v.real_bounds()
        out.append(r + rng.gauss(0, scale * (hi - lo)) if rng.random() < max(rate, 1 / len(g)) else r)
    return out


MUTATIONS = {"bitwise": m_bitwise, "swap": m_swap, "invert": m_invert, "scramble": m_scramble,
             "creep": m_creep, "gaussian": m_gaussian}


def mutation_rate(cfg, n, frac):
    r = cfg["mutation_rate"]
    if r == "ascending":
        return (2 + 8 * frac) / n
    if r == "descending":
        return (1 - frac) / n
    return float(r)


# -------------------------------------------------------------------- penalty
def apply_penalty(kind, objs, viols, gen, cfg):
    """objs: minimise-sense objectives; viols: list of violation lists. Returns penalised scores."""
    n_c = len(viols[0]) if viols and viols[0] else 0
    if kind == "none" or n_c == 0:
        return list(objs)
    if kind == "static":                     # k * max violation  (Dandy et al. 1996)
        k = cfg.get("penalty_k", 1e3)
        return [f + k * max(v) for f, v in zip(objs, viols)]
    if kind == "dynamic":                    # grows with generation (Savic & Walters 1997 idea)
        c, a = cfg.get("penalty_c", 0.5), cfg.get("penalty_alpha", 2.0)
        return [f + (c * (gen + 1)) ** a * sum(v) for f, v in zip(objs, viols)]
    # parameter-free family: normalise violations by the population maximum of each constraint
    vmax = [max(v[j] for v in viols) or 1.0 for j in range(n_c)]
    norm = [[v[j] / vmax[j] for j in range(n_c)] for v in viols]
    fscale = max(1e-9, statistics.mean(abs(f) for f in objs))
    if kind == "adaptive":                   # cost scaled by share of violated constraints (Djebedjian-style idea)
        return [f + fscale * sum(1 for x in v if x > 0) / n_c for f, v in zip(objs, norm)]
    if kind == "ayad":                       # count + max + mean of normalised violations
        out = []
        for f, v in zip(objs, norm):
            cnt = sum(1 for x in v if x > 0)
            if cnt == 0:
                out.append(f)
                continue
            out.append(f + fscale * (cnt / n_c + max(v) + sum(v) / cnt))
        return out
    if kind == "self_adaptive":              # simplified two-stage (after Wright & Farmani 2003)
        infeas = [sum(v) / n_c for v in norm]
        feas = [f for f, i in zip(objs, infeas) if i == 0]
        f_best = min(feas) if feas else min(objs)
        f_high = max(objs)
        out = []
        for f, i in zip(objs, infeas):
            if i == 0:
                out.append(f)
                continue
            s1 = f + i * max(0.0, f_high - f_best)                       # stage 1: map into feasible range
            s2 = s1 + abs(s1 if s1 else fscale) * (math.exp(2 * i) - 1) / (math.e ** 2 - 1)  # stage 2
            out.append(s2)
        return out
    raise ValueError(f"unknown penalty {kind}")


# ------------------------------------------------------------ fitness scaling
def scale(kind, scores):
    """scores: penalised, lower is better. Returns expectations summing to len(scores)."""
    n = len(scores)
    order = sorted(range(n), key=lambda i: scores[i])
    e = [0.0] * n
    if kind == "rank":
        for r, i in enumerate(order, 1):
            e[i] = 1 / math.sqrt(r)
    elif kind == "proportional":
        lo = scores[order[0]]
        for i in range(n):
            e[i] = 1.0 / (1.0 + scores[i] - lo)
    elif kind == "top":
        for i in order[:max(1, int(0.4 * n))]:
            e[i] = 1.0
    elif kind == "shift_linear":
        hi = scores[order[-1]]
        raw = [hi - s for s in scores]
        mean = sum(raw) / n
        top = max(raw)
        if top - mean < 1e-12:
            e = [1.0] * n
        else:
            a = (2.0 * mean - mean) / (top - mean)      # max expectation = 2 x mean
            e = [max(0.0, mean + a * (r - mean)) for r in raw]
    else:
        raise ValueError(f"unknown scaling {kind}")
    s = sum(e) or 1.0
    return [x * n / s for x in e]


# ------------------------------------------------------------------ selection
def select(kind, k, scores, expect, rng, cfg):
    n = len(scores)
    if kind == "tournament":
        players = cfg.get("tournament_size", 3)
        return [min(rng.sample(range(n), min(players, n)), key=lambda i: scores[i]) for _ in range(k)]
    if kind == "roulette":
        return rng.choices(range(n), weights=expect, k=k)
    if kind == "stochastic_uniform":
        total = sum(expect)
        step = total / k
        start = rng.uniform(0, step)
        out, cum, i = [], expect[0], 0
        for j in range(k):
            p = start + j * step
            while cum < p and i < n - 1:
                i += 1
                cum += expect[i]
            out.append(i)
        return out
    if kind == "remainder":
        scaled = [x * k / n for x in expect]
        out = [i for i, x in enumerate(scaled) for _ in range(int(x))]
        frac = [x - int(x) for x in scaled]
        if len(out) < k:
            out += rng.choices(range(n), weights=[f + 1e-12 for f in frac], k=k - len(out))
        rng.shuffle(out)
        return out[:k]
    if kind == "uniform":
        return [rng.randrange(n) for _ in range(k)]
    raise ValueError(f"unknown selection {kind}")


# --------------------------------------------------- 1-D neural network surrogate
class Surrogate1D:
    """Tiny feed-forward net: 1-D feature vector -> tanh hidden layer -> scalar fitness.
    Trained online on the run archive; used to pre-screen children before true evaluation."""

    def __init__(self, n_in, hidden=8, seed=0):
        r = random.Random(seed)
        self.w1 = [[r.gauss(0, 1 / math.sqrt(n_in)) for _ in range(n_in)] for _ in range(hidden)]
        self.b1 = [0.0] * hidden
        self.w2 = [r.gauss(0, 1 / math.sqrt(hidden)) for _ in range(hidden)]
        self.b2 = 0.0
        self.mu, self.sd = 0.0, 1.0

    def _fwd(self, x):
        h = [math.tanh(sum(w * xi for w, xi in zip(row, x)) + b) for row, b in zip(self.w1, self.b1)]
        return h, sum(w * hi for w, hi in zip(self.w2, h)) + self.b2

    def fit(self, X, y, epochs=60, lr=0.05, seed=0):
        if len(y) < 2:
            return self
        self.mu, self.sd = statistics.mean(y), (statistics.pstdev(y) or 1.0)
        t = [(v - self.mu) / self.sd for v in y]
        idx = list(range(len(X)))
        r = random.Random(seed)
        for _ in range(epochs):
            r.shuffle(idx)
            for i in idx:
                x = X[i]
                h, out = self._fwd(x)
                err = out - t[i]
                for j in range(len(h)):
                    gh = err * self.w2[j] * (1 - h[j] ** 2)
                    self.w2[j] -= lr * err * h[j]
                    self.b1[j] -= lr * gh
                    row = self.w1[j]
                    for k2 in range(len(x)):
                        row[k2] -= lr * gh * x[k2]
                self.b2 -= lr * err
        return self

    def predict(self, x):
        return self._fwd(x)[1] * self.sd + self.mu

    def score(self, X, y):
        """Spearman-like rank agreement in [-1, 1]; used to decide whether to trust the surrogate."""
        if len(y) < 3:
            return 0.0
        p = [self.predict(x) for x in X]
        rp = {i: r for r, i in enumerate(sorted(range(len(p)), key=lambda i: p[i]))}
        ry = {i: r for r, i in enumerate(sorted(range(len(y)), key=lambda i: y[i]))}
        n = len(y)
        d2 = sum((rp[i] - ry[i]) ** 2 for i in range(n))
        return 1 - 6 * d2 / (n * (n * n - 1))


# ---------------------------------------------------------------------- the GA
DEFAULTS = {
    "coding": "real", "population": 50, "generations": 100, "crossover": None, "mutation": None,
    "crossover_fraction": 0.8, "mutation_rate": "ascending", "elite": 2, "offspring": 1,
    "scaling": "shift_linear", "selection": "tournament", "tournament_size": 3,
    "penalty": "ayad", "boundary": "clamp", "stall_generations": 30, "tolerance": 1e-9,
    "target": None, "seed": 1, "subpopulations": 1, "migration_interval": 20,
    "migration_fraction": 0.2, "mc_samples": 1, "mc_lambda": 1.0,
    "surrogate": False, "surrogate_hidden": 8, "surrogate_warmup": 40, "surrogate_factor": 2,
    "stop_when": None, "max_generations": 500,
}

# Names a stop_when expression can use (checked after every generation, including generation 0).
STOP_NAMES = {
    "generation": "0-based index of the generation just evaluated",
    "gen_count": "generations evaluated so far (generation + 1)",
    "best": "best-so-far objective in the problem's own sense (raw, without penalty)",
    "best_score": "best-so-far penalised score, minimise-sense (lower is better)",
    "feasible": "True if the best-so-far solution violates no constraint",
    "mean": "mean penalised score of this generation (minimise-sense)",
    "diversity": "share of distinct solutions in this generation, 0..1",
    "feasible_share": "share of feasible solutions in this generation, 0..1",
    "all_feasible": "True if every solution in this generation is feasible",
    "stall": "generations in a row without improvement > tolerance",
    "improvement": "drop of the best penalised score vs the previous generation (inf at generation 0)",
    "improvement_pct": "same, as % of the previous best (inf at generation 0)",
    "evals": "objective evaluations so far",
    "elapsed_s": "wall-clock seconds since the run started",
}


def compile_stop(expr, names=STOP_NAMES):
    """Compile a condition over scalar run statistics only."""
    if not isinstance(expr, str) or not expr.strip() or len(expr) > 1024:
        raise ValueError("Stop condition must be a non-empty expression of at most 1024 characters")
    try:
        tree = ast.parse(expr.strip(), mode="eval")
    except SyntaxError as error:
        raise ValueError(f"Invalid stop condition: {error.msg}") from None
    allowed = (ast.Expression, ast.BoolOp, ast.Compare, ast.Name, ast.Load, ast.Constant,
               ast.BinOp, ast.UnaryOp, ast.And, ast.Or, ast.Not, ast.Eq, ast.NotEq,
               ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Add, ast.Sub, ast.Mult, ast.Div,
               ast.Mod, ast.UAdd, ast.USub)
    required = set()
    for node in ast.walk(tree):
        if not isinstance(node, allowed):
            raise ValueError(f"Unsupported stop condition syntax: {type(node).__name__}")
        if isinstance(node, ast.Constant) and (
                type(node.value) not in (bool, int, float)
                or (type(node.value) is float and not math.isfinite(node.value))):
            raise ValueError("Stop conditions accept only finite numbers and booleans")
        if isinstance(node, ast.Name):
            if node.id not in names:
                raise ValueError(f"Unknown stop metric {node.id!r}. Allowed: {', '.join(names)}")
            required.add(node.id)
    code = compile(tree, "<stop condition>", "eval")

    def matches(stats):
        missing = sorted(name for name in required if stats.get(name) is None)
        if missing:
            raise ValueError(f"Missing stop metrics: {', '.join(missing)}")
        try:
            result = eval(code, {"__builtins__": {}}, {name: stats[name] for name in required})
        except ArithmeticError as error:
            raise ValueError(f"Cannot evaluate stop condition: {error}") from None
        if type(result) is not bool:
            raise ValueError("Stop condition must evaluate to True or False")
        return result

    return matches


def positive_count(value, name):
    if type(value) is not int or value < 1:
        raise ValueError(f"{name} must be a positive integer")
    return value


def resolve_cfg(spec):
    cfg = dict(DEFAULTS)
    settings = spec.get("ga", {})
    cfg.update(settings)
    if cfg["crossover"] is None:
        cfg["crossover"] = "arithmetic" if cfg["coding"] == "real" else "scattered"
    if cfg["mutation"] is None:
        cfg["mutation"] = {"real": "gaussian", "gray": "creep", "binary": "bitwise"}[cfg["coding"]]
    if cfg["stop_when"] is not None:
        if settings.get("generations") is None:
            cfg["generations"] = cfg["max_generations"]
        elif "max_generations" in settings:
            cfg["generations"] = min(positive_count(cfg["generations"], "ga.generations"),
                                     positive_count(cfg["max_generations"], "ga.max_generations"))
        if "stall_generations" not in settings:
            cfg["stall_generations"] = None
    positive_count(cfg["generations"], "ga.generations")
    nvar = len(spec["variables"])
    if cfg["population"] < 2 * nvar and nvar < 50:          # minimum population heuristic
        cfg["population_note"] = f"raised from {cfg['population']} to {2 * nvar} (>= 2 x variables)"
        cfg["population"] = 2 * nvar
    return cfg


def run_ga(spec, overrides=None, quiet=True):
    spec = copy.deepcopy(spec)
    for k, v in (overrides or {}).items():
        spec.setdefault("ga", {})[k] = v
    cfg = resolve_cfg(spec)
    rng = random.Random(cfg["seed"])
    prob = Problem(spec)
    codec = Codec(prob, cfg["coding"], cfg["boundary"])
    N, G = int(cfg["population"]), int(cfg["generations"])
    stop_fn = compile_stop(cfg["stop_when"]) if cfg["stop_when"] is not None else None
    t0 = time.monotonic()
    islands = max(1, int(cfg["subpopulations"]))
    per = max(4, N // islands)
    warnings = []
    if cfg["crossover"] in REAL_ONLY_X and not codec.is_real:
        warnings.append(f"{cfg['crossover']} needs real coding; using scattered")
    if cfg["mutation"] == "gaussian" and not codec.is_real:
        warnings.append("gaussian needs real coding; using bitwise")

    archive_X, archive_y = [], []
    surrogate = None
    surrogate_trust = 0.0

    def evaluate(pop, gen):
        decoded = [codec.decode(g) for g in pop]
        res = [prob.evaluate(d, rng, cfg["mc_samples"], cfg["mc_lambda"]) for d in decoded]
        objs = [r[0] for r in res]
        viols = [r[1] for r in res]
        scores = apply_penalty(cfg["penalty"], objs, viols, gen, cfg)
        for g, s in zip(pop, scores):
            archive_X.append(codec.features(g))
            archive_y.append(s)
        return decoded, objs, viols, scores, [r[2] for r in res]

    pops = [[codec.random(rng) for _ in range(per)] for _ in range(islands)]
    history, best = [], None
    stall, last_best = 0, math.inf
    previous_generation_best = None

    for gen in range(G):
        frac = gen / max(1, G - 1)
        gen_best_scores, gen_means, gen_div, gen_feas = [], [], [], []
        for isl in range(islands):
            pop = pops[isl]
            decoded, objs, viols, scores, mcsd = evaluate(pop, gen)
            order = sorted(range(len(pop)), key=lambda i: scores[i])
            b = order[0]
            # Breeding uses penalised order, but reporting must consider feasible candidates anywhere in the population.
            report_idx = next((i for i in order if not any(viols[i])), b)
            feasible = not any(viols[report_idx])
            cand = {"genome": pop[report_idx], "values": decoded[report_idx], "score": scores[report_idx],
                    "objective": objs[report_idx] if prob.sense == "minimize" else -objs[report_idx],
                    "violations": viols[report_idx], "feasible": feasible, "generation": gen, "island": isl}
            if best is None or (cand["feasible"], -cand["score"]) > (best["feasible"], -best["score"]):
                best = cand
            gen_best_scores.append(scores[b])
            gen_means.append(statistics.mean(scores))
            expect = scale(cfg["scaling"], scores)
            uniq = len({json.dumps(d, default=str) for d in decoded}) / len(decoded)
            fshare = sum(all(x == 0 for x in v) for v in viols) / len(viols)
            gen_div.append(uniq)
            gen_feas.append(fshare)
            history.append({"generation": gen, "island": isl, "best": scores[b],
                            "mean": statistics.mean(scores), "diversity": round(uniq, 3),
                            "feasible_share": round(fshare, 3),
                            "mc_std_best": round(mcsd[b], 6)})
            # ---- next generation
            n = len(pop)
            E = min(int(cfg["elite"]), n)
            nx = int(round(cfg["crossover_fraction"] * (n - E)))
            nm = n - E - nx
            children = [list(pop[i]) for i in order[:E]]
            rate = mutation_rate(cfg, n, frac)
            xname = cfg["crossover"]
            mname = cfg["mutation"]
            # surrogate pre-screen widens the pool then keeps the predicted best
            factor = cfg["surrogate_factor"] if (surrogate is not None and surrogate_trust > 0.3) else 1
            pool = []
            n_pairs = math.ceil(nx * factor / (2 if cfg["offspring"] == 2 else 1))
            parents = select(cfg["selection"], 2 * n_pairs, scores, expect, rng, cfg)
            for p in range(n_pairs):
                i, j = parents[2 * p], parents[2 * p + 1]
                if scores[j] < scores[i]:
                    i, j = j, i                        # p1 = fitter parent (heuristic crossover needs it)
                xn = rng.choice(list(CROSSOVERS)) if xname == "random" else xname
                if xn in REAL_ONLY_X and not codec.is_real:
                    xn = "scattered"
                c1, c2 = CROSSOVERS[xn](pop[i], pop[j], rng, cfg)
                pool.append(codec.repair(c1))
                if cfg["offspring"] == 2:
                    pool.append(codec.repair(c2))
            mut_parents = select(cfg["selection"], nm * factor, scores, expect, rng, cfg)
            mpool = []
            for i in mut_parents:
                mn = rng.choice(list(MUTATIONS)) if mname == "random" else mname
                mpool.append(codec.repair(MUTATIONS[mn](pop[i], rng, codec, rate, cfg, frac)))
            if factor > 1 and surrogate is not None:
                net = surrogate
                pool.sort(key=lambda g: net.predict(codec.features(g)))
                mpool.sort(key=lambda g: net.predict(codec.features(g)))
            children += pool[:nx] + mpool[:nm]
            while len(children) < n:
                children.append(codec.random(rng))
            pops[isl] = children[:n]
        # ---- migration between islands (copies, not moves)
        if islands > 1 and gen and gen % cfg["migration_interval"] == 0:
            k = max(1, int(cfg["migration_fraction"] * per))
            snapshot = [list(p) for p in pops]
            for isl in range(islands):
                src = snapshot[(isl - 1) % islands]
                pops[isl][-k:] = [list(g) for g in src[:k]]
        # ---- surrogate (re)training on the archive
        if cfg["surrogate"] and len(archive_y) >= cfg["surrogate_warmup"]:
            X, y = archive_X[-400:], archive_y[-400:]
            cut = int(0.8 * len(y))
            surrogate = Surrogate1D(len(X[0]), cfg["surrogate_hidden"], seed=gen).fit(X[:cut], y[:cut], seed=gen)
            surrogate_trust = surrogate.score(X[cut:], y[cut:])
        # ---- stopping rules
        gb = min(gen_best_scores)
        if last_best - gb > cfg["tolerance"]:
            stall, last_best = 0, gb
        else:
            stall += 1
        assert best is not None
        prev = previous_generation_best
        previous_generation_best = gb
        if prev is None:
            impr = impr_pct = math.inf
        else:
            impr = max(0.0, prev - gb)
            impr_pct = 100.0 * impr / abs(prev) if prev else (0.0 if impr == 0 else math.inf)
        if cfg["target"] is not None and best["feasible"] and (
                best["objective"] <= cfg["target"] if prob.sense == "minimize" else best["objective"] >= cfg["target"]):
            stop = "target reached"
            break
        if stop_fn is not None:
            stats = {"generation": gen, "gen_count": gen + 1, "best": best["objective"], "best_score": best["score"],
                     "feasible": best["feasible"], "mean": statistics.mean(gen_means),
                     "diversity": statistics.mean(gen_div), "feasible_share": statistics.mean(gen_feas),
                     "all_feasible": min(gen_feas) == 1.0, "stall": stall, "improvement": impr,
                     "improvement_pct": impr_pct, "evals": prob.n_evals, "elapsed_s": time.monotonic() - t0}
            if stop_fn(stats):
                stop = f"stop_when: {cfg['stop_when']}"
                break
        if cfg["stall_generations"] is not None and stall >= cfg["stall_generations"]:
            stop = f"stall: no improvement for {stall} generations"
            break
    else:
        stop = "max generations (safety cap)" if cfg["stop_when"] else "max generations"
    assert best is not None
    best = dict(best)
    best.pop("genome", None)
    return {"best": best, "stop_reason": stop, "evaluations": prob.n_evals,
            "generations_run": history[-1]["generation"] + 1 if history else 0,
            "surrogate_trust": round(surrogate_trust, 3) if cfg["surrogate"] else None,
            "config": {k: v for k, v in cfg.items()}, "warnings": warnings, "history": history}


def restarts(spec, seeds, overrides=None):
    """Monte Carlo over random seeds: robustness of the GA setup."""
    bests = []
    for s in range(seeds):
        o = dict(overrides or {})
        o["seed"] = s + 1
        r = run_ga(spec, o)
        bests.append(r["best"]["score"])
    return {"seeds": seeds, "mean_best": statistics.mean(bests),
            "std_best": statistics.pstdev(bests), "min_best": min(bests), "max_best": max(bests),
            "bests": bests}


def select_from_scores(doc):
    """Deterministic selection for LLM-scored candidates (text mode).

    doc = {"sense": "maximize", "weights": {"C1": 0.4, "C2": 0.6},
           "candidates": [{"id": "c1", "scores": {"C1": [7, 8, 6], "C2": [5, 6, 6]},   # Monte Carlo panel draws
                           "violations": [0, 0.3]}],                                     # per constraint, 0 = ok
           "settings": {"penalty": "ayad", "scaling": "rank", "selection": "tournament",
                        "tournament_size": 3, "pairs": 3, "mutants": 1, "elite": 1,
                        "mc_lambda": 0.5, "generation": 0, "seed": 1}}
    """
    st = {"penalty": "ayad", "scaling": "rank", "selection": "tournament", "tournament_size": 2,
          "pairs": None, "mutants": None, "elite": 1, "mc_lambda": 0.5, "generation": 0, "seed": 1,
          "crossover_fraction": 0.8}
    st.update(doc.get("settings", {}))
    rng = random.Random(st["seed"])
    w = doc["weights"]
    tw = sum(w.values()) or 1.0
    rows = []
    for c in doc["candidates"]:
        draws = None
        for k, wk in w.items():
            vals = c["scores"][k]
            vals = vals if isinstance(vals, list) else [vals]
            if draws is None:
                draws = [0.0] * len(vals)
            if len(vals) != len(draws):                       # uneven panels: use the mean
                vals = [statistics.mean(vals)] * len(draws)
            draws = [d + wk / tw * v for d, v in zip(draws, vals)]
        draws = draws or [0.0]
        mean, sd = statistics.mean(draws), statistics.pstdev(draws)
        robust = mean - st["mc_lambda"] * sd if doc.get("sense", "maximize") == "maximize" else mean + st["mc_lambda"] * sd
        rows.append({"id": c["id"], "objective_mean": round(mean, 4), "panel_std": round(sd, 4),
                     "robust_objective": round(robust, 4), "violations": c.get("violations", [])})
    objs = [-r["robust_objective"] if doc.get("sense", "maximize") == "maximize" else r["robust_objective"]
            for r in rows]
    viols = [r["violations"] for r in rows]
    if viols and any(viols) and len({len(v) for v in viols}) == 1 and viols[0]:
        scores = apply_penalty(st["penalty"], objs, viols, st["generation"], st)
    else:
        scores = list(objs)
    expect = scale(st["scaling"], scores)
    n = len(rows)
    order = sorted(range(n), key=lambda i: scores[i])
    for rank, i in enumerate(order, 1):
        rows[i].update(rank=rank, penalised_score=round(scores[i], 4), expectation=round(expect[i], 3),
                       feasible=all(v == 0 for v in viols[i]) if viols[i] else True)
    elite = [rows[i]["id"] for i in order[:st["elite"]]]
    slots = max(0, n - st["elite"])
    pairs_n = st["pairs"] if st["pairs"] is not None else int(round(st["crossover_fraction"] * slots))
    mut_n = st["mutants"] if st["mutants"] is not None else max(0, slots - pairs_n)
    picks = select(st["selection"], 2 * pairs_n, scores, expect, rng, st)
    pairs = []
    for k in range(pairs_n):
        i, j = picks[2 * k], picks[2 * k + 1]
        if i == j and n > 1:                                   # avoid selfing
            j = order[0] if i != order[0] else order[1]
        if scores[j] < scores[i]:
            i, j = j, i
        seen = {(q["p1_fitter"], q["p2"]) for q in pairs}
        if (rows[i]["id"], rows[j]["id"]) in seen:          # no duplicate couples: next-ranked new mate
            for alt in order:
                if alt != i and (rows[i]["id"], rows[alt]["id"]) not in seen and (rows[alt]["id"], rows[i]["id"]) not in seen:
                    i, j = (i, alt) if scores[i] <= scores[alt] else (alt, i)
                    break
        pairs.append({"p1_fitter": rows[i]["id"], "p2": rows[j]["id"]})
    mutants = [rows[i]["id"] for i in select(st["selection"], mut_n, scores, expect, rng, st)]
    return {"ranking": [rows[i] for i in order], "elite": elite, "crossover_pairs": pairs,
            "mutation_parents": mutants, "settings": st}


TEXT_STOP_NAMES = {
    "generation": "0-based index of the generation just evaluated",
    "gen_count": "generations evaluated so far",
    "best": "robust objective of the current best candidate (0..10, higher is better)",
    "feasible": "True if that best candidate violates no hard constraint",
    "all_feasible": "True if every candidate in the generation is feasible",
    "feasible_share": "share of feasible candidates, 0..1",
    "mean": "mean robust objective of the generation",
    "diversity": "share of meaningfully distinct genomes, 0..1",
    "panel_std": "Monte Carlo panel std of the best candidate (persona disagreement)",
    "stall": "generations in a row where best improved by < 0.2",
    "improvement": "best minus previous best (inf at generation 0)",
    "improvement_pct": "same, as % of the previous best (inf at generation 0)",
}


def text_stop(until, stats, max_generations=10):
    """Text mode: decide deterministically whether to stop after this generation.
    A hard cap (default 10 generations) always applies: every text generation costs model calls."""
    positive_count(max_generations, "max_generations")
    if isinstance(stats, str):
        if stats.lstrip().startswith("{"):
            stats = json.loads(stats)
        else:
            with open(stats, encoding="utf-8-sig") as source:
                stats = json.load(source)
    if not isinstance(stats, dict):
        raise ValueError("Text stop stats must be a JSON object")
    st = {k: stats.get(k) for k in TEXT_STOP_NAMES}
    if st["generation"] is not None:
        if type(st["generation"]) is not int or st["generation"] < 0:
            raise ValueError("generation must be a non-negative integer")
        if st["gen_count"] is None:
            st["gen_count"] = st["generation"] + 1
    positive_count(st["gen_count"], "gen_count")
    if st["generation"] is None:
        st["generation"] = st["gen_count"] - 1
    elif st["gen_count"] != st["generation"] + 1:
        raise ValueError("gen_count must equal generation + 1")
    for name, value in st.items():
        if value is None:
            continue
        if name in ("feasible", "all_feasible"):
            if type(value) is not bool:
                raise ValueError(f"{name} must be a boolean")
        elif type(value) not in (int, float) or (type(value) is float and not math.isfinite(value)):
            raise ValueError(f"{name} must be a finite number")
    evaluation_stats = st
    if st["generation"] == 0:
        evaluation_stats = {**st, "improvement": math.inf, "improvement_pct": math.inf}
    hit = compile_stop(until, TEXT_STOP_NAMES)(evaluation_stats)
    cap = st["gen_count"] >= max_generations
    reason = f"until: {until}" if hit else (f"safety cap: {max_generations} generations" if cap else None)
    return {"stop": hit or cap, "reason": reason, "condition_met": hit, "cap_reached": cap,
            "stats": st}


def tune(spec, grid, seeds=5, overrides=None):
    """Meta-GA grid: every combination of grid values x Monte Carlo seeds; rank by mean then std."""
    keys = list(grid)
    combos = [[]]
    for k in keys:
        combos = [c + [v] for c in combos for v in grid[k]]
    table = []
    for combo in combos:
        o = dict(overrides or {})
        o.update(dict(zip(keys, combo)))
        r = restarts(spec, seeds, o)
        table.append({**dict(zip(keys, combo)), "mean_best": round(r["mean_best"], 6),
                      "std_best": round(r["std_best"], 6), "min_best": round(r["min_best"], 6)})
    table.sort(key=lambda t: (t["mean_best"], t["std_best"]))
    return {"seeds": seeds, "grid": grid, "table": table, "winner": table[0] if table else None}


DEMO = {
    "sense": "minimize",
    "variables": [{"name": f"x{i}", "type": "real", "low": -5.12, "high": 5.12} for i in range(4)],
    "objective": "10*len(x) + sum(xi**2 - 10*cos(2*pi*xi) for xi in x)",
    "constraints": [{"name": "sum_ge_1", "expr": "1 - sum(x)"}],
    "ga": {"population": 60, "generations": 150, "seed": 7},
}


def parse_set(pairs):
    out = {}
    for p in pairs or []:
        k, v = p.split("=", 1)
        k = k.split(".", 1)[-1]
        try:
            v = json.loads(v)
        except json.JSONDecodeError:
            pass
        out[k] = v
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("spec")
    r.add_argument("--set", nargs="*")
    r.add_argument("--out")
    r.add_argument("--no-history", action="store_true")
    r.add_argument("--stop-when", help='stop condition, e.g. "best <= 1.1 and feasible" (see stop-names)')
    rs = sub.add_parser("restarts")
    rs.add_argument("spec")
    rs.add_argument("--seeds", type=int, default=10)
    rs.add_argument("--set", nargs="*")
    rs.add_argument("--stop-when")
    s = sub.add_parser("surrogate", help="fit the 1-D NN on {features,fitness} history, rank candidates")
    s.add_argument("--history", required=True)
    s.add_argument("--candidates", required=True)
    s.add_argument("--hidden", type=int, default=8)
    sub.add_parser("demo")
    se = sub.add_parser("select", help="rank/penalise/scale/select LLM-scored candidates (text mode)")
    se.add_argument("evals")
    tu = sub.add_parser("tune", help="meta-GA grid over operator settings (used by day-dreaming)")
    tu.add_argument("spec")
    tu.add_argument("--grid", nargs="+", required=True, help="key=v1,v2 ...")
    tu.add_argument("--seeds", type=int, default=5)
    tu.add_argument("--set", nargs="*")
    tu.add_argument("--stop-when")
    sp = sub.add_parser("stop", help="text mode: evaluate a stop condition against this generation's stats")
    sp.add_argument("--until", required=True, help='e.g. "best >= 8.5 and all_feasible"')
    sp.add_argument("--stats", required=True, help="JSON object or path to a JSON file")
    sp.add_argument("--max-generations", type=int, default=10)
    sc = sub.add_parser("stop-check", help="validate a stop expression before starting a run")
    sc.add_argument("--until", required=True)
    sc.add_argument("--mode", choices=("text", "numeric"), default="text")
    sub.add_parser("stop-names", help="list the names a stop condition can use")
    a = ap.parse_args(argv)

    if a.cmd == "stop-names":
        print(json.dumps({"numeric_engine": STOP_NAMES, "text_mode": TEXT_STOP_NAMES}, indent=2))
        return 0
    if a.cmd == "stop-check":
        try:
            compile_stop(a.until, TEXT_STOP_NAMES if a.mode == "text" else STOP_NAMES)
        except ValueError as error:
            ap.error(str(error))
        return 0
    if a.cmd == "stop":
        try:
            result = text_stop(a.until, a.stats, a.max_generations)
        except (ValueError, OSError) as error:
            ap.error(str(error))
        print(json.dumps(result, indent=2, allow_nan=False))
        return 0
    if a.cmd == "select":
        print(json.dumps(select_from_scores(json.load(open(a.evals, encoding="utf-8"))), indent=2))
        return 0
    if a.cmd == "tune":
        grid = {}
        for g in a.grid:
            k, vs = g.split("=", 1)
            vals = []
            for v in vs.split(","):
                try:
                    vals.append(json.loads(v))
                except json.JSONDecodeError:
                    vals.append(v)
            grid[k] = vals
        spec = json.load(open(a.spec, encoding="utf-8"))
        over = parse_set(a.set)
        if a.stop_when:
            over["stop_when"] = a.stop_when
        print(json.dumps(tune(spec, grid, a.seeds, over), indent=2))
        return 0

    if a.cmd == "demo":
        res = run_ga(DEMO)
        res.pop("history")
        print(json.dumps(res, indent=2, default=str))
        return 0
    if a.cmd == "surrogate":
        hist = json.load(open(a.history, encoding="utf-8"))
        cands = json.load(open(a.candidates, encoding="utf-8"))
        X = [h["features"] for h in hist]
        y = [h["fitness"] for h in hist]
        cut = max(2, int(0.8 * len(y)))
        net = Surrogate1D(len(X[0]), a.hidden).fit(X[:cut], y[:cut])
        trust = net.score(X[cut:], y[cut:]) if len(y) - cut >= 3 else None
        net = Surrogate1D(len(X[0]), a.hidden).fit(X, y)
        ranked = sorted(({"id": c.get("id", i), "predicted_fitness": round(net.predict(c["features"]), 4)}
                         for i, c in enumerate(cands)), key=lambda d: -d["predicted_fitness"])
        print(json.dumps({"trust_rank_corr": trust, "n_history": len(y), "ranked": ranked}, indent=2))
        return 0
    spec = json.load(open(a.spec, encoding="utf-8"))
    over = parse_set(a.set)
    if getattr(a, "stop_when", None):
        over["stop_when"] = a.stop_when
    if a.cmd == "restarts":
        print(json.dumps(restarts(spec, a.seeds, over), indent=2))
        return 0
    try:
        res = run_ga(spec, over)
    except ValueError as error:
        ap.error(str(error))
    if a.no_history:
        res.pop("history")
    text = json.dumps(res, indent=2, default=str)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(text)
        print(json.dumps({"best": res["best"], "stop_reason": res["stop_reason"],
                          "evaluations": res["evaluations"], "out": a.out}, indent=2, default=str))
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
