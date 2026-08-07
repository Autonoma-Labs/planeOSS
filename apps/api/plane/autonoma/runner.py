# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Helpers for driving Plane's own API views from the Autonoma factories.

Every factory creates its rows the way the product does: it builds an
authenticated request and dispatches it to the very view the audit names as
the creation path. That keeps serializer validation, permission checks,
default states, activity records and the rest of the side effects intact —
a raw insert would skip all of it.
"""

# Python imports
from typing import Any

# Django imports
from django.db import close_old_connections
from django.urls import Resolver404, resolve

# Third party imports
from asgiref.sync import sync_to_async
from crum import impersonate
from rest_framework.test import APIRequestFactory, force_authenticate

# Module imports
from plane.db.models import Project, User, Workspace

request_factory = APIRequestFactory()

# Plane records the user agent on sign-in and rejects a null one, so the
# seeded requests identify themselves the way a browser would.
SEED_USER_AGENT = "Autonoma-EnvironmentFactory/1.0 (Plane seed)"


def seed_request(path, data=None, method="post"):
    """A request shaped like the one a browser would send.

    ``resolver_match`` is filled in from the real URLconf because Plane's
    cache-invalidation decorators read the resolved URL kwargs off it -
    Django's middleware sets it on every ordinary request.
    """
    request = getattr(request_factory, method)(
        path,
        data if data is not None else {},
        format="json",
        HTTP_USER_AGENT=SEED_USER_AGENT,
    )
    try:
        request.resolver_match = resolve(path)
    except Resolver404:
        pass
    return request


def in_worker_thread(func):
    """Run ``func`` off the SDK's event loop, with a clean DB connection.

    The Django adapter drives the protocol through ``asyncio.run``, and the
    ORM refuses to be called from inside a running loop. Hopping to a worker
    thread is what ``sync_to_async`` is for; the SDK awaits whatever a
    factory returns, so the wrapped callable slots straight in.
    """
    if func is None:
        return None

    def _run(*args, **kwargs):
        close_old_connections()
        try:
            return func(*args, **kwargs)
        finally:
            close_old_connections()

    return sync_to_async(_run, thread_sensitive=True)


class FactoryError(Exception):
    """Raised when a Plane view refuses a factory's request."""


def call_view(view, *, user, path, data=None, method="post", **kwargs):
    """Dispatch ``view`` as ``user`` and return the rendered response.

    ``path`` is the real API path the view is mounted on so that anything
    resolving the request path (``BaseViewSet.project_id``) behaves exactly
    as it does for a browser request. ``kwargs`` are the URL kwargs the view
    expects (``slug``, ``project_id``, ...).
    """
    request = seed_request(path, data, method=method)
    force_authenticate(request, user=user)
    # The audit models are written through BaseModel.save(), which reads the
    # acting user from crum - the same way CurrentRequestUserMiddleware feeds
    # it during a normal request. Without this created_by/updated_by are null.
    with impersonate(user):
        response = view(request, **kwargs)
    if hasattr(response, "render") and not getattr(response, "is_rendered", False):
        response.render()
    return response


def expect(response, *, action, ok_statuses=(200, 201, 204)):
    """Return the response payload, or raise with the view's own error."""
    if response.status_code not in ok_statuses:
        raise FactoryError(f"{action} failed with HTTP {response.status_code}: {_body(response)}")
    return getattr(response, "data", None)


def _body(response):
    data = getattr(response, "data", None)
    if data is None:
        return response.content.decode("utf-8", errors="replace")[:500]
    return str(data)[:500]


def workspace_for(workspace_id) -> Workspace:
    return Workspace.objects.get(pk=workspace_id)


def project_context(project_id) -> tuple[Project, str]:
    """Return the project and the slug of the workspace that owns it."""
    project = Project.objects.select_related("workspace").get(pk=project_id)
    return project, project.workspace.slug


def actor_or_owner(workspace: Workspace, actor_id: Any) -> User:
    """The user a factory acts as: the explicit actor, else the workspace owner."""
    if actor_id:
        return User.objects.get(pk=actor_id)
    return workspace.owner


def record(instance_id, **extra) -> dict[str, Any]:
    """Build the ref record the SDK stores; ``id`` is mandatory."""
    return {"id": str(instance_id), **extra}
