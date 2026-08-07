# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.urls import re_path

from .config import handler

urlpatterns = [
    # Matches with or without the trailing slash: the request is a signed POST,
    # and APPEND_SLASH would turn a redirect into a dropped body.
    re_path(r"^autonoma/?$", handler, name="autonoma"),
]
