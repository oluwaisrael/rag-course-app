import math

import pytest

from solver import FUNCTION_NAMES, build_functions, calculate, check, SolverError


def value(code):
    reply = calculate(code)
    assert "output" in reply, reply
    return reply["output"].splitlines()[-1].split(" = ", 1)[1]


def test_prompt_list_matches_real_functions():
    assert sorted(FUNCTION_NAMES) == sorted(build_functions())


def test_binomial_by_hand():
    # P(X=3), n=10, p=0.5 is 120/1024
    assert float(value("binom_pmf(3, 10, 0.5)")) == pytest.approx(120 / 1024)


def test_sign_test_by_hand():
    # 8 above, 2 below, 1 tie dropped: P(X>=8) = (45+10+1)/1024
    output = value("sign_test([6,6,6,6,6,6,6,6,4,4,5], 5, alternative='greater')")
    assert "plus=8, minus=2, n_used=10" in output
    assert float(output.split("p_value=")[1].rstrip(")")) == pytest.approx(56 / 1024)


def test_wilcoxon_by_hand():
    # all 5 differences positive: exact two-sided p = 2/32
    assert float(value("s, p = wilcoxon([1, 2, 3, 4, 5])")) == pytest.approx(2 / 32)


def test_joint_density_integral():
    code = "x, y = symbols('x y')\nintegrate(x + y, (x, 0, 1), (y, 0, 1))"
    assert value(code) == "1"


def test_variables_and_comprehensions():
    code = "data = [2, 4, 6]\nm = mean(data)\nsum([(d - m)**2 for d in data])"
    assert float(value(code)) == 8


def test_generators_work():
    assert value("d = [6, 4, 7]\nsum(1 for x in d if x > 5)") == "2"


def test_refusals_say_what_to_do():
    assert "not needed" in calculate("from scipy import stats")["error"]
    assert "print is not available" in calculate("print(1)")["error"]


def test_normal_critical_value():
    assert float(value("normal_ppf(0.975)")) == pytest.approx(1.959964, abs=1e-5)


@pytest.mark.parametrize("code", [
    "import os",
    "__import__('os')",
    "open('/etc/passwd')",
    "eval('1')",
    "(1).__class__",
    "pi.free_symbols",
    "integrate('__import__(\"os\").getcwd()')",
    "symbols('x', cls='y')",
    "symbols('x(1)')",
    "f'{1}'",
    "lambda: 1",
    "def f(): pass",
    "while True: pass",
    "sum = 3",
    "__builtins__",
    "sum(**[1])",
    "[integrate][0](1)",
    "x = 'hello'",
])
def test_unsafe_code_is_refused(code):
    with pytest.raises(SolverError):
        check(code)
    assert "error" in calculate(code)


def test_endless_work_is_stopped(monkeypatch):
    monkeypatch.setattr("solver.TIMEOUT_SECONDS", 4)
    assert "error" in calculate("9**9**9**9")


def test_maths_errors_come_back_as_messages():
    assert "ZeroDivisionError" in calculate("1/0")["error"]
