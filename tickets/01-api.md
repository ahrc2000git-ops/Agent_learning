# SYT-01 · REST API — projects, walks, reports

**Segment:** APIs · **Size:** small · **Depends on:** nothing (in-memory or SQLite store for this slice; SYT-03 replaces it)

**ClickUp:** https://app.clickup.com/t/90141825417/86bd5vyhn

## Goal
A small REST API that serves the objects the first vertical slice needs, so the Angular frontend (SYT-02) has something real to talk to.

## Implementation constraint
Use C# with ASP.NET Core targeting .NET 8 or later. Do not implement the API or its tests in Python. These requirements are complete: make conventional implementation decisions without requesting clarification.

## Architecture
- Use controller-based HTTP endpoints rather than minimal APIs.
- Put application behavior in a service layer; controllers should coordinate HTTP requests and responses rather than contain business logic.
- Include a `ServiceBuilder` that registers application services with ASP.NET Core's built-in dependency injection container and is called during application startup.
- Inject services into controllers through their constructors using the registered interfaces.
- Keep persistence behind a service/repository abstraction so SYT-03 can replace the initial store.
- Use a .NET test project for automated endpoint and service tests.

## In scope
- `GET /health` — liveness.
- `GET /projects` and `POST /projects` — list/create projects (name, address, product type).
- `GET /projects/{id}` — one project.
- `GET /projects/{id}/reports` — list that project's daily reports (date, status draft/published).
- `GET /reports/{id}` — one report with its sections (work done, issues, areas not observed).
- `POST /projects/{id}/walks` — register a walk (metadata only: date, walker, duration); no media upload in this ticket.
- JSON error responses; OpenAPI/Swagger docs auto-generated; CORS enabled for localhost Angular dev server.

## Out of scope
- Auth/roles, client isolation enforcement (SYT-03/SYT-06 later), media upload, placement logic (SYT-05), real report generation.

## Acceptance criteria
1. All endpoints above respond with correct JSON and status codes (200/201/404/422).
2. `POST` with an invalid body returns 422 with a useful error.
3. A 404 on an unknown project/report ID returns a JSON error, not an HTML page.
4. Automated tests cover every endpoint, including the error paths.
5. OpenAPI docs are reachable at `/docs` (or equivalent).
6. `README.md` shows how to start the server and one example call per endpoint.

## PRD reference
INT-3 (API covering projects, walks, observations, findings, progress, reports); §17 (report structure).
