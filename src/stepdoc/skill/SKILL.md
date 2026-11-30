---
name: stepdoc
description: Write and document pytest tests with stepdoc. Use when writing or changing tests that use `step()`, writing a bridge that records actions on the system under test (HTTP client, database, CLI, device), adding checks, running in dry-run, or generating and reviewing test procedures and executed reports.
license: MIT
metadata:
  stepdoc-version: "{{stepdoc_version}}"
---

# stepdoc

stepdoc turns pytest tests into two documents from one source:

- a **procedure** with symbolic values (`dev.map.dac.level = <level>`, `GET /users/<user_id>`), and
- an **executed report** with concrete values, ✓/✗ per step and timing.

The test code is the only source. Write plain pytest; stepdoc reads the structure
from `with step(...)` blocks, the actions from the system under test's own events,
and the symbolic names from the source code.

## Writing a test

```python
import pytest
from stepdoc import step


@pytest.mark.parametrize("name, age", [("Ana", 0), ("Bo", 120)])
def test_user_lifecycle(api, name, age):
    with step("Create user"):
        r = api.post("/users", json={"name": name, "age": age})
        assert r.status_code == 201
        user_id = r.json()["id"]

    with step("Read user back"):
        r = api.get(f"/users/{user_id}")
        assert r.json()["age"] == age
```

Rules that keep the procedure readable:

1. **One `with step("…")` per thing a reviewer would check off.** Titles are short
   imperative phrases: "Create user", "Select mode and level".
2. **Nest steps** for sub-procedures. Nesting decides the numbering (1, 1.1, 1.2.1);
   actions, checks and child steps share it.
3. **Make a value a test parameter** (`@pytest.mark.parametrize`, a strategy)
   when it varies between cases: only values that come from parameters document
   as `<name>` (`dev.map.dac.level = level` with `level` a parameter reads
   `<level>`). Constants, local variables, fixtures and other objects' attributes
   document as this run's value (`= 2048`).
4. **Use `@step("…")` on helpers** that form one logical step (`wait_pll_lock`).
   Add `record=False` when the helper's low-level actions would only add noise.
   Helpers may call helpers, at any depth: actions, steps and `verify` checks
   made further down still go into the step that is open (`verify` needs
   pytest-verifier 0.11+). No need to flatten them into the test.
5. **Keep actions inside steps.** Actions outside any step land in an "Unscoped"
   section.
6. **Assert inside the step it belongs to.** A failing assert is attached to its
   step; a read on the assert's line (`assert dev.map.adc.value == 0`) is shown on
   the check's line.
7. **Name computed values** with `stepdoc.value("code", level * 2)` when the
   expression would read badly or passes through a helper.
8. **Say why with `note=`** when the title alone does not: `step("Fill the FIFO",
   note="512 words, 12 reserved")`. It is shown under the step's line.
9. **Name loops with `stepdoc.repeat("Drain the FIFO", until="FIFO is empty")`**
   around the `for`/`while`. With a title it is a step of its own (top level or
   nested); add `counter="write_count"` (and `inc=4` when it does not grow by 1)
   when the test counts the passes. See [references/bridges.md](references/bridges.md).
10. **Document the test in its docstring.** A summary line (and paragraphs), then
    optionally `Objective:` and `Acceptance criteria:` (also `Pass criteria:`),
    each a sentence or a `-`/`1.` list, text on the heading's line or indented
    under it. The procedure and the report show them above the parameters and
    steps; other lines ending in `:` stay text. Only the test function's own
    docstring counts, not a class's or module's.

    ```python
    def test_cmd_fifo_fill(esm_dev, channel, verify):
        """Fill the CMD FIFO until the TX flag sets.

        Objective:
            Confirm the FIFO accepts its full depth before it reports full.

        Acceptance criteria:
            1. The TX flag sets after exactly 500 writes.
            2. No write is lost or reported as an error.
        """
    ```
11. **Name a shared starting state with `stepdoc.precondition("System Mode A")`.**
    Use it for a state with a name of its own that tests start from (an operating
    mode, a calibrated bench), not for every fixture: plain fixture steps belong
    in Setup. Decorate the fixture that establishes it, `@pytest.fixture` on top;
    use `with stepdoc.precondition("…"):` in a test or helper. It documents as
    `P1`, `P1.1`… under **Pre-conditions**. See
    [references/preconditions.md](references/preconditions.md).

## Bridges: where actions come from

stepdoc ships no drivers or clients. A **bridge** in `conftest.py` connects the
system under test's events to `stepdoc.record_action(target, op, value, **meta)`:

```python
@pytest.fixture
def dev(stepdoc_dry_run):
    d = Device.simulated() if stepdoc_dry_run else Device("TCPIP::10.0.0.5")
    d.on_write(lambda reg, val: stepdoc.record_action(reg.path, "write", val, value_from=("value",)))
    d.on_read(lambda reg, val: stepdoc.record_action(reg.path, "read", val))
    return d
```

List the library modules in `stepdoc_skip_modules` so stepdoc looks past them for
the test's own line. See [references/bridges.md](references/bridges.md) for HTTP,
database, CLI and device recipes and every `record_action` argument.

## Checks

- Plain `assert` works. Passing asserts are recorded only with
  `enable_assertion_pass_hook = true` in the pytest ini.
- `step("Output in range", check=vout < 3.3)` records a one-line step.
- Backticks in a title mark monospace, as in Markdown: `step("Write into `dut.reg1 = 1`")`.
  In f-strings use `fmt.mono` (`from stepdoc import fmt`), which picks a safe fence:
  `step(f"Write into {fmt.mono(reg.path)}")`. HTML outputs show these spans as code.
- A bare `step("dut.reg1 = 45")` statement records a one-line step without a check:
  `1.2` inside an open step, a top-level step outside one. Event listeners can log
  with it. `s = step("…")` kept for a later `with s:` records nothing by itself.
- `stepdoc.attach_check(check, text)` adds a check to the current step.
- `check=` accepts a `bool`, a callable returning `bool`, a `stepdoc.Check`, or an
  object a registered converter understands. Anything else raises `CheckTypeError`.
- A comment directly above a check (or at the end of its line) is its note:
  `Verify dat.txfe == 1 (CMD FIFO empty)`. Write it for the reader; `note=` on a
  verify check wins. `stepdoc_comment_notes = false` turns comment notes off.
- pytest-verifier's `actual_name=` and `expected_name=` word a verify check in
  place of its source: `verify.equal(f, wdata, actual_name=f"blk.reg{ch}.F",
  expected_name="wdata")` reads `Verify blk.reg<ch>.F == <wdata>` in the procedure
  and `blk.reg3.F == wdata (243)` in the report (references/checks.md).
- stepdoc never compares values itself.

Details: [references/checks.md](references/checks.md).

## Configuration

```toml
[tool.pytest.ini_options]
stepdoc_skip_modules = ["httpx", "mydevice"]
enable_assertion_pass_hook = true
```

## Generating and reviewing the documents

```bash
pytest --stepdoc-procedure=out/procedure.md --stepdoc-report=out/report.html --stepdoc-record=out/run.json
pytest --stepdoc-dry-run --stepdoc-procedure=out/procedure.md   # against simulated backends
stepdoc render out/run.json --procedure procedure.html          # again, without running tests
pytest --stepdoc-generic=out/step-generic.json                  # generic procedure as JSON, one entry per test
```

The file extension picks the format: `.md`, `.html`, `.txt` or `.tex` (a LaTeX fragment to `\input`).

**After writing or changing a test, generate the procedure and read it.** Check that:

- every step has a clear title and at least one action or check;
- parameters show as `<name>`, not as one run's literal values;
- a register picked by a variable (`getattr(blk, f"reg{ch}")`, `regs[i]`) shows
  as `reg<ch>` / `regs[<i>]`, through one local alias at most a few hops deep;
- no line says "value from this run" (the source was not found: check
  `stepdoc_skip_modules` or the bridge's `value_from`);
- nothing important is in "Unscoped";
- a named starting state is under "Pre-conditions", once per test, and tests
  that share its fixture say "already established, applied in …";
- polling shows as one "Poll …" line, and a loop as one "Repeat" entry, not
  dozens of lines.

See [references/review.md](references/review.md) for common mistakes and fixes,
and [references/dry-run.md](references/dry-run.md) for running without the real
system.

## Without pytest

`stepdoc.core` never imports pytest. In scripts or test stations:

```python
from stepdoc import Recorder, dumps, step

with Recorder("bench run") as rec:
    with step("Configure"):
        ...
open("run.json", "w").write(dumps(rec))
```

Then `stepdoc render run.json --procedure procedure.md`.
