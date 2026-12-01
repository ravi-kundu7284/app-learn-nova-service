import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

_PY_HARNESS = r'''
import json
import sys
import traceback

with open(sys.argv[1], "r", encoding="utf-8") as fh:
    payload = json.load(fh)

code = payload["code"]
fn_name = payload["function_name"]
tests = payload["tests"]

namespace = {}
try:
    exec(compile(code, "<candidate>", "exec"), namespace)
except Exception:
    print(json.dumps({"compile_error": traceback.format_exc()}))
    sys.exit(0)

fn = namespace.get(fn_name)
if fn is None and "Solution" in namespace:
    sol = namespace["Solution"]()
    fn = getattr(sol, fn_name, None)

if not callable(fn):
    print(json.dumps({"compile_error": f"Function '{fn_name}' was not found."}))
    sys.exit(0)

results = []
for idx, tc in enumerate(tests):
    args = tc.get("args", [])
    expected = tc.get("expected")
    try:
        actual = fn(*args)
        passed = actual == expected
        results.append({
            "index": idx + 1,
            "passed": bool(passed),
            "actual": repr(actual),
            "error": "",
        })
    except Exception as exc:
        results.append({
            "index": idx + 1,
            "passed": False,
            "actual": "",
            "error": f"{type(exc).__name__}: {exc}",
        })

print(json.dumps({"results": results}))
'''


def evaluate_python_solution(
    code: str,
    function_name: str,
    tests: list[dict[str, Any]],
    reveal_inputs: bool = True,
    timeout_seconds: float = 2.5,
) -> dict[str, Any]:
    """Run candidate Python code in an isolated interpreter (-I) against JSON test cases."""
    if not tests:
        return {
            "verdict": "wrong_answer",
            "passed_tests": 0,
            "total_tests": 0,
            "runtime_ms": 0,
            "feedback": "No test cases are configured for this problem.",
            "cases": [],
        }

    started = time.perf_counter()
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        harness_path = tmp_path / "harness.py"
        data_path = tmp_path / "payload.json"
        harness_path.write_text(_PY_HARNESS, encoding="utf-8")
        data_path.write_text(
            json.dumps({"code": code, "function_name": function_name, "tests": tests}),
            encoding="utf-8",
        )
        try:
            proc = subprocess.run(
                [sys.executable, "-I", str(harness_path), str(data_path)],
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                cwd=tmpdir,
            )
        except subprocess.TimeoutExpired:
            elapsed = int((time.perf_counter() - started) * 1000)
            return {
                "verdict": "timeout",
                "passed_tests": 0,
                "total_tests": len(tests),
                "runtime_ms": elapsed,
                "feedback": "Time limit exceeded. Check for infinite loops or optimize time complexity.",
                "cases": [],
            }

    elapsed = int((time.perf_counter() - started) * 1000)
    if proc.returncode != 0:
        return {
            "verdict": "runtime_error",
            "passed_tests": 0,
            "total_tests": len(tests),
            "runtime_ms": elapsed,
            "feedback": (proc.stderr or "Execution failed.").strip()[:500],
            "cases": [],
        }

    try:
        parsed = json.loads(proc.stdout.strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError):
        return {
            "verdict": "runtime_error",
            "passed_tests": 0,
            "total_tests": len(tests),
            "runtime_ms": elapsed,
            "feedback": "Runner produced invalid output.",
            "cases": [],
        }

    if "compile_error" in parsed:
        return {
            "verdict": "runtime_error",
            "passed_tests": 0,
            "total_tests": len(tests),
            "runtime_ms": elapsed,
            "feedback": parsed["compile_error"][:500],
            "cases": [],
        }

    outcomes = []
    passed_count = 0
    raw_results = parsed.get("results", [])
    for tc, item in zip(tests, raw_results):
        ok = bool(item.get("passed"))
        if ok:
            passed_count += 1
        outcomes.append(
            {
                "index": item.get("index", 0),
                "passed": ok,
                "input_preview": repr(tc.get("args", [])) if reveal_inputs else "Hidden test case",
                "expected_preview": repr(tc.get("expected")) if reveal_inputs else "Hidden",
                "actual_preview": item.get("actual", "") if reveal_inputs else ("Passed" if ok else "Mismatch"),
                "error": item.get("error", ""),
            }
        )

    total = len(tests)
    if passed_count == total:
        verdict = "accepted"
        feedback = f"All {total} test cases passed! Check if your solution meets the target complexity."
    elif any(c["error"] for c in outcomes):
        verdict = "runtime_error"
        feedback = f"{passed_count}/{total} test cases passed. Fix the runtime error on failing cases."
    else:
        verdict = "wrong_answer"
        feedback = f"{passed_count}/{total} test cases passed. Review edge cases and boundary conditions."

    return {
        "verdict": verdict,
        "passed_tests": passed_count,
        "total_tests": total,
        "runtime_ms": elapsed,
        "feedback": feedback,
        "cases": outcomes,
    }


def validate_dsa_draft_payload(payload: dict[str, Any]) -> tuple[str, str]:
    """Validate an AI-generated DSA problem draft by running its reference solution against all tests."""
    ref_code = str(payload.get("reference_solution") or "").strip()
    fn_name = str(payload.get("function_name") or "solve").strip()
    tests = list(payload.get("public_tests") or []) + list(payload.get("hidden_tests") or [])
    if not ref_code or not tests:
        return "failed", "Draft is missing reference_solution or test cases."

    outcome = evaluate_python_solution(ref_code, fn_name, tests, reveal_inputs=True)
    if outcome["verdict"] == "accepted":
        return "passed", f"Automated check passed ({outcome['passed_tests']}/{outcome['total_tests']} tests in {outcome['runtime_ms']}ms)."
    return "failed", f"Automated check failed ({outcome['verdict']}): {outcome['feedback']}"
