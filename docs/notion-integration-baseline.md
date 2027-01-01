# StudyPilot 2027 — Notion integration baseline

## Current state
- The GitHub repository is `Ziadaliabdalsalm/studypilot-sync` (public), default branch `main`.
- GitHub write access was verified by committing `CONNECTION_CHECK.md`.
- The current website is hosted on Wix: `https://headless-hpecblssefw-developement2025-1410.wix-site-host.com`.
- Notion is the source of truth for study records. The Wix site is the student-facing interface.
- The ChatGPT Notion connection is available for assisted reads/writes in ChatGPT. It is not a credential that the Wix website can use. A separate Notion OAuth integration or a securely stored internal integration token is required for site-to-Notion requests.

## Existing Notion data sources
| Purpose | Data source |
|---|---|
| Daily tasks | `collection://4479065e-5219-81f2-a5a5-000b2de5e940` |
| Current backlog / lesson completion stages | `collection://4479065e-5219-8134-b233-000bff266144` |
| Monthly tests | `collection://4479065e-5219-8123-b666-000ba2b72371` |
| Test error log | `collection://4479065e-5219-81d3-bf01-000be77930ae` |
| Monthly proficiency tracking | `collection://4479065e-5219-8171-a842-000bc46edfea` |
| Courses and lectures | `collection://4489065e-5219-815c-854a-000b2816c3e1` |

## Integration rules
1. Notion remains canonical; do not create a second independent database of study records.
2. The backend is the only component allowed to call the Notion API. Never expose a Notion token in browser code, Wix page code, Git, or public environment variables.
3. The browser calls a backend API. The backend validates input, maps allowed fields to the existing Notion schema, then reads or writes Notion.
4. Start read-only. Enable writes only for explicitly supported actions after validation and authorization.
5. Use stable Notion page IDs as record identifiers. Do not match records by title alone.
6. Preserve Arabic property names and exact select/status options. Reject unknown enum values rather than silently changing them.
7. Do not infer or fabricate test scores, dates, study completion, or performance metrics.
8. Log request IDs and outcomes, but never log access tokens or sensitive student content.

## Proposed API contract
- `GET /api/health` — service status only; no secrets.
- `GET /api/dashboard` — aggregate counts and current study overview.
- `GET /api/tasks?date=YYYY-MM-DD` — daily task records.
- `PATCH /api/tasks/:pageId` — allowlisted updates to task status, actual minutes, and notes.
- `GET /api/lectures` — course and lecture records.
- `PATCH /api/lectures/:pageId` — allowlisted updates to purchase/watch status and notes.
- `GET /api/backlog` — backlog stage records.
- `PATCH /api/backlog/:pageId` — allowlisted completion-stage updates.
- `GET /api/tests`, `GET /api/errors`, `GET /api/proficiency` — read views initially.

All endpoints require server-side authentication and rate limiting before public deployment. Mutating endpoints must validate the authenticated student and page membership in the configured data source.

## Wix deployment decision
Before implementing live routes, choose one backend runtime:
- Wix Velo backend web modules (best fit if the Wix site will remain the app host), or
- a separately deployed server (for example, a serverless Node service) with Wix calling its HTTPS API.

Do not deploy a browser-only Notion integration. Do not put a Notion secret in this public repository.

## Next implementation steps
1. Confirm the Wix backend choice and inspect the current Wix site's page/app structure.
2. Create the Notion integration and grant access only to the six listed data sources.
3. Store the integration secret in the backend's secret manager.
4. Implement and test read-only dashboard, tasks, and lectures routes.
5. Add authenticated, allowlisted write routes and verify round-trip updates.
6. Connect the Wix UI to those routes and test error handling.

## Not yet implemented
No live API, OAuth callback, webhook, scheduled sync, or Wix-to-Notion data flow has been deployed by this repository baseline. The successful GitHub commit verifies repository write access only; it does not prove the website is connected to Notion.
