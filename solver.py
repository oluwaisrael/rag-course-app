"""
Safe calculator for the tutor agent.

The model writes a few lines of Python-like maths and this file works out the
real answer, so numbers come from SciPy/SymPy and not from the model guessing.

Running code written by an AI on a public server is dangerous, so this is NOT
plain exec():
  1. Only the syntax in ALLOWED_NODES is accepted. No imports, attributes
     (x.y), function definitions, loops or f-strings.
  2. Only the functions in build_functions() can be called.
  3. Text is only accepted as symbol names or as an `alternative=` value,
     because SymPy evaluates strings it is given.
  4. It runs in a separate process with a time limit, a memory limit (Linux)
     and none of our environment variables, so no API key is in reach.
"""

import ast
import json
import re
import subprocess
import sys

TIMEOUT_SECONDS = 15
MAX_CODE_CHARS = 4000
MAX_OUTPUT_CHARS = 4000
ALTERNATIVES = {"two-sided", "less", "greater"}
SYMBOL_NAMES = re.compile(r"[A-Za-z_]\w{0,15}([ ,]+[A-Za-z_]\w{0,15}){0,9}")

ALLOWED_NODES = (
    ast.Module, ast.Expr, ast.Assign, ast.Name, ast.Load, ast.Store,
    ast.Constant, ast.List, ast.Tuple, ast.ListComp, ast.GeneratorExp, ast.comprehension,
    ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare, ast.IfExp,
    ast.Call, ast.keyword, ast.Subscript, ast.Slice,
    ast.operator, ast.unaryop, ast.boolop, ast.cmpop,
)


class SolverError(ValueError):
    """The code used something the calculator does not allow."""


def build_functions():
    """Every name the model may use. Imported lazily: SciPy is slow to load."""
    import math
    import statistics
    from collections import namedtuple

    import sympy as sp
    from scipy import stats

    # Tuples, not dicts: dict keys are text, and text must never reach SymPy.
    SignTest = namedtuple("SignTest", "plus minus n_used p_value")
    Test = namedtuple("Test", "statistic p_value")

    def sign_test(data, median=0, alternative="two-sided"):
        """Exact sign test. Values equal to the median are dropped."""
        plus = sum(1 for x in data if x > median)
        minus = sum(1 for x in data if x < median)
        n = plus + minus
        if n == 0:
            raise ValueError("every value equals the median, nothing to test")
        p = stats.binomtest(plus, n, 0.5, alternative=alternative).pvalue
        return SignTest(plus, minus, n, float(p))

    def result(test):
        return Test(float(test.statistic), float(test.pvalue))

    def two_sided_or(alternative, test, *args):
        return result(test(*args, alternative=alternative))

    def mean(data):
        return sum(data) / len(data)

    def median(data):
        return float(statistics.median(data))

    def variance(data, ddof=1):
        centre = mean(data)
        return sum((x - centre) ** 2 for x in data) / (len(data) - ddof)

    def stdev(data, ddof=1):
        return variance(data, ddof) ** 0.5

    return {
        # plain Python
        "abs": abs, "sum": sum, "min": min, "max": max, "len": len,
        "round": round, "sorted": sorted, "range": range, "zip": zip,
        "float": float, "int": int,
        # exact / symbolic maths (work on numbers and symbols)
        "sqrt": sp.sqrt, "exp": sp.exp, "log": sp.log, "sin": sp.sin,
        "cos": sp.cos, "pi": sp.pi, "E": sp.E, "oo": sp.oo,
        "Rational": sp.Rational, "symbols": sp.symbols, "integrate": sp.integrate,
        "diff": sp.diff, "solve": sp.solve, "simplify": sp.simplify,
        "expand": sp.expand, "limit": sp.limit, "summation": sp.summation,
        "subs": lambda expr, old, new: sp.sympify(expr).subs(old, new),
        "N": lambda x: float(sp.N(x)),
        "Piecewise": sp.Piecewise,
        # counting
        "factorial": math.factorial, "comb": math.comb, "perm": math.perm,
        # summaries
        "mean": mean, "median": median, "variance": variance, "stdev": stdev,
        "rank": lambda data: [float(r) for r in stats.rankdata(data)],
        # distributions
        "binom_pmf": lambda k, n, p: float(stats.binom.pmf(k, n, p)),
        "binom_cdf": lambda k, n, p: float(stats.binom.cdf(k, n, p)),
        "poisson_pmf": lambda k, mu: float(stats.poisson.pmf(k, mu)),
        "poisson_cdf": lambda k, mu: float(stats.poisson.cdf(k, mu)),
        "normal_pdf": lambda x, mu=0, sigma=1: float(stats.norm.pdf(x, mu, sigma)),
        "normal_cdf": lambda x, mu=0, sigma=1: float(stats.norm.cdf(x, mu, sigma)),
        "normal_ppf": lambda q, mu=0, sigma=1: float(stats.norm.ppf(q, mu, sigma)),
        "t_cdf": lambda x, df: float(stats.t.cdf(x, df)),
        "t_ppf": lambda q, df: float(stats.t.ppf(q, df)),
        "chi2_cdf": lambda x, df: float(stats.chi2.cdf(x, df)),
        "chi2_ppf": lambda q, df: float(stats.chi2.ppf(q, df)),
        "f_cdf": lambda x, d1, d2: float(stats.f.cdf(x, d1, d2)),
        "f_ppf": lambda q, d1, d2: float(stats.f.ppf(q, d1, d2)),
        # tests
        "sign_test": sign_test,
        "wilcoxon": lambda diffs, alternative="two-sided":
            two_sided_or(alternative, stats.wilcoxon, diffs),
        "mann_whitney": lambda a, b, alternative="two-sided":
            two_sided_or(alternative, stats.mannwhitneyu, a, b),
        "ttest_1samp": lambda data, mu, alternative="two-sided":
            two_sided_or(alternative, stats.ttest_1samp, data, mu),
        "ttest_ind": lambda a, b, alternative="two-sided":
            two_sided_or(alternative, stats.ttest_ind, a, b),
        "ttest_rel": lambda a, b, alternative="two-sided":
            two_sided_or(alternative, stats.ttest_rel, a, b),
        "kruskal": lambda *groups: result(stats.kruskal(*groups)),
        "chi2_test": lambda observed, expected=None:
            result(stats.chisquare(observed, expected)),
        "spearman": lambda x, y: result(stats.spearmanr(x, y)),
        "pearson": lambda x, y: result(stats.pearsonr(x, y)),
        "True": True, "False": False,
    }


# Kept as a plain list so the prompt and the checker never disagree (tested).
FUNCTION_NAMES = [
    "abs", "sum", "min", "max", "len", "round", "sorted", "range", "zip",
    "float", "int", "sqrt", "exp", "log", "sin", "cos", "pi", "E", "oo",
    "Rational", "symbols", "integrate", "diff", "solve", "simplify", "expand",
    "limit", "summation", "subs", "N", "Piecewise", "factorial", "comb", "perm",
    "mean", "median", "variance", "stdev", "rank", "binom_pmf", "binom_cdf",
    "poisson_pmf", "poisson_cdf", "normal_pdf", "normal_cdf", "normal_ppf",
    "t_cdf", "t_ppf", "chi2_cdf", "chi2_ppf", "f_cdf", "f_ppf", "sign_test",
    "wilcoxon", "mann_whitney", "ttest_1samp", "ttest_ind", "ttest_rel",
    "kruskal", "chi2_test", "spearman", "pearson", "True", "False",
]


def check(code):
    """Return the parsed code, or raise SolverError if anything is off-limits."""
    if len(code) > MAX_CODE_CHARS:
        raise SolverError("code is too long")
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError, MemoryError) as error:
        raise SolverError(f"could not read the code: {error}") from None

    if any(isinstance(node, (ast.Import, ast.ImportFrom)) for node in ast.walk(tree)):
        raise SolverError("imports are not needed: call sign_test, binom_cdf and the others directly")

    allowed_text = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if not isinstance(node.func, ast.Name) or node.func.id not in FUNCTION_NAMES:
            name = node.func.id if isinstance(node.func, ast.Name) else ast.unparse(node.func)
            raise SolverError(f"{name[:40]} is not available, use only the listed functions")
        if node.func.id == "symbols":
            for arg in node.args:
                if (isinstance(arg, ast.Constant) and isinstance(arg.value, str)
                        and SYMBOL_NAMES.fullmatch(arg.value)):
                    allowed_text.add(id(arg))
        for keyword in node.keywords:
            if keyword.arg is None:
                raise SolverError("** is not allowed in a call")
            if (keyword.arg == "alternative" and isinstance(keyword.value, ast.Constant)
                    and keyword.value.value in ALTERNATIVES):
                allowed_text.add(id(keyword.value))

    for node in ast.walk(tree):
        if not isinstance(node, ALLOWED_NODES):
            raise SolverError(f"{type(node).__name__} is not allowed")
        if isinstance(node, ast.Name):
            if node.id.startswith("__"):
                raise SolverError(f"{node.id} is not allowed")
            if isinstance(node.ctx, ast.Store) and node.id in FUNCTION_NAMES:
                raise SolverError(f"{node.id} is a function, use another variable name")
        if isinstance(node, ast.Constant):
            if not isinstance(node.value, (int, float, bool, str)):
                raise SolverError("only numbers are allowed")
            if isinstance(node.value, str) and id(node) not in allowed_text:
                raise SolverError("text is only allowed in symbols('x') or alternative=")
    return tree


def evaluate(code):
    """Run checked code. Only called inside the separate process."""
    tree = check(code)
    scope = {"__builtins__": {}, **build_functions()}
    lines = []
    for statement in tree.body:
        if isinstance(statement, ast.Expr):
            value = eval(compile(ast.Expression(statement.value), "<maths>", "eval"), scope)
            lines.append(f"{ast.unparse(statement)} = {value}")
        else:
            exec(compile(ast.Module([statement], []), "<maths>", "exec"), scope)
            for target in statement.targets:
                for name in ast.walk(target):
                    if isinstance(name, ast.Name) and isinstance(name.ctx, ast.Store):
                        lines.append(f"{name.id} = {scope[name.id]}")
    return "\n".join(lines)[:MAX_OUTPUT_CHARS]


def calculate(code):
    """Public entry point. Returns {"output": ...} or {"error": ...}."""
    try:
        check(code)
    except SolverError as error:
        return {"error": str(error)}
    try:
        done = subprocess.run(
            [sys.executable, "-I", __file__],
            # -I ignores the usual library settings, so pass the folders ourselves.
            input=json.dumps({"code": code, "path": sys.path}), capture_output=True, text=True,
            timeout=TIMEOUT_SECONDS, env={"PATH": "/usr/bin:/bin", "OPENBLAS_NUM_THREADS": "1"},
        )
    except subprocess.TimeoutExpired:
        return {"error": f"took longer than {TIMEOUT_SECONDS} seconds, simplify it"}
    try:
        return json.loads(done.stdout)
    except ValueError:
        return {"error": "the calculation crashed or used too much memory"}


def _limit_memory():
    try:
        import resource
        limit = 2 * 1024 ** 3
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    except (ImportError, ValueError, OSError):
        pass  # macOS and Windows do not support this; the timeout still applies


if __name__ == "__main__":
    _limit_memory()
    try:
        job = json.loads(sys.stdin.read())
        sys.path += [folder for folder in job["path"] if folder and folder not in sys.path]
        reply = {"output": evaluate(job["code"])}
    except Exception as error:  # reported back to the model so it can fix its code
        reply = {"error": f"{type(error).__name__}: {error}"[:500]}
    print(json.dumps(reply))
