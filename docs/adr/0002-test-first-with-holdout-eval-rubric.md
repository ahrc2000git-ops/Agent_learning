# Test-First Implementation with Independent Holdout Eval Rubric

Before coding starts, **Planner** authors and gets explicit user sign-off on two separate artifacts: a **Spec** (what to build) and an independent **Eval Rubric** (how **Evaluator** will judge satisfaction). **Tester** derives automated tests strictly from the **Spec** and confirms they fail (Red phase) before **Coder** unlocks; **Eval Rubric** is strictly held out from both **Tester** and **Coder** so neither tests nor implementation can overfit the evaluation criteria.

## Considered Options

- **Code-first, then write tests**: Faster on the happy path, but risks tests shaped around a flawed implementation rather than the **Spec**.
- **Shared Eval Rubric visible to Tester and Coder**: Simpler artifact plumbing, but collapses automated testing and independent evaluation into checking the same thing.
- **Test-first from Spec + holdout Eval Rubric (chosen)**: Keeps automated tests and independent evaluation orthogonal, and guarantees an objective bar before any code is written.

## Consequences

- **Planner** clarifies with the user for as many rounds as needed until the user confirms both the **Spec** and **Eval Rubric** are sufficient.
- **Coder** is blocked at tool execution time from modifying **Tester**-authored or test-pattern files; defective pre-written tests are escalated via a structured **Test Dispute** back through the **Orchestrator**.
- **Evaluator** receives read/search tools plus `run_command` (no write tools) so it can independently verify runtime and build criteria from the **Eval Rubric** once **Tester** reports Green.
