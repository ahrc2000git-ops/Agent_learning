"""Scripted providers for an offline demo Run: no API key or credits needed.

The Orchestrator gates, file/command tools, test-file protection, and subprocess
test/eval execution are all real — only the model responses are scripted.
"""

import json
from types import SimpleNamespace

from provider import Provider

CALCULATOR = '''"""A tiny calculator module."""


def add(a, b):
    """Return the sum of a and b."""
    return a + b


def subtract(a, b):
    """Return the difference of a and b."""
    return a - b
'''

TESTS = '''import unittest

from calculator import add, subtract


class CalculatorTests(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(2, 3), 5)

    def test_subtract(self):
        self.assertEqual(subtract(5, 3), 2)


if __name__ == "__main__":
    unittest.main()
'''

SPEC = """# Spec: calculator

## Goal
Provide a small Python calculator module in the Workspace.

## Requirements
1. `calculator.py` exports `add(a, b)` returning `a + b`.
2. `calculator.py` exports `subtract(a, b)` returning `a - b`.
"""

EVAL_RUBRIC = """# Eval Rubric: calculator

1. Importing `calculator` and running `add(-4, 10)` returns `6` and `subtract(3, 9)` returns `-6` (checked via Python CLI smoke check).
2. `calculator.py` is clean, readable, and contains docstrings on exported functions.
3. No Harness bookkeeping files were written into the Workspace.
"""


def _text(content):
    msg = SimpleNamespace(content=content, tool_calls=None)
    return SimpleNamespace(choices=[SimpleNamespace(message=msg)], usage=None)


def _tool_calls(calls):
    tool_calls = [
        {
            "id": f"call_{i}",
            "type": "function",
            "function": {"name": name, "arguments": json.dumps(args)},
        }
        for i, (name, args) in enumerate(calls)
    ]
    msg = SimpleNamespace(content=None, tool_calls=tool_calls)
    return SimpleNamespace(choices=[SimpleNamespace(message=msg)], usage=None)


def _planner():
    plan = {"status": "ready", "spec": SPEC, "eval_rubric": EVAL_RUBRIC}
    return Provider(responder=lambda messages, *, model, tools=None: _text(json.dumps(plan)))


def _tester():
    def responder(messages, *, model, tools=None):
        user_msg = messages[1]["content"]
        has_tool_result = any(m.get("role") == "tool" for m in messages)

        if "MODE: RED PHASE" in user_msg:
            if not has_tool_result:
                return _tool_calls([
                    ("write_file", {"path": "test_calculator.py", "content": TESTS}),
                    ("run_command", {"command": "python3 -m unittest discover -v"}),
                ])
            last = messages[-1]["content"]
            failed = '"exit_code": 0' not in last
            return _text(json.dumps({
                "red_confirmed": failed,
                "test_files": ["test_calculator.py"],
                "summary": "Wrote unit tests for add and subtract; confirmed Red failure before implementation.",
                "failure_output": last[:300],
            }))

        if not has_tool_result:
            return _tool_calls([("run_command", {"command": "python3 -m unittest discover -v"})])
        last = messages[-1]["content"]
        passed = '"exit_code": 0' in last
        return _text(json.dumps({
            "passed": passed,
            "failures": "" if passed else last,
            "summary": "All calculator tests passed." if passed else "Tests failed.",
        }))

    return Provider(responder=responder)


def _coder():
    def responder(messages, *, model, tools=None):
        has_tool_result = any(m.get("role") == "tool" for m in messages)
        if not has_tool_result:
            return _tool_calls([
                ("write_file", {"path": "calculator.py", "content": CALCULATOR}),
                ("run_command", {"command": "python3 -m unittest discover -v"}),
            ])
        return _text(json.dumps({
            "status": "done",
            "summary": "Implemented calculator.py and verified tests pass locally.",
            "files_changed": ["calculator.py"],
        }))

    return Provider(responder=responder)


def _evaluator():
    def responder(messages, *, model, tools=None):
        has_tool_result = any(m.get("role") == "tool" for m in messages)
        if not has_tool_result:
            return _tool_calls([
                ("read_file", {"path": "calculator.py"}),
                (
                    "run_command",
                    {
                        "command": (
                            'python3 -c "import calculator as c; '
                            'assert c.add(-4, 10) == 6 and c.subtract(3, 9) == -6; print(\'EVAL_OK\')"'
                        )
                    },
                ),
            ])
        last = messages[-1]["content"]
        ok = "EVAL_OK" in last
        return _text(json.dumps({
            "approved": ok,
            "feedback": "" if ok else "Independent smoke check failed.",
            "criteria_results": [
                {"criterion": "Independent CLI smoke check", "passed": ok, "evidence": last[:200]},
            ],
        }))

    return Provider(responder=responder)


def demo_providers():
    return {
        "planner": _planner(),
        "tester": _tester(),
        "coder": _coder(),
        "evaluator": _evaluator(),
    }


def demo_orchestrator():
    """Scripted routing: planner -> tester_red -> coder -> tester_green -> evaluator."""
    actions = ["planner", "tester_red", "coder", "tester_green", "evaluator", "finish"]

    def responder(messages, *, model, tools=None):
        action = actions.pop(0) if actions else "finish"
        return _text(json.dumps({
            "next": action,
            "input": "Follow the standard test-first demo flow.",
            "reason": "scripted demo orchestrator",
        }))

    return Provider(responder=responder)
