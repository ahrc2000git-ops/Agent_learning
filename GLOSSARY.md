# Agent Learning Harness

A multi-agent software development harness that takes a ticket through orchestrated research, planning, test-first implementation, verification, and evaluation inside a target codebase.

## Language

**Harness**:
The multi-agent orchestration system that drives a Ticket from intake to an evaluated, approved change in a Workspace.
_Avoid_: Pipeline, framework

**Ticket**:
A single unit of software development work fed into the Harness, regardless of whether it originates from a Markdown file, a CLI prompt, or an issue tracker.
_Avoid_: Task, prompt, job

**Run**:
One end-to-end execution of the Harness against a single Ticket, owning its isolated trace log and run artifacts.
_Avoid_: Session, pipeline run, execution

**Workspace**:
The target codebase directory—typically an existing git repository, or an ephemeral sandbox directory when none is specified—where a Run reads and modifies code.
_Avoid_: Repo folder, sandbox, working directory

**Orchestrator**:
The sole routing agent that decides which specialist role runs next and passes instructions between roles within the Harness's hard completion gates.
_Avoid_: Router, controller, coordinator

## Roles

**Researcher**:
The specialist role that gathers codebase, documentation, and Ticket evidence before planning when a Ticket has unknowns.
_Avoid_: Explorer, analyst

**Planner**:
The specialist role that turns a Ticket and any research into a locked Spec and an independent Eval Rubric, clarifying with the user until both are sufficient.
_Avoid_: Architect, spec writer

**Tester**:
The specialist role that writes automated tests from the Spec before coding begins and independently verifies the suite passes after coding finishes.
_Avoid_: QA agent, test runner

**Coder**:
The specialist role that implements production code to satisfy the Spec and pass Tester's tests without modifying test files.
_Avoid_: Developer, implementer

**Evaluator**:
The independent end-of-run judge that grades the Workspace deliverables and verified test results against the Eval Rubric to approve or reject a Run.
_Avoid_: Reviewer, grader

## Artifacts & Signals

**Spec**:
The upfront requirements document defining what to build, shared with Tester (to write tests) and Coder (to implement).
_Avoid_: Planning doc, requirements file, brief

**Eval Rubric**:
Independent evaluation criteria defined upfront by Planner and approved by the user before coding starts, kept separate from the automated test suite so Evaluator checks true satisfaction rather than re-checking tests.
_Avoid_: Test cases, test plan, checklist

**Test Dispute**:
A structured block raised by Coder when a pre-written test appears defective or contradicts the Spec, returning control to Orchestrator to re-route to Tester or Planner.
_Avoid_: Test failure, override
