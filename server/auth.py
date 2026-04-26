import functools
import os

from flask import redirect, request, session, url_for


def get_admin_username():
    return os.getenv("SDS_ADMIN_USERNAME", "admin")


def get_admin_password():
    return os.getenv("SDS_ADMIN_PASSWORD", "admin123")


def check_admin_credentials(username, password):
    return username == get_admin_username() and password == get_admin_password()


def is_logged_in():
    return session.get("admin_logged_in", False)


def login_required(view):
    @functools.wraps(view)
    def wrapped_view(*args, **kwargs):
        if is_logged_in():
            return view(*args, **kwargs)

        if request.path.startswith("/api/"):
            return {"error": "login required"}, 401

        return redirect(url_for("login"))

    return wrapped_view


def get_agent_token():
    return os.getenv("SDS_AGENT_TOKEN", "").strip()


def agent_token_is_valid(request_headers):
    expected_token = get_agent_token()
    if not expected_token:
        return True
    return request_headers.get("X-Agent-Token", "") == expected_token
