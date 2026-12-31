"""Automated tests for the hard-gated orchestrated Harness."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from harness.clickup import fetch_clickup_ticket, parse_clickup_id
from harness.demo import demo_orchestrator, demo_providers
from harness.orchestrator import run_orchestrated
from harness.roles import ROLES, build_messages
from harness.state import check_workspace_clean, load_workspaces, select_workspace
from harness.tools import WorkspaceGuard, build_registry, command_needs_approval, is_test_path
from provider import Provider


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


def _init_git_repo(path: Path):
    subprocess.run(["git", "init"], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=path, check=True, capture_output=True)
    (path / "README.md").write_text("# Target Repo\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=path, check=True, capture_output=True)


def _scripted_orchestrator(actions):
    queue = list(actions)

    def responder(messages, *, model, tools=None):
        nxt = queue.pop(0) if queue else "finish"
        return _text(json.dumps({"next": nxt, "input": f"run {nxt}", "reason": "test"}))

    return Provider(responder=responder)


class ClickUpTests(unittest.TestCase):
    def test_parse_clickup_url_and_id(self):
        self.assertEqual(parse_clickup_id("https://app.clickup.com/t/86a1b2c3d"), "86a1b2c3d")
        self.assertEqual(parse_clickup_id("https://app.clickup.com/t/901234/86a1b2c3d?tab=details"), "86a1b2c3d")
        self.assertEqual(parse_clickup_id("86a1b2c3d"), "86a1b2c3d")
        with self.assertRaises(ValueError):
            parse_clickup_id("https://app.clickup.com/invalid")

    def test_fetch_clickup_ticket_formats_markdown(self):
        def fake_get(path):
            if path == "/task/86xyz":
                return {
                    "id": "86xyz",
                    "name": "Add health endpoint",
                    "status": {"status": "in progress"},
                    "url": "https://app.clickup.com/t/86xyz",
                    "tags": [{"name": "backend"}],
                    "markdown_description": "Return 200 OK on /health.",
                }
            if path == "/task/86xyz/comment":
                return {"comments": [{"user": {"username": "ali"}, "comment_text": "Include version field."}]}
            raise AssertionError(path)

        ticket = fetch_clickup_ticket("https://app.clickup.com/t/86xyz", fetcher=fake_get)
        self.assertEqual(ticket["id"], "86xyz")
        self.assertIn("Add health endpoint", ticket["markdown"])
        self.assertIn("Return 200 OK on /health.", ticket["markdown"])
        self.assertIn("Include version field.", ticket["markdown"])


class WorkspaceConfigAndToolsTests(unittest.TestCase):
    def test_first_run_workspace_selection_persists_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo_a = tmp_path / "repo_a"
            repo_a.mkdir()
            config_file = tmp_path / "workspaces.json"

            answers = iter([str(repo_a), "", "y"])
            selected = select_workspace(config_path=config_file, prompt_fn=lambda _: next(answers))
            self.assertEqual(selected, repo_a.resolve())
            self.assertEqual(load_workspaces(config_file), [str(repo_a.resolve())])

    def test_workspace_tools_gitignore_edit_grep_and_test_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo = tmp_path / "repo"
            repo.mkdir()
            _init_git_repo(repo)
            (repo / ".gitignore").write_text("ignored_dir/\n", encoding="utf-8")
            (repo / "ignored_dir").mkdir()
            (repo / "ignored_dir" / "secret.txt").write_text("hidden", encoding="utf-8")
            (repo / "node_modules").mkdir()
            (repo / "node_modules" / "pkg.js").write_text("noise", encoding="utf-8")
            (repo / "app.py").write_text("def greet():\n    return 'hi'\n", encoding="utf-8")

            from harness.state import RunState

            state = RunState("ticket", root=tmp_path / "runs", workspace=repo)
            state.save("spec.md", "# Spec")
            state.save("eval-rubric.md", "# Secret Holdout Eval")
            guard = WorkspaceGuard()
            registry = build_registry(state, guard)

            listed = registry["list_files"].handler()
            self.assertIn("app.py", listed)
            self.assertNotIn("node_modules/pkg.js", listed)
            self.assertNotIn("ignored_dir/secret.txt", listed)

            grep_out = registry["grep_search"].handler(pattern="def greet")
            self.assertIn("app.py:1:", grep_out)

            # Surgical edit works for coder on production files.
            edit_msg = registry["edit_file"].handler(
                path="app.py", old_text="return 'hi'", new_text="return 'hello'", _role_name="coder"
            )
            self.assertIn("edited app.py", edit_msg)
            self.assertIn("hello", (repo / "app.py").read_text(encoding="utf-8"))

            # Tester creates a test file -> Coder is blocked from editing or writing it or other test patterns.
            registry["write_file"].handler(path="custom_check.py", content="assert True\n", _role_name="tester")
            with self.assertRaises(PermissionError):
                registry["write_file"].handler(path="custom_check.py", content="pass\n", _role_name="coder")
            with self.assertRaises(PermissionError):
                registry["write_file"].handler(path="src/app.spec.ts", content="x", _role_name="coder")

            # Holdout artifact enforcement.
            self.assertNotIn("eval-rubric.md", registry["list_artifacts"].handler(_role_name="tester"))
            self.assertNotIn("eval-rubric.md", registry["list_artifacts"].handler(_role_name="coder"))
            self.assertIn("eval-rubric.md", registry["list_artifacts"].handler(_role_name="evaluator"))
            with self.assertRaises(PermissionError):
                registry["read_artifact"].handler(name="eval-rubric.md", _role_name="tester")
            with self.assertRaises(PermissionError):
                registry["read_artifact"].handler(name="eval-rubric.md", _role_name="coder")
            self.assertIn("Holdout", registry["read_artifact"].handler(name="eval-rubric.md", _role_name="evaluator"))

            # Command approval policy.
            self.assertFalse(command_needs_approval({"command": "python3 -m unittest discover -v"}))
            self.assertFalse(command_needs_approval({"command": "npm test"}))
            self.assertTrue(command_needs_approval({"command": "git push origin main"}))
            self.assertTrue(command_needs_approval({"command": "git commit -m 'nope'"}))
            self.assertTrue(is_test_path("tests/unit/foo.py"))
            self.assertTrue(is_test_path("src/component.spec.ts"))
            self.assertFalse(is_test_path("src/calculator.py"))

    def test_workspace_agents_md_auto_loaded(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "AGENTS.md").write_text("Use Angular 19 standalone components.\n", encoding="utf-8")
            msgs = build_messages(ROLES["coder"], "Build widget", workspace=repo)
            self.assertIn("Use Angular 19 standalone components.", msgs[0]["content"])


class OrchestratorHardGatesTests(unittest.TestCase):
    def test_full_demo_flow_stages_without_committing_and_posts_clickup_comment(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo = tmp_path / "target_repo"
            repo.mkdir()
            _init_git_repo(repo)
            self.assertTrue(check_workspace_clean(repo, prompt_fn=lambda _: "n"))

            posted_comments = []

            def fake_poster(path, payload):
                posted_comments.append((path, payload))
                return {"id": "comment_1"}

            state, status = run_orchestrated(
                "ClickUp Ticket: Build calculator",
                ticket_id="86abc123",
                providers=demo_providers(),
                orchestrator_provider=demo_orchestrator(),
                approve=lambda _: True,
                prompt_fn=lambda _: "y",
                clickup_poster=fake_poster,
                runs_root=tmp_path / "runs",
                workspace=repo,
            )

            self.assertEqual(status, "approved")
            # Changes are staged, NOT committed.
            staged = subprocess.run(
                ["git", "diff", "--cached", "--name-only"],
                cwd=repo,
                check=True,
                capture_output=True,
                text=True,
            ).stdout.splitlines()
            self.assertEqual(sorted(staged), ["calculator.py", "test_calculator.py"])
            commit_count = subprocess.run(
                ["git", "rev-list", "--count", "HEAD"],
                cwd=repo,
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
            self.assertEqual(commit_count, "1")

            # Harness bookkeeping artifacts live ONLY in state.dir, never in the external repo.
            for meta in ("spec.md", "eval-rubric.md", "test-results.json", "evaluation.json"):
                self.assertTrue((state.dir / meta).exists())
                self.assertFalse((repo / meta).exists())

            # Completion comment posted to ClickUp after approval.
            self.assertEqual(len(posted_comments), 1)
            self.assertEqual(posted_comments[0][0], "/task/86abc123/comment")
            self.assertIn("calculator.py", posted_comments[0][1]["comment_text"])

    def test_gates_block_out_of_order_calls_and_holdout_rubric_never_leaks(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            seen_by_tester = []
            seen_by_coder = []
            secret_marker = "UNIQUE_HOLDOUT_RUBRIC_TOKEN_999"

            planner = Provider(
                responder=lambda m, *, model, tools=None: _text(
                    json.dumps({
                        "status": "ready",
                        "spec": "# Spec\nBuild feature X.",
                        "eval_rubric": f"# Eval Rubric\nCheck {secret_marker}.",
                    })
                )
            )

            def tester_resp(messages, *, model, tools=None):
                seen_by_tester.append(messages[1]["content"])
                if "MODE: RED PHASE" in messages[1]["content"]:
                    return _text(json.dumps({"red_confirmed": True, "test_files": ["test_x.py"], "summary": "red", "failure_output": "AssertionError"}))
                return _text(json.dumps({"passed": True, "failures": "", "summary": "green"}))

            def coder_resp(messages, *, model, tools=None):
                seen_by_coder.append(messages[1]["content"])
                return _text(json.dumps({"status": "done", "summary": "coded", "files_changed": ["x.py"]}))

            evaluator = Provider(
                responder=lambda m, *, model, tools=None: _text(
                    json.dumps({"approved": secret_marker in m[1]["content"], "feedback": "", "criteria_results": []})
                )
            )

            # Orchestrator tries illegal shortcuts first before following the valid path.
            orch = _scripted_orchestrator([
                "coder",        # blocked: no spec, no red
                "evaluator",    # blocked: no spec, no green
                "planner",      # locks spec + eval_rubric
                "coder",        # blocked: no red yet
                "tester_red",   # confirms red
                "evaluator",    # blocked: no green yet
                "tester_green", # blocked: coder hasn't run yet
                "coder",        # runs
                "evaluator",    # blocked: green hasn't run yet
                "tester_green", # passes green
                "evaluator",    # approves
            ])

            state, status = run_orchestrated(
                "Build X",
                providers={"planner": planner, "tester": Provider(tester_resp), "coder": Provider(coder_resp), "evaluator": evaluator},
                orchestrator_provider=orch,
                approve=lambda _: True,
                prompt_fn=lambda _: "y",
                runs_root=tmp_path / "runs",
            )
            self.assertEqual(status, "approved")
            self.assertTrue(all(secret_marker not in text for text in seen_by_tester))
            self.assertTrue(all(secret_marker not in text for text in seen_by_coder))

    def test_unlimited_planner_clarification_and_refinement_loop(self):
        with tempfile.TemporaryDirectory() as tmp:
            calls = {"n": 0}

            def planner_resp(messages, *, model, tools=None):
                calls["n"] += 1
                if calls["n"] <= 4:
                    return _text(json.dumps({"status": "needs_clarification", "questions": [f"Clarify round {calls['n']}?"]}))
                if calls["n"] == 5:
                    return _text(json.dumps({"status": "ready", "spec": "# Spec v1", "eval_rubric": "# Eval v1"}))
                return _text(json.dumps({"status": "ready", "spec": "# Spec v2", "eval_rubric": "# Eval v2 with edge cases"}))

            # 4 clarification answers + 1 refinement request + final "y" sign-off.
            user_inputs = iter(["a1", "a2", "a3", "a4", "Add edge cases to eval rubric", "y"])
            state, status = run_orchestrated(
                "Ticket",
                providers={"planner": Provider(planner_resp)},
                orchestrator_provider=_scripted_orchestrator(["planner", "finish"]),
                prompt_fn=lambda _: next(user_inputs),
                runs_root=Path(tmp) / "runs",
            )
            # Orchestrator called finish without evaluator approval -> stopped_incomplete (never approved).
            self.assertEqual(status, "stopped_incomplete")
            self.assertEqual(calls["n"], 6)
            self.assertIn("v2 with edge cases", (state.dir / "eval-rubric.md").read_text(encoding="utf-8"))

    def test_dispute_and_evaluator_rejection_invalidate_green_and_cap_retries(self):
        with tempfile.TemporaryDirectory() as tmp:
            planner = Provider(
                responder=lambda m, *, model, tools=None: _text(
                    json.dumps({"status": "ready", "spec": "# Spec", "eval_rubric": "# Eval"})
                )
            )
            tester = Provider(
                responder=lambda m, *, model, tools=None: _text(
                    json.dumps(
                        {"red_confirmed": True, "test_files": ["test_a.py"], "summary": "red", "failure_output": "fail"}
                        if "MODE: RED PHASE" in m[1]["content"]
                        else {"passed": True, "failures": "", "summary": "green"}
                    )
                )
            )
            coder_calls = {"n": 0}

            def coder_resp(m, *, model, tools=None):
                coder_calls["n"] += 1
                if coder_calls["n"] == 1:
                    return _text(json.dumps({
                        "status": "blocked",
                        "dispute": {"test_file": "test_a.py", "reason": "wrong import", "suggested_route": "tester"},
                    }))
                return _text(json.dumps({"status": "done", "summary": "fixed", "files_changed": ["a.py"]}))

            evaluator = Provider(
                responder=lambda m, *, model, tools=None: _text(
                    json.dumps({"approved": False, "feedback": "Missing edge case", "criteria_results": []})
                )
            )

            orch = _scripted_orchestrator([
                "planner",
                "tester_red",
                "coder",        # raises Test Dispute -> blocked
                "tester_red",   # fixes test
                "coder",        # done
                "tester_green", # green
                "evaluator",    # reject #1 (invalidates green)
                "evaluator",    # MUST be blocked by gate (green invalidated!)
                "coder",        # fix
                "tester_green", # green again
                "evaluator",    # reject #2 -> hits max_eval_rejections=2
            ])

            state, status = run_orchestrated(
                "Ticket",
                max_eval_rejections=2,
                providers={"planner": planner, "tester": tester, "coder": Provider(coder_resp), "evaluator": evaluator},
                orchestrator_provider=orch,
                prompt_fn=lambda _: "y",
                runs_root=Path(tmp) / "runs",
            )
            self.assertEqual(status, "max_eval_rejections_reached")
            trace_kinds = [e["kind"] for e in state.read_trace()]
            self.assertIn("test_dispute", trace_kinds)


if __name__ == "__main__":
    unittest.main()
