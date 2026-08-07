# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Autonoma handler configuration: factories, scoping and auth."""

# Python imports
import os
from importlib import import_module
from typing import Any

# Django imports
from django.conf import settings

# Third party imports
from autonoma.types import HandlerConfig
from autonoma_django import create_django_handler

# Module imports
from plane.authentication.utils.login import user_login
from plane.db.models import User

from .factories import FACTORIES
from .runner import in_worker_thread, seed_request


def _session_cookie_for(user: User) -> dict[str, Any] | None:
    """Log the seeded user in for real and hand back the session cookie.

    Goes through ``user_login`` - the same helper the sign-in endpoint uses -
    so the session row, its device info and the auth hash all match what a
    browser login produces.
    """
    engine = import_module(settings.SESSION_ENGINE)
    request = seed_request("/auth/sign-in/")
    request.session = engine.SessionStore()
    user_login(request=request, user=user, is_app=True)

    session_key = request.session.session_key
    if not session_key:
        return None

    cookie: dict[str, Any] = {
        "name": settings.SESSION_COOKIE_NAME,
        "value": session_key,
        "path": settings.SESSION_COOKIE_PATH or "/",
        "httpOnly": bool(settings.SESSION_COOKIE_HTTPONLY),
        "secure": bool(settings.SESSION_COOKIE_SECURE),
        "sameSite": "Lax",
        "maxAge": int(settings.SESSION_COOKIE_AGE),
    }
    if settings.SESSION_COOKIE_DOMAIN:
        cookie["domain"] = settings.SESSION_COOKIE_DOMAIN
    return cookie


def autonoma_auth(user: dict[str, Any] | None, context) -> dict[str, Any]:
    """Real, usable credentials for the first seeded user.

    Returns both a live session cookie (so the runner can start already
    signed in) and the email/password the User factory actually set (so it
    can drive the sign-in screen instead).
    """
    if not user:
        return {}

    instance = User.objects.filter(pk=user.get("id")).first()
    if instance is None:
        return {}

    result: dict[str, Any] = {"credentials": {"email": instance.email, "password": user.get("password", "")}}

    cookie = _session_cookie_for(instance)
    if cookie:
        result["cookies"] = [cookie]

    return result


config = HandlerConfig(
    # Plane scopes everything a test touches under a workspace.
    scope_field="workspace_id",
    shared_secret=os.environ.get("AUTONOMA_SHARED_SECRET", ""),
    signing_secret=os.environ.get("AUTONOMA_SIGNING_SECRET", ""),
    factories=FACTORIES,
    auth=in_worker_thread(autonoma_auth),
    sdk={"orm": "django-orm"},
)

handler = create_django_handler(config)
