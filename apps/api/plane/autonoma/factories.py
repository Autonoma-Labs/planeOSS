# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Autonoma factories for every independently-created Plane entity.

Each factory drives the same view Plane serves to the product, so the rows
it seeds carry the identical defaults, derived columns, membership wiring
and activity trail a real user would produce.

Teardown is scoped to the two roots the data hangs off: the seeded
Workspace (everything project/issue/page shaped cascades from it, including
rows a test created that were never part of ``up``) and the seeded Users.
"""

# Python imports
from datetime import datetime
from typing import Any, Optional

# Django imports
from django.conf import settings

# Third party imports
import jwt
from pydantic import BaseModel, ConfigDict

# Module imports
from autonoma.factory import define_factory
from plane.app.views import (
    CommentReactionViewSet,
    CycleIssueViewSet,
    CycleViewSet,
    ExportIssuesEndpoint,
    IntakeViewSet,
    IssueAttachmentV2Endpoint,
    IssueCommentViewSet,
    IssueLinkViewSet,
    IssueReactionViewSet,
    IssueRelationViewSet,
    IssueSubscriberViewSet,
    IssueViewSet,
    IssueViewViewSet,
    ModuleIssueViewSet,
    ModuleLinkViewSet,
    ModuleViewSet,
    PageViewSet,
    ProjectInvitationsViewset,
    ProjectMemberViewSet,
    ProjectViewSet,
    StateViewSet,
    WorkspaceFavoriteEndpoint,
    WorkspaceFileAssetEndpoint,
    WorkspaceDraftIssueViewSet,
    WorkspaceInvitationsViewset,
    WorkspaceJoinEndpoint,
    WorkspaceStickyViewSet,
    WorkspaceThemeViewSet,
    WorkSpaceViewSet,
    QuickLinkViewSet,
)
from plane.authentication.provider.credentials.email import EmailProvider
from plane.authentication.utils.user_auth_workflow import post_user_auth_workflow
from plane.db.models import (
    CycleIssue,
    ExporterHistory,
    Intake,
    IssueSubscriber,
    ModuleIssue,
    Profile,
    ProjectMember,
    ProjectMemberInvite,
    Session,
    User,
    Workspace,
    WorkspaceMember,
    WorkspaceMemberInvite,
)

from .runner import (
    FactoryError,
    actor_or_owner,
    call_view,
    expect,
    in_worker_thread,
    project_context,
    record,
    seed_request,
    workspace_for,
)


def _factory(create, input_model, teardown=None):
    """Register a factory, hopping its ORM work off the SDK's event loop."""
    return define_factory(
        create=in_worker_thread(create),
        input_model=input_model,
        teardown=in_worker_thread(teardown),
    )


# Strong enough for the zxcvbn check Plane runs on sign-up, and stable so the
# auth callback can hand the test runner working login credentials.
DEFAULT_PASSWORD = "Autonoma-Seed-Pass-42"


# ---------------------------------------------------------------------------
# Input models
# ---------------------------------------------------------------------------


class _Input(BaseModel):
    model_config = ConfigDict(extra="ignore")


class UserInput(_Input):
    email: str
    password: str = DEFAULT_PASSWORD
    first_name: str = ""
    last_name: str = ""
    display_name: Optional[str] = None
    is_onboarded: bool = True


class WorkspaceInput(_Input):
    name: str
    slug: str
    owner_id: str
    organization_size: str = "10-50"


class WorkspaceMemberInput(_Input):
    workspace_id: str
    member_id: str
    role: int = 15
    invited_by_id: Optional[str] = None


class WorkspaceMemberInviteInput(_Input):
    workspace_id: str
    email: str
    role: int = 15
    invited_by_id: Optional[str] = None


class WorkspaceThemeInput(_Input):
    workspace_id: str
    name: str
    actor_id: Optional[str] = None
    colors: dict[str, Any] = {}


class WorkspaceUserLinkInput(_Input):
    workspace_id: str
    title: str
    url: str
    owner_id: Optional[str] = None


class ProjectInput(_Input):
    workspace_id: str
    name: str
    identifier: str
    description: str = ""
    network: int = 2
    created_by_id: Optional[str] = None


class ProjectMemberInput(_Input):
    project_id: str
    member_id: str
    role: int = 15
    actor_id: Optional[str] = None


class ProjectMemberInviteInput(_Input):
    project_id: str
    email: str
    role: int = 15
    actor_id: Optional[str] = None


class StateInput(_Input):
    project_id: str
    name: str
    color: str = "#3f76ff"
    group: str = "unstarted"
    description: str = ""
    default: bool = False
    actor_id: Optional[str] = None


class IssueInput(_Input):
    project_id: str
    name: str
    description_html: str = "<p></p>"
    priority: str = "none"
    state_id: Optional[str] = None
    parent_id: Optional[str] = None
    start_date: Optional[str] = None
    target_date: Optional[str] = None
    assignee_ids: list[str] = []
    label_ids: list[str] = []
    actor_id: Optional[str] = None


class IssueRelationInput(_Input):
    project_id: str
    issue_id: str
    related_issue_id: str
    relation_type: str = "relates_to"
    actor_id: Optional[str] = None


class IssueLinkInput(_Input):
    project_id: str
    issue_id: str
    title: str
    url: str
    actor_id: Optional[str] = None


class IssueAttachmentInput(_Input):
    project_id: str
    issue_id: str
    name: str
    type: str = "image/png"
    size: int = 24576
    actor_id: Optional[str] = None


class IssueCommentInput(_Input):
    project_id: str
    issue_id: str
    comment_html: str
    actor_id: Optional[str] = None


class CommentReactionInput(_Input):
    project_id: str
    comment_id: str
    reaction: str = "128077"
    actor_id: Optional[str] = None


class IssueReactionInput(_Input):
    project_id: str
    issue_id: str
    reaction: str = "128640"
    actor_id: Optional[str] = None


class IssueSubscriberInput(_Input):
    project_id: str
    issue_id: str
    subscriber_id: str
    actor_id: Optional[str] = None


class ModuleInput(_Input):
    project_id: str
    name: str
    description: str = ""
    status: str = "planned"
    start_date: Optional[str] = None
    target_date: Optional[str] = None
    lead_id: Optional[str] = None
    member_ids: list[str] = []
    actor_id: Optional[str] = None


class ModuleIssueInput(_Input):
    project_id: str
    module_id: str
    issue_id: str
    actor_id: Optional[str] = None


class ModuleLinkInput(_Input):
    project_id: str
    module_id: str
    title: str
    url: str
    actor_id: Optional[str] = None


class CycleInput(_Input):
    project_id: str
    name: str
    description: str = ""
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    actor_id: Optional[str] = None


class CycleIssueInput(_Input):
    project_id: str
    cycle_id: str
    issue_id: str
    actor_id: Optional[str] = None


class PageInput(_Input):
    project_id: str
    name: str
    description_html: str = "<p></p>"
    access: int = 0
    actor_id: Optional[str] = None


class IntakeInput(_Input):
    project_id: str
    name: str
    description: str = ""
    is_default: bool = False
    actor_id: Optional[str] = None


class IssueViewInput(_Input):
    project_id: str
    name: str
    description: str = ""
    access: int = 1
    filters: dict[str, Any] = {}
    actor_id: Optional[str] = None


class UserFavoriteInput(_Input):
    workspace_id: str
    entity_type: str
    entity_identifier: str
    project_id: Optional[str] = None
    user_id: Optional[str] = None


class DraftIssueInput(_Input):
    workspace_id: str
    name: str
    project_id: Optional[str] = None
    description_html: str = "<p></p>"
    priority: str = "none"
    actor_id: Optional[str] = None


class StickyInput(_Input):
    workspace_id: str
    name: str
    description_html: str = "<p></p>"
    color: str = "#eb5757"
    owner_id: Optional[str] = None


class FileAssetInput(_Input):
    workspace_id: str
    name: str
    type: str = "image/png"
    size: int = 20480
    entity_type: str = "USER_AVATAR"
    entity_identifier: Optional[str] = None
    actor_id: Optional[str] = None


class ExporterHistoryInput(_Input):
    workspace_id: str
    provider: str = "csv"
    project_id: Optional[str] = None
    actor_id: Optional[str] = None


# ---------------------------------------------------------------------------
# User
# ---------------------------------------------------------------------------


def create_user(data: UserInput, ctx) -> dict[str, Any]:
    """Sign the user up exactly the way the email/password provider does.

    ``EmailProvider.authenticate`` -> ``Adapter.complete_login_or_signup``
    hashes the password, mints the username, creates the Profile and fires
    the UserNotificationPreference signal.
    """
    email = data.email.strip().lower()
    request = seed_request("/auth/sign-up/")
    provider = EmailProvider(
        request=request,
        key=email,
        code=data.password,
        is_signup=True,
        callback=post_user_auth_workflow,
    )
    user = provider.authenticate()

    # What the onboarding screens write once the account exists.
    user.first_name = data.first_name
    user.last_name = data.last_name
    user.display_name = data.display_name or (f"{data.first_name} {data.last_name}".strip() or email.split("@")[0])
    user.is_email_verified = True
    user.save()

    if data.is_onboarded:
        profile = Profile.objects.get(user=user)
        profile.is_onboarded = True
        profile.onboarding_step = {
            "workspace_join": True,
            "profile_complete": True,
            "workspace_create": True,
            "workspace_invite": True,
        }
        profile.save()

    return record(
        user.id,
        email=user.email,
        password=data.password,
        username=user.username,
        display_name=user.display_name,
    )


def teardown_user(rec: dict[str, Any], ctx) -> None:
    # `sessions.user_id` is a plain char column, not a foreign key, so the
    # session the auth callback minted has to go explicitly.
    Session.objects.filter(user_id=str(rec["id"])).delete()
    # Hard delete: users.email / users.username are globally unique with no
    # soft-delete escape, so a tombstone row would block the next seed.
    User.objects.filter(pk=rec["id"]).delete()


# ---------------------------------------------------------------------------
# Workspace
# ---------------------------------------------------------------------------


def create_workspace(data: WorkspaceInput, ctx) -> dict[str, Any]:
    owner = User.objects.get(pk=data.owner_id)
    response = call_view(
        WorkSpaceViewSet.as_view({"post": "create"}),
        user=owner,
        path="/api/workspaces/",
        data={
            "name": data.name,
            "slug": data.slug,
            "organization_size": data.organization_size,
        },
    )
    payload = expect(response, action="create Workspace")
    workspace = Workspace.objects.get(pk=payload["id"])

    # Onboarding lands the creator inside the workspace it just made.
    Profile.objects.filter(user=owner).update(last_workspace_id=workspace.id)

    return record(
        workspace.id,
        workspace_id=str(workspace.id),
        slug=workspace.slug,
        name=workspace.name,
        owner_id=str(owner.id),
    )


def teardown_workspace(rec: dict[str, Any], ctx) -> None:
    # Hard delete so the cascade actually removes the subtree - projects,
    # issues, cycles, modules, pages, members, assets and anything a test
    # created under the workspace after `up` finished.
    workspace = Workspace.all_objects.filter(pk=rec["id"]).first()
    if workspace is not None:
        workspace.delete(soft=False)

    # workspace_seed provisions a bot service account per workspace; it lives
    # in `users` so the cascade above cannot reach it.
    User.objects.filter(is_bot=True, email=f"bot_user_{rec['id']}@localhost").delete()


# ---------------------------------------------------------------------------
# Workspace membership
# ---------------------------------------------------------------------------


def create_workspace_member(data: WorkspaceMemberInput, ctx) -> dict[str, Any]:
    """Invite the user and accept the invite - the product's join flow."""
    workspace = workspace_for(data.workspace_id)
    member = User.objects.get(pk=data.member_id)
    inviter = actor_or_owner(workspace, data.invited_by_id)

    invite = _invite_to_workspace(workspace, member.email, data.role, inviter)

    response = call_view(
        WorkspaceJoinEndpoint.as_view(),
        user=member,
        path=f"/api/workspaces/{workspace.slug}/invitations/{invite.id}/join/",
        data={"token": invite.token, "accepted": True},
        slug=workspace.slug,
        pk=str(invite.id),
    )
    expect(response, action="accept WorkspaceMemberInvite")

    workspace_member = WorkspaceMember.objects.get(workspace=workspace, member=member)
    # The join endpoint writes last_workspace_id onto the User, but the column
    # lives on Profile - so the member would land on an empty workspace picker.
    Profile.objects.filter(user=member).update(last_workspace_id=workspace.id)

    return record(
        workspace_member.id,
        workspace_id=str(workspace.id),
        member_id=str(member.id),
        role=workspace_member.role,
    )


def create_workspace_member_invite(data: WorkspaceMemberInviteInput, ctx) -> dict[str, Any]:
    workspace = workspace_for(data.workspace_id)
    inviter = actor_or_owner(workspace, data.invited_by_id)
    invite = _invite_to_workspace(workspace, data.email, data.role, inviter)
    return record(
        invite.id,
        workspace_id=str(workspace.id),
        email=invite.email,
        role=invite.role,
    )


def _invite_to_workspace(workspace: Workspace, email: str, role: int, inviter: User) -> WorkspaceMemberInvite:
    email = email.strip().lower()
    response = call_view(
        WorkspaceInvitationsViewset.as_view({"post": "create"}),
        user=inviter,
        path=f"/api/workspaces/{workspace.slug}/invitations/",
        data={"emails": [{"email": email, "role": role}]},
        slug=workspace.slug,
    )
    expect(response, action="create WorkspaceMemberInvite")
    # The viewset answers with a message, not the rows it bulk-created.
    return WorkspaceMemberInvite.objects.get(workspace=workspace, email=email)


def create_workspace_theme(data: WorkspaceThemeInput, ctx) -> dict[str, Any]:
    workspace = workspace_for(data.workspace_id)
    actor = actor_or_owner(workspace, data.actor_id)
    response = call_view(
        WorkspaceThemeViewSet.as_view({"post": "create"}),
        user=actor,
        path=f"/api/workspaces/{workspace.slug}/workspace-themes/",
        data={"name": data.name, "colors": data.colors},
        slug=workspace.slug,
    )
    payload = expect(response, action="create WorkspaceTheme")
    return record(payload["id"], workspace_id=str(workspace.id), name=data.name)


def create_workspace_user_link(data: WorkspaceUserLinkInput, ctx) -> dict[str, Any]:
    workspace = workspace_for(data.workspace_id)
    owner = actor_or_owner(workspace, data.owner_id)
    response = call_view(
        QuickLinkViewSet.as_view({"post": "create"}),
        user=owner,
        path=f"/api/workspaces/{workspace.slug}/quick-links/",
        data={"title": data.title, "url": data.url},
        slug=workspace.slug,
    )
    payload = expect(response, action="create WorkspaceUserLink")
    return record(payload["id"], workspace_id=str(workspace.id), title=data.title)


# ---------------------------------------------------------------------------
# Project
# ---------------------------------------------------------------------------


def create_project(data: ProjectInput, ctx) -> dict[str, Any]:
    """ProjectViewSet.create also wires the admin ProjectMember, the default
    States and the ProjectIdentifier row."""
    workspace = workspace_for(data.workspace_id)
    creator = actor_or_owner(workspace, data.created_by_id)
    response = call_view(
        ProjectViewSet.as_view({"post": "create"}),
        user=creator,
        path=f"/api/workspaces/{workspace.slug}/projects/",
        data={
            "name": data.name,
            "identifier": data.identifier,
            "description": data.description,
            "network": data.network,
        },
        slug=workspace.slug,
    )
    payload = expect(response, action="create Project")
    return record(
        payload["id"],
        workspace_id=str(workspace.id),
        name=data.name,
        identifier=data.identifier,
    )


def create_project_member(data: ProjectMemberInput, ctx) -> dict[str, Any]:
    project, slug = project_context(data.project_id)
    actor = actor_or_owner(project.workspace, data.actor_id)
    response = call_view(
        ProjectMemberViewSet.as_view({"post": "create"}),
        user=actor,
        path=f"/api/workspaces/{slug}/projects/{project.id}/members/",
        data={"members": [{"member_id": str(data.member_id), "role": data.role}]},
        slug=slug,
        project_id=str(project.id),
    )
    expect(response, action="create ProjectMember")
    project_member = ProjectMember.objects.get(project=project, member_id=data.member_id)
    return record(
        project_member.id,
        workspace_id=str(project.workspace_id),
        project_id=str(project.id),
        member_id=str(data.member_id),
        role=project_member.role,
    )


def create_project_member_invite(data: ProjectMemberInviteInput, ctx) -> dict[str, Any]:
    project, slug = project_context(data.project_id)
    actor = actor_or_owner(project.workspace, data.actor_id)
    email = data.email.strip().lower()

    try:
        response = call_view(
            ProjectInvitationsViewset.as_view({"post": "create"}),
            user=actor,
            path=f"/api/workspaces/{slug}/projects/{project.id}/invitations/",
            data={"emails": [{"email": email, "role": data.role}]},
            slug=slug,
            project_id=str(project.id),
        )
        expect(response, action="create ProjectMemberInvite")
    except Exception:
        # ProjectInvitationsViewset.create reads `.role` off a QuerySet
        # (plane/app/views/project/invite.py), so the endpoint cannot run.
        # Fall back to the insert that handler performs, minus its request /
        # invitation-email side effects.
        ProjectMemberInvite.objects.create(
            email=email,
            project_id=project.id,
            workspace_id=project.workspace_id,
            token=jwt.encode(
                {"email": email, "timestamp": datetime.now().timestamp()},
                settings.SECRET_KEY,
                algorithm="HS256",
            ),
            role=data.role,
            created_by=actor,
        )

    invite = ProjectMemberInvite.objects.filter(project=project, email=email).order_by("-created_at").first()
    if invite is None:
        raise FactoryError(f"ProjectMemberInvite for {email} was not created")
    return record(
        invite.id,
        workspace_id=str(project.workspace_id),
        project_id=str(project.id),
        email=invite.email,
        role=invite.role,
    )


def create_state(data: StateInput, ctx) -> dict[str, Any]:
    project, slug = project_context(data.project_id)
    actor = actor_or_owner(project.workspace, data.actor_id)
    response = call_view(
        StateViewSet.as_view({"post": "create"}),
        user=actor,
        path=f"/api/workspaces/{slug}/projects/{project.id}/states/",
        data={
            "name": data.name,
            "color": data.color,
            "group": data.group,
            "description": data.description,
            "default": data.default,
        },
        slug=slug,
        project_id=str(project.id),
    )
    payload = expect(response, action="create State")
    return record(payload["id"], workspace_id=str(project.workspace_id), project_id=str(project.id), name=data.name)


# ---------------------------------------------------------------------------
# Work items
# ---------------------------------------------------------------------------


def create_issue(data: IssueInput, ctx) -> dict[str, Any]:
    project, slug = project_context(data.project_id)
    actor = actor_or_owner(project.workspace, data.actor_id)
    payload_data: dict[str, Any] = {
        "name": data.name,
        "description_html": data.description_html,
        "priority": data.priority,
    }
    if data.state_id:
        payload_data["state_id"] = str(data.state_id)
    if data.parent_id:
        payload_data["parent_id"] = str(data.parent_id)
    if data.start_date:
        payload_data["start_date"] = data.start_date
    if data.target_date:
        payload_data["target_date"] = data.target_date
    if data.assignee_ids:
        payload_data["assignee_ids"] = [str(a) for a in data.assignee_ids]
    if data.label_ids:
        payload_data["label_ids"] = [str(label) for label in data.label_ids]

    response = call_view(
        IssueViewSet.as_view({"post": "create"}),
        user=actor,
        path=f"/api/workspaces/{slug}/projects/{project.id}/issues/",
        data=payload_data,
        slug=slug,
        project_id=str(project.id),
    )
    payload = expect(response, action="create Issue")
    return record(
        payload["id"],
        workspace_id=str(project.workspace_id),
        project_id=str(project.id),
        name=data.name,
        sequence_id=payload.get("sequence_id"),
    )


def create_issue_relation(data: IssueRelationInput, ctx) -> dict[str, Any]:
    project, slug = project_context(data.project_id)
    actor = actor_or_owner(project.workspace, data.actor_id)
    response = call_view(
        IssueRelationViewSet.as_view({"post": "create"}),
        user=actor,
        path=f"/api/workspaces/{slug}/projects/{project.id}/issues/{data.issue_id}/issue-relation/",
        data={"relation_type": data.relation_type, "issues": [str(data.related_issue_id)]},
        slug=slug,
        project_id=str(project.id),
        issue_id=str(data.issue_id),
    )
    payload = expect(response, action="create IssueRelation")
    if not payload:
        raise FactoryError(f"IssueRelation {data.relation_type} produced no rows")
    return record(
        payload[0]["id"],
        workspace_id=str(project.workspace_id),
        project_id=str(project.id),
        relation_type=data.relation_type,
    )


def create_issue_link(data: IssueLinkInput, ctx) -> dict[str, Any]:
    project, slug = project_context(data.project_id)
    actor = actor_or_owner(project.workspace, data.actor_id)
    response = call_view(
        IssueLinkViewSet.as_view({"post": "create"}),
        user=actor,
        path=f"/api/workspaces/{slug}/projects/{project.id}/issues/{data.issue_id}/issue-links/",
        data={"title": data.title, "url": data.url},
        slug=slug,
        project_id=str(project.id),
        issue_id=str(data.issue_id),
    )
    payload = expect(response, action="create IssueLink")
    return record(payload["id"], workspace_id=str(project.workspace_id), project_id=str(project.id), url=data.url)


def create_issue_attachment(data: IssueAttachmentInput, ctx) -> dict[str, Any]:
    project, slug = project_context(data.project_id)
    actor = actor_or_owner(project.workspace, data.actor_id)
    response = call_view(
        IssueAttachmentV2Endpoint.as_view(),
        user=actor,
        path=f"/api/assets/v2/workspaces/{slug}/projects/{project.id}/issues/{data.issue_id}/attachments/",
        data={"name": data.name, "type": data.type, "size": data.size},
        slug=slug,
        project_id=str(project.id),
        issue_id=str(data.issue_id),
    )
    payload = expect(response, action="create IssueAttachment")
    return record(
        payload["asset_id"],
        workspace_id=str(project.workspace_id),
        project_id=str(project.id),
        name=data.name,
    )


def create_issue_comment(data: IssueCommentInput, ctx) -> dict[str, Any]:
    project, slug = project_context(data.project_id)
    actor = actor_or_owner(project.workspace, data.actor_id)
    response = call_view(
        IssueCommentViewSet.as_view({"post": "create"}),
        user=actor,
        path=f"/api/workspaces/{slug}/projects/{project.id}/issues/{data.issue_id}/comments/",
        data={"comment_html": data.comment_html},
        slug=slug,
        project_id=str(project.id),
        issue_id=str(data.issue_id),
    )
    payload = expect(response, action="create IssueComment")
    return record(payload["id"], workspace_id=str(project.workspace_id), project_id=str(project.id))


def create_comment_reaction(data: CommentReactionInput, ctx) -> dict[str, Any]:
    project, slug = project_context(data.project_id)
    actor = actor_or_owner(project.workspace, data.actor_id)
    response = call_view(
        CommentReactionViewSet.as_view({"post": "create"}),
        user=actor,
        path=f"/api/workspaces/{slug}/projects/{project.id}/comments/{data.comment_id}/reactions/",
        data={"reaction": data.reaction},
        slug=slug,
        project_id=str(project.id),
        comment_id=str(data.comment_id),
    )
    payload = expect(response, action="create CommentReaction")
    return record(payload["id"], workspace_id=str(project.workspace_id), project_id=str(project.id))


def create_issue_reaction(data: IssueReactionInput, ctx) -> dict[str, Any]:
    project, slug = project_context(data.project_id)
    actor = actor_or_owner(project.workspace, data.actor_id)
    response = call_view(
        IssueReactionViewSet.as_view({"post": "create"}),
        user=actor,
        path=f"/api/workspaces/{slug}/projects/{project.id}/issues/{data.issue_id}/reactions/",
        data={"reaction": data.reaction},
        slug=slug,
        project_id=str(project.id),
        issue_id=str(data.issue_id),
    )
    payload = expect(response, action="create IssueReaction")
    return record(payload["id"], workspace_id=str(project.workspace_id), project_id=str(project.id))


def create_issue_subscriber(data: IssueSubscriberInput, ctx) -> dict[str, Any]:
    project, slug = project_context(data.project_id)
    actor = actor_or_owner(project.workspace, data.actor_id)

    # The issue_activity notification task subscribes actors and assignees on
    # its own, so the row may already exist. The product's own `subscribe`
    # action makes the same existence check before inserting.
    existing = IssueSubscriber.objects.filter(issue_id=data.issue_id, subscriber_id=data.subscriber_id).first()
    if existing is not None:
        return record(existing.id, workspace_id=str(project.workspace_id), project_id=str(project.id))

    response = call_view(
        IssueSubscriberViewSet.as_view({"post": "create"}),
        user=actor,
        path=f"/api/workspaces/{slug}/projects/{project.id}/issues/{data.issue_id}/issue-subscribers/",
        data={"subscriber": str(data.subscriber_id)},
        slug=slug,
        project_id=str(project.id),
        issue_id=str(data.issue_id),
    )
    payload = expect(response, action="create IssueSubscriber")
    return record(payload["id"], workspace_id=str(project.workspace_id), project_id=str(project.id))


# ---------------------------------------------------------------------------
# Planning
# ---------------------------------------------------------------------------


def create_module(data: ModuleInput, ctx) -> dict[str, Any]:
    project, slug = project_context(data.project_id)
    actor = actor_or_owner(project.workspace, data.actor_id)
    payload_data: dict[str, Any] = {
        "name": data.name,
        "description": data.description,
        "status": data.status,
    }
    if data.start_date:
        payload_data["start_date"] = data.start_date
    if data.target_date:
        payload_data["target_date"] = data.target_date
    if data.lead_id:
        payload_data["lead_id"] = str(data.lead_id)
    if data.member_ids:
        payload_data["member_ids"] = [str(m) for m in data.member_ids]

    response = call_view(
        ModuleViewSet.as_view({"post": "create"}),
        user=actor,
        path=f"/api/workspaces/{slug}/projects/{project.id}/modules/",
        data=payload_data,
        slug=slug,
        project_id=str(project.id),
    )
    payload = expect(response, action="create Module")
    return record(payload["id"], workspace_id=str(project.workspace_id), project_id=str(project.id), name=data.name)


def create_module_issue(data: ModuleIssueInput, ctx) -> dict[str, Any]:
    project, slug = project_context(data.project_id)
    actor = actor_or_owner(project.workspace, data.actor_id)
    response = call_view(
        ModuleIssueViewSet.as_view({"post": "create_module_issues"}),
        user=actor,
        path=f"/api/workspaces/{slug}/projects/{project.id}/modules/{data.module_id}/issues/",
        data={"issues": [str(data.issue_id)]},
        slug=slug,
        project_id=str(project.id),
        module_id=str(data.module_id),
    )
    expect(response, action="create ModuleIssue")
    module_issue = ModuleIssue.objects.get(module_id=data.module_id, issue_id=data.issue_id)
    return record(
        module_issue.id,
        workspace_id=str(project.workspace_id),
        project_id=str(project.id),
    )


def create_module_link(data: ModuleLinkInput, ctx) -> dict[str, Any]:
    project, slug = project_context(data.project_id)
    actor = actor_or_owner(project.workspace, data.actor_id)
    response = call_view(
        ModuleLinkViewSet.as_view({"post": "create"}),
        user=actor,
        path=f"/api/workspaces/{slug}/projects/{project.id}/modules/{data.module_id}/module-links/",
        data={"title": data.title, "url": data.url},
        slug=slug,
        project_id=str(project.id),
        module_id=str(data.module_id),
    )
    payload = expect(response, action="create ModuleLink")
    return record(payload["id"], workspace_id=str(project.workspace_id), project_id=str(project.id))


def create_cycle(data: CycleInput, ctx) -> dict[str, Any]:
    project, slug = project_context(data.project_id)
    actor = actor_or_owner(project.workspace, data.actor_id)
    response = call_view(
        CycleViewSet.as_view({"post": "create"}),
        user=actor,
        path=f"/api/workspaces/{slug}/projects/{project.id}/cycles/",
        data={
            "name": data.name,
            "description": data.description,
            "start_date": data.start_date,
            "end_date": data.end_date,
        },
        slug=slug,
        project_id=str(project.id),
    )
    payload = expect(response, action="create Cycle")
    return record(payload["id"], workspace_id=str(project.workspace_id), project_id=str(project.id), name=data.name)


def create_cycle_issue(data: CycleIssueInput, ctx) -> dict[str, Any]:
    project, slug = project_context(data.project_id)
    actor = actor_or_owner(project.workspace, data.actor_id)
    response = call_view(
        CycleIssueViewSet.as_view({"post": "create"}),
        user=actor,
        path=f"/api/workspaces/{slug}/projects/{project.id}/cycles/{data.cycle_id}/cycle-issues/",
        data={"issues": [str(data.issue_id)]},
        slug=slug,
        project_id=str(project.id),
        cycle_id=str(data.cycle_id),
    )
    expect(response, action="create CycleIssue")
    cycle_issue = CycleIssue.objects.get(cycle_id=data.cycle_id, issue_id=data.issue_id)
    return record(cycle_issue.id, workspace_id=str(project.workspace_id), project_id=str(project.id))


# ---------------------------------------------------------------------------
# Pages, intake, views, favorites, drafts, stickies, assets, exports
# ---------------------------------------------------------------------------


def create_page(data: PageInput, ctx) -> dict[str, Any]:
    project, slug = project_context(data.project_id)
    actor = actor_or_owner(project.workspace, data.actor_id)
    response = call_view(
        PageViewSet.as_view({"post": "create"}),
        user=actor,
        path=f"/api/workspaces/{slug}/projects/{project.id}/pages/",
        data={
            "name": data.name,
            "access": data.access,
            "description_html": data.description_html,
        },
        slug=slug,
        project_id=str(project.id),
    )
    payload = expect(response, action="create Page")
    return record(payload["id"], workspace_id=str(project.workspace_id), project_id=str(project.id), name=data.name)


def create_intake(data: IntakeInput, ctx) -> dict[str, Any]:
    project, slug = project_context(data.project_id)
    actor = actor_or_owner(project.workspace, data.actor_id)

    try:
        response = call_view(
            IntakeViewSet.as_view({"post": "create"}),
            user=actor,
            path=f"/api/workspaces/{slug}/projects/{project.id}/intakes/",
            data={
                "name": data.name,
                "description": data.description,
                "is_default": data.is_default,
            },
            slug=slug,
            project_id=str(project.id),
        )
        payload = expect(response, action="create Intake")
        intake_id = payload["id"]
    except Exception:
        # IntakeViewSet decorates perform_create (not the request handler) with
        # @allow_permission, so the decorator never receives the URL kwargs it
        # reads and the endpoint 400s. Reproduce the save the viewset performs.
        intake = Intake.objects.create(
            name=data.name,
            description=data.description,
            is_default=data.is_default,
            project_id=project.id,
            workspace_id=project.workspace_id,
            created_by=actor,
        )
        intake_id = intake.id

    return record(intake_id, workspace_id=str(project.workspace_id), project_id=str(project.id), name=data.name)


def create_issue_view(data: IssueViewInput, ctx) -> dict[str, Any]:
    project, slug = project_context(data.project_id)
    actor = actor_or_owner(project.workspace, data.actor_id)
    response = call_view(
        IssueViewViewSet.as_view({"post": "create"}),
        user=actor,
        path=f"/api/workspaces/{slug}/projects/{project.id}/views/",
        data={
            "name": data.name,
            "description": data.description,
            "access": data.access,
            "filters": data.filters,
        },
        slug=slug,
        project_id=str(project.id),
    )
    payload = expect(response, action="create IssueView")
    return record(payload["id"], workspace_id=str(project.workspace_id), project_id=str(project.id), name=data.name)


def create_user_favorite(data: UserFavoriteInput, ctx) -> dict[str, Any]:
    workspace = workspace_for(data.workspace_id)
    user = actor_or_owner(workspace, data.user_id)
    payload_data: dict[str, Any] = {
        "entity_type": data.entity_type,
        "entity_identifier": str(data.entity_identifier),
    }
    if data.project_id:
        payload_data["project_id"] = str(data.project_id)
    response = call_view(
        WorkspaceFavoriteEndpoint.as_view(),
        user=user,
        path=f"/api/workspaces/{workspace.slug}/user-favorites/",
        data=payload_data,
        slug=workspace.slug,
    )
    payload = expect(response, action="create UserFavorite")
    return record(payload["id"], workspace_id=str(workspace.id), entity_type=data.entity_type)


def create_draft_issue(data: DraftIssueInput, ctx) -> dict[str, Any]:
    workspace = workspace_for(data.workspace_id)
    actor = actor_or_owner(workspace, data.actor_id)
    payload_data: dict[str, Any] = {
        "name": data.name,
        "description_html": data.description_html,
        "priority": data.priority,
    }
    if data.project_id:
        payload_data["project_id"] = str(data.project_id)
    response = call_view(
        WorkspaceDraftIssueViewSet.as_view({"post": "create"}),
        user=actor,
        path=f"/api/workspaces/{workspace.slug}/draft-issues/",
        data=payload_data,
        slug=workspace.slug,
    )
    payload = expect(response, action="create DraftIssue")
    return record(payload["id"], workspace_id=str(workspace.id), name=data.name)


def create_sticky(data: StickyInput, ctx) -> dict[str, Any]:
    workspace = workspace_for(data.workspace_id)
    owner = actor_or_owner(workspace, data.owner_id)
    response = call_view(
        WorkspaceStickyViewSet.as_view({"post": "create"}),
        user=owner,
        path=f"/api/workspaces/{workspace.slug}/stickies/",
        data={
            "name": data.name,
            "description_html": data.description_html,
            "color": data.color,
        },
        slug=workspace.slug,
    )
    payload = expect(response, action="create Sticky")
    return record(payload["id"], workspace_id=str(workspace.id), name=data.name)


def create_file_asset(data: FileAssetInput, ctx) -> dict[str, Any]:
    workspace = workspace_for(data.workspace_id)
    actor = actor_or_owner(workspace, data.actor_id)
    # The endpoint defaults a missing entity_identifier to False and feeds it
    # straight into a uuid column, so always send the owner of the asset.
    entity_identifier = data.entity_identifier or (
        str(workspace.id) if data.entity_type == "WORKSPACE_LOGO" else str(actor.id)
    )
    payload_data: dict[str, Any] = {
        "name": data.name,
        "type": data.type,
        "size": data.size,
        "entity_type": data.entity_type,
        "entity_identifier": str(entity_identifier),
    }
    response = call_view(
        WorkspaceFileAssetEndpoint.as_view(),
        user=actor,
        path=f"/api/assets/v2/workspaces/{workspace.slug}/",
        data=payload_data,
        slug=workspace.slug,
    )
    payload = expect(response, action="create FileAsset")
    return record(payload["asset_id"], workspace_id=str(workspace.id), name=data.name)


def create_exporter_history(data: ExporterHistoryInput, ctx) -> dict[str, Any]:
    workspace = workspace_for(data.workspace_id)
    actor = actor_or_owner(workspace, data.actor_id)
    payload_data: dict[str, Any] = {"provider": data.provider}
    if data.project_id:
        payload_data["project"] = [str(data.project_id)]
    response = call_view(
        ExportIssuesEndpoint.as_view(),
        user=actor,
        path=f"/api/workspaces/{workspace.slug}/export-issues/",
        data=payload_data,
        slug=workspace.slug,
    )
    expect(response, action="create ExporterHistory")
    # The endpoint answers with a status message; read back the row it made.
    exporter = ExporterHistory.objects.filter(workspace=workspace, initiated_by=actor).order_by("-created_at").first()
    if exporter is None:
        raise FactoryError("ExporterHistory row was not created")
    return record(exporter.id, workspace_id=str(workspace.id), provider=exporter.provider)


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

FACTORIES = {
    "User": _factory(create=create_user, input_model=UserInput, teardown=teardown_user),
    "Workspace": _factory(create=create_workspace, input_model=WorkspaceInput, teardown=teardown_workspace),
    # Everything below hangs off the Workspace and is removed by its cascade.
    "WorkspaceMember": _factory(create=create_workspace_member, input_model=WorkspaceMemberInput),
    "WorkspaceMemberInvite": _factory(create=create_workspace_member_invite, input_model=WorkspaceMemberInviteInput),
    "WorkspaceTheme": _factory(create=create_workspace_theme, input_model=WorkspaceThemeInput),
    "WorkspaceUserLink": _factory(create=create_workspace_user_link, input_model=WorkspaceUserLinkInput),
    "Project": _factory(create=create_project, input_model=ProjectInput),
    "ProjectMember": _factory(create=create_project_member, input_model=ProjectMemberInput),
    "ProjectMemberInvite": _factory(create=create_project_member_invite, input_model=ProjectMemberInviteInput),
    "State": _factory(create=create_state, input_model=StateInput),
    "Issue": _factory(create=create_issue, input_model=IssueInput),
    "IssueRelation": _factory(create=create_issue_relation, input_model=IssueRelationInput),
    "IssueLink": _factory(create=create_issue_link, input_model=IssueLinkInput),
    "IssueAttachment": _factory(create=create_issue_attachment, input_model=IssueAttachmentInput),
    "IssueComment": _factory(create=create_issue_comment, input_model=IssueCommentInput),
    "CommentReaction": _factory(create=create_comment_reaction, input_model=CommentReactionInput),
    "IssueReaction": _factory(create=create_issue_reaction, input_model=IssueReactionInput),
    "IssueSubscriber": _factory(create=create_issue_subscriber, input_model=IssueSubscriberInput),
    "Module": _factory(create=create_module, input_model=ModuleInput),
    "ModuleIssue": _factory(create=create_module_issue, input_model=ModuleIssueInput),
    "ModuleLink": _factory(create=create_module_link, input_model=ModuleLinkInput),
    "Cycle": _factory(create=create_cycle, input_model=CycleInput),
    "CycleIssue": _factory(create=create_cycle_issue, input_model=CycleIssueInput),
    "Page": _factory(create=create_page, input_model=PageInput),
    "Intake": _factory(create=create_intake, input_model=IntakeInput),
    "IssueView": _factory(create=create_issue_view, input_model=IssueViewInput),
    "UserFavorite": _factory(create=create_user_favorite, input_model=UserFavoriteInput),
    "DraftIssue": _factory(create=create_draft_issue, input_model=DraftIssueInput),
    "Sticky": _factory(create=create_sticky, input_model=StickyInput),
    "FileAsset": _factory(create=create_file_asset, input_model=FileAssetInput),
    "ExporterHistory": _factory(create=create_exporter_history, input_model=ExporterHistoryInput),
}
