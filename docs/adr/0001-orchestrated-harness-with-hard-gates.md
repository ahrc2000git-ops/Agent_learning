# Orchestrated Harness with Deterministic Stage Gates

We removed the legacy fixed linear pipeline and standardized on a single LLM-driven **Orchestrator** bounded by deterministic Python completion gates. The Orchestrator remains free to decide whether **Researcher** is needed, how to phrase handoffs, and how to recover from failures or **Test Disputes**, while Python enforces non-negotiable invariants (no coding before locked **Spec** + Red tests, no evaluation before fresh Green tests, no approval without **Evaluator** sign-off, and invalidation of Green status after any edit).

## Considered Options

- **Fixed linear pipeline**: Deterministic, but cannot conditionally research, route **Test Disputes** back to **Tester** or **Planner**, or adapt on **Evaluator** feedback.
- **Unconstrained LLM Orchestrator**: Flexible, but can skip tests, evaluate against stale test runs, or declare success without **Evaluator** approval.
- **Hybrid Orchestrator + Python stage gates (chosen)**: Combines adaptive routing with hard-enforced quality invariants.

## Consequences

- Every state transition is validated in Python; invalid transitions are rejected back to the Orchestrator as structured error events.
- Any modification made by **Coder** automatically clears prior Green test status so **Tester** must re-verify before **Evaluator** can run.
