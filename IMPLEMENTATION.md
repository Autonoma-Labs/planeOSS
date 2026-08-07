# Autonoma SDK integration — implementation checklist

Tracks the Autonoma Environment Factory integration for Plane (Django API at
`apps/api`, React/Next web UI at `apps/web`).

Endpoint: `POST /api/autonoma` (served by `apps/api/plane/autonoma/`).
Recipe: `~/.autonoma/planeoss/recipe.json`.

## Infrastructure

- [x] Branch `autonoma-integration` cut from `origin/preview`
- [x] Local stack running (`docker compose -f docker-compose-local.yml up`)
- [x] Autonoma SDK installed (`autonoma-ai[django]` in `apps/api/requirements/base.txt`)
- [x] `/api/autonoma` endpoint wired through `create_django_handler`
- [x] HMAC verified against `AUTONOMA_SHARED_SECRET` from the environment (SDK does it)
- [x] Teardown scoped to the seeded Workspace + seeded Users
- [x] Auth callback returns a real Django session cookie + real login credentials
- [x] Maintenance note appended to `AGENTS.md`

## Factories (every entity the entity audit marks `independently_created: true`)

- [x] User
- [x] Workspace
- [x] WorkspaceMember
- [x] WorkspaceMemberInvite
- [x] WorkspaceTheme
- [x] WorkspaceUserLink
- [x] Project
- [x] ProjectMember
- [x] ProjectMemberInvite
- [x] State
- [x] Issue
- [x] IssueRelation
- [x] IssueLink
- [x] IssueAttachment
- [x] IssueComment
- [x] CommentReaction
- [x] IssueSubscriber
- [x] IssueReaction
- [x] Module
- [x] ModuleIssue
- [x] ModuleLink
- [x] Cycle
- [x] CycleIssue
- [x] Page
- [x] Intake
- [x] IssueView
- [x] UserFavorite
- [x] DraftIssue
- [x] Sticky
- [x] FileAsset
- [x] ExporterHistory

## Validation

- [x] `sdk discover` returns the factory schema
- [x] Every entity validated individually (up → inspect DB → down → inspect DB)
- [x] Full-recipe `sdk up` / `sdk down` pass
- [x] Wrong signature rejected
- [x] Auth payload carries real credentials (not a placeholder)
- [x] `sdk check --recipe recipe.json` prints `"ok": true`
- [x] `sdk up --repeat 3` (concurrent instances) passes

## Ship

- [x] Committed on `autonoma-integration`
- [x] Pushed with upstream set
- [x] Pull request opened against `preview`

## Notes / deviations

**Two factories fall back to an inlined insert because the app's own endpoint
cannot run.** Both were tried first, at runtime, and both fail with a traceback
that is reproducible on `preview` without any Autonoma code involved. The
factories try the real view on every call and only fall back on the actual
failure, so they start using the real path again the day either bug is fixed.

- `ProjectMemberInvite` — `ProjectInvitationsViewset.create`
  (`apps/api/plane/app/views/project/invite.py`) reads `.role` off a `QuerySet`:
  `AttributeError: 'SoftDeletionQuerySet' object has no attribute 'role'`.
  The factory copies the handler's own `ProjectMemberInvite(...)` construction,
  including the JWT invite token, and drops the invitation-email side effect.
- `Intake` — `IntakeViewSet` decorates `perform_create` (not the request
  handler) with `@allow_permission`, so the decorator is handed the serializer
  instead of the request: `AttributeError: 'IntakeSerializer' object has no
attribute 'user'`. The factory reproduces the `serializer.save(project_id=...)`
  the viewset intends.

**Entities the audit lists but the recipe does not seed directly.** Everything
the audit marks `independently_created: true` has a factory. The audit's
`independently_created: false` models are produced as side effects of those
factories (Profile, ProjectIdentifier, IssueSequence, IssueActivity,
IssueAssignee, ModuleMember, ProjectPage, ProjectUserProperty,
UserNotificationPreference, IssueDescriptionVersion, …) and were verified in the
database rather than seeded by hand — which is the point of creating through the
app's own code.

**Two entities were adjusted against the scenario for correctness, not
convenience.** `IssueSubscriber` subscribes the guest rather than the admin,
because `issue_activity` auto-subscribes actors and assignees and the unique
index would collide; the factory also returns the existing row if the background
task wins the race. The seeded `State` rows are "In Review" and "Blocked" rather
than the scenario's Backlog/Todo/…, because `ProjectViewSet.create` already
creates those five defaults and `states (name, project_id)` is unique.

**Per-run uniqueness.** Every unique constraint and partial unique index in the
schema was enumerated from the live database. Only three are not already scoped
by the per-run workspace: `users.email`, `users.username` and `workspaces.slug`.
The recipe tokenises the emails and the slug; `users.username` is a UUID the
sign-up path mints. Invite emails carry a token too, so the seeded data reads as
a distinct set of people per run. `sdk up --repeat 3` passes with all three
instances live at once.

**Local environment.** The stack runs from `docker-compose-local.yml`; the
Django API answers on `http://localhost:8000` and the endpoint is
`/api/autonoma`. The web UI (`apps/web`) builds cleanly
(`pnpm turbo run build --filter=web`) and its client bundle serves, but
`pnpm dev` and `pnpm start` both crash on this machine's Node v25.8.1
(`jsxDEV is not a function` in the React Router SSR entry; `pathToRegExp.compile
is not a function` in `serve`). CONTRIBUTING pins Node 20 LTS, so this is a
local toolchain mismatch rather than anything the integration touches.
