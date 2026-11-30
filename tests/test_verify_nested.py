"""Checks made in helpers of helpers go into the step a helper opened, with the
real pytest-verifier (its ``called_via``, 0.11+). Skipped where pytest-verifier is
not installed or does not record the calls in between."""

import pytest

from tests.test_verify_operands import numbered, record_of, run

pytest_verifier = pytest.importorskip("pytest_verifier", reason="pytest-verifier is not installed")
if "called_via" not in getattr(pytest_verifier, "CheckDescriptor").__annotations__:
    pytest.skip("this pytest-verifier does not record called_via", allow_module_level=True)

pytest_plugins = ["pytester"]

CONFTEST = '''
import pytest
import stepdoc
from stepdoc import step


class Dev:
    def write(self, target, value):
        stepdoc.record_action(f"dev.{target}", "write", value, value_from=("value",))


def deep_check(verify):
    verify.equal(1, 1, name="Rail up")


def power_on(verify):
    deep_check(verify)


@pytest.fixture
def dev(verify):
    with step("Power on"):
        power_on(verify)
    return Dev()
'''

TESTS = '''
import pytest
from stepdoc import step


def level3(dev, verify, w):
    dev.write("pulse.width", w)
    verify.equal(w, w, name="Width")


def level2(dev, verify, w):
    verify.greater(w, 0, name="Positive")
    level3(dev, verify, w)
    verify.equal(w * 2, w * 2, name="Period")


def level1(dev, verify, w):
    with step("Configure"):
        level2(dev, verify, w)


def recurse(dev, verify, n):
    if n:
        return recurse(dev, verify, n - 1)
    verify.is_true(True, name="Bottom")


@pytest.mark.parametrize("width", [5])
def test_nested(dev, verify, width):
    level1(dev, verify, width)
    with step("Deep recursion"):
        recurse(dev, verify, 50)
'''


@pytest.fixture
def project(pytester):
    pytester.makeini("[pytest]\n")
    pytester.makeconftest(CONFTEST)
    pytester.makepyfile(test_nested=TESTS)
    return pytester


def test_every_check_is_in_its_step(project):
    run(project).assert_outcomes(passed=1)
    procedure = (project.path / "procedure.txt").read_text(encoding="utf-8")
    assert "S1. Power on\n   S1.1. Verify 'Rail up' == 1\n" in procedure  # a fixture's helpers
    assert numbered(project, "procedure.txt") == [
        "1. Configure",
        "   1.1. Verify 'Positive': w > 0",
        "   1.2. dev.pulse.width = <w>",
        "   1.3. Verify 'Width': w == <w>",
        "   1.4. Verify 'Period': w * 2 == <w * 2>",
        "2. Deep recursion",
        "   2.1. Verify 'Bottom' is True",
    ]
    [test] = record_of(project)["tests"]
    assert test["unscoped"] == []
