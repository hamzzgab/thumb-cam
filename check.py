#!/usr/bin/env python3
"""Check the whole project. Reads only; never talks to the camera.

  python3 check.py

Runs the layout check, the linter and every test (shared evenly between a few processes), then looks at
each function's length and CRAP score: complexity squared times (1 - coverage) cubed, plus complexity.
A high score means complicated code that the tests hardly touch.
"""

import ast
import json
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parent
CODE = ('src', 'tests', 'check.py', 'release.py')
# ruff, pytest and coverage live here; pillow and pyusb come from the project's own environment
TOOLS = Path(os.environ.get('CHECK_TOOLS', Path.home() / '.virtualenvs/.venv')) / 'bin'
LONGEST, WORST_CRAP = 50, 30
HAS_FIRMWARE = any(ROOT.glob('firmware/*/copy1.bin'))  # a public copy has none
AT_ONCE = max(2, (os.cpu_count() or 4) - 2)  # test processes side by side; two cores stay free
ONLY_COMPLEXITY = ('--isolated', '--select', 'C901', '--config', 'lint.mccabe.max-complexity=0')


class Function(NamedTuple):
    place: str
    lines: int
    complexity: int
    coverage: float

    @property
    def crap(self):
        return self.complexity**2 * (1 - self.coverage) ** 3 + self.complexity


def run(*command, **more):
    packages = os.pathsep.join(map(str, ROOT.glob('venv/lib/python3*/site-packages')))
    env = {**os.environ, 'PYTHONPATH': packages, 'PYTHONDONTWRITEBYTECODE': '1', **more}
    done = subprocess.run([str(c) for c in command], cwd=ROOT, env=env, capture_output=True, text=True)
    return done.returncode, (done.stdout + done.stderr).strip()


def ruff(*args):
    return run(TOOLS / 'ruff', *args, '--no-cache', *CODE)


def run_tests(folder):
    """Return (how many tests there are, [(exit status, output) of each part]); coverage goes in folder."""
    data = {'COVERAGE_FILE': str(folder / 'coverage'), 'COVERAGE_CORE': 'sysmon'}  # sysmon is the quick way
    pytest = ('-m', 'pytest', '-p', 'no:cacheprovider', '-rs', 'tests')

    def part(number):
        share = {'TEST_PART': f'{number}/{AT_ONCE}'}
        return run(TOOLS / 'coverage', 'run', '--parallel-mode', *pytest, **data, **share)

    with ThreadPoolExecutor(AT_ONCE + 1) as pool:
        listed = pool.submit(run, TOOLS / 'python', *pytest, '--collect-only')
        results = list(pool.map(part, range(AT_ONCE)))
    run(TOOLS / 'coverage', 'combine', **data)
    run(TOOLS / 'coverage', 'json', '-o', folder / 'coverage.json', **data)
    return counted(listed.result()[1], 'tests collected'), results


def counted(output, word):
    """The number before a word in pytest's summary, or 0."""
    found = re.findall(rf'(\d+) {word}', output)
    return int(found[-1]) if found else 0


def complexities():
    """{(file, line): complexity} as ruff counts it."""
    _, out = ruff('check', *ONLY_COMPLEXITY, '--output-format', 'json')
    found = {}
    for row in json.loads(out):
        file = str(Path(row['filename']).relative_to(ROOT))
        found[file, row['location']['row']] = int(row['message'].split('(')[1].split()[0])
    return found


def covered_part(node, figures):
    """How much of a function's body the tests ran. A file without figures was never run."""
    body = range(node.body[0].lineno, node.end_lineno + 1)
    ran = sum(line in body for line in figures.get('executed_lines', ()))
    missed = sum(line in body for line in figures.get('missing_lines', ()))
    return ran / (ran + missed) if ran else 0.0


def functions(measured):
    """Every function in the project."""
    complexity = complexities()
    files = [ROOT / 'check.py', ROOT / 'release.py', *ROOT.glob('src/**/*.py'), *ROOT.glob('tests/**/*.py')]
    for path in sorted(files):
        name = str(path.relative_to(ROOT))
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                yield Function(
                    f'{name}:{node.lineno} {node.name}',
                    node.end_lineno - node.lineno + 1,
                    complexity[name, node.lineno],
                    covered_part(node, measured.get(name, {})),
                )


def report(name, good, detail=''):
    print('PASS' if good else 'FAIL', name)
    if not good and detail:
        print(detail)
    return good


def check_tests(expected, results):
    """Every part must pass, and together they must cover every test. Returns (good, number skipped)."""
    broken = '\n'.join(out for status, out in results if status)
    passed = sum(counted(out, 'passed') for _, out in results)
    skipped = sum(counted(out, 'skipped') for _, out in results)
    good = report('tests', not broken, broken)
    whole = report(
        'no test left out', 0 < expected == passed + skipped, f'  {expected} exist, {passed} passed'
    )
    print(f'     {passed} of {expected} tests passed, {skipped} skipped')
    for reason in sorted(
        {m for _, out in results for m in re.findall(r'^SKIPPED \[\d+\] \S+ (.*)$', out, re.M)}
    ):
        print(f'     skipped: {reason}')
    return good and whole, skipped


def check_functions(found, judge_crap):
    long = [f'  {f.place}: {f.lines} lines' for f in found if f.lines > LONGEST]
    risky = [f'  {f.place}: CRAP {f.crap:.0f}' for f in found if f.crap > WORST_CRAP]
    longest = max(found, key=lambda f: f.lines)
    hardest = max(found, key=lambda f: f.complexity)
    worst = max(found, key=lambda f: f.crap)
    ok = [report(f'no function over {LONGEST} lines', not long, '\n'.join(long))]
    if judge_crap:
        ok.append(report(f'no CRAP score over {WORST_CRAP}', not risky, '\n'.join(risky)))
    else:
        print('SKIP CRAP score: it needs the tests that were skipped')
    print(f'     longest function: {longest.lines} lines, {longest.place}')
    print(f'     highest complexity: {hardest.complexity}, {hardest.place}')
    print(f'     worst CRAP score: {worst.crap:.1f}, {worst.place} ({worst.coverage:.0%} tested)')
    return all(ok)


def main():
    if not (TOOLS / 'ruff').exists():
        sys.exit(
            f'ruff, pytest and coverage are expected in {TOOLS}. Set CHECK_TOOLS to another environment.'
        )
    layout, layout_out = ruff('format', '--check')
    lint, lint_out = ruff('check')
    ok = [report('layout', layout == 0, layout_out), report('lint', lint == 0, lint_out)]
    with tempfile.TemporaryDirectory() as folder:
        good, skipped = check_tests(*run_tests(Path(folder)))
        ok.append(good)
        figures = json.loads(Path(folder, 'coverage.json').read_text())
    print(f'     {figures["totals"]["percent_covered"]:.0f}% of all lines tested')
    ok.append(check_functions(list(functions(figures['files'])), judge_crap=not skipped or HAS_FIRMWARE))
    print('ALL GOOD' if all(ok) else 'NOT GOOD')
    sys.exit(not all(ok))


if __name__ == '__main__':
    main()
