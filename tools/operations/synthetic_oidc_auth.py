"""Obtain a fresh synthetic-human token through the installed OIDC code flow.

This helper is test-side only. It accepts credentials on stdin, follows the
realm's interactive username/password form, and exchanges an authorization code
with PKCE. It does not mint, decode, or modify tokens.
"""

import base64
import hashlib
from html.parser import HTMLParser
from http.cookiejar import CookieJar, DefaultCookiePolicy
import json
import secrets
import sys
import uuid
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit
from urllib.request import HTTPCookieProcessor, HTTPRedirectHandler, Request, build_opener


class LoginForm(HTMLParser):
    def __init__(self):
        super().__init__()
        self.action = None
        self.inputs = {}
        self.in_form = False

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "form" and not self.in_form:
            self.action = values.get("action")
            self.in_form = True
        elif tag == "input" and self.in_form:
            name = values.get("name")
            if name:
                self.inputs[name] = values.get("value", "")

    def handle_endtag(self, tag):
        if tag == "form":
            self.in_form = False


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request(opener, url, *, data=None, headers=None):
    req = Request(url, data=data, headers=headers or {})
    try:
        return opener.open(req, timeout=15)
    except HTTPError as response:
        return response


def authorize(issuer, client_id, redirect_uri, username, password):
    issuer = issuer.rstrip("/")
    if urlsplit(issuer).scheme != "http" or not urlsplit(issuer).hostname:
        raise ValueError("the isolated rehearsal issuer must be an explicit HTTP test endpoint")
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    # This fixture is deliberately HTTP-only on a private Docker network.
    # Permit the browser-equivalent secure session cookies over that test link.
    cookies = HTTPCookieProcessor(CookieJar(policy=DefaultCookiePolicy(
        secure_protocols=("http", "https")
    )))
    opener = build_opener(cookies, NoRedirect())
    query = urlencode({
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid profile email",
        "state": state,
        "nonce": nonce,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    })
    response = request(opener, f"{issuer}/protocol/openid-connect/auth?{query}")
    if response.status != 200:
        raise RuntimeError(f"OIDC authorization endpoint returned {response.status}")
    parser = LoginForm()
    parser.feed(response.read().decode("utf-8", "strict"))
    if not parser.action or "username" not in parser.inputs or "password" not in parser.inputs:
        raise RuntimeError("OIDC provider did not return its ordinary interactive login form")
    form_url = urljoin(response.geturl(), parser.action)
    if urlsplit(form_url)[:2] != urlsplit(issuer)[:2]:
        raise RuntimeError("OIDC login form escaped the configured isolated issuer")
    form = dict(parser.inputs, username=username, password=password)
    response = request(
        opener, form_url,
        data=urlencode(form).encode(),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    location = response.headers.get("Location", "")
    login_result = response.read().decode("utf-8", "replace")
    values = parse_qs(urlsplit(location).query)
    redirect_parts = urlsplit(redirect_uri)
    location_parts = urlsplit(location)
    if (response.status not in (302, 303) or values.get("state") != [state]
            or (location_parts.scheme, location_parts.netloc, location_parts.path)
            != (redirect_parts.scheme, redirect_parts.netloc, redirect_parts.path)):
        raise RuntimeError(
            "OIDC login did not return the matching authorization state "
            f"(status={response.status}, location={location_parts.scheme}://"
            f"{location_parts.netloc}{location_parts.path}, queryKeys={sorted(values)}, "
            f"responseMentionsError={'error' in login_result.lower()})"
        )
    if "error" in values or len(values.get("code", [])) != 1:
        raise RuntimeError("OIDC login did not issue one authorization code")
    response = request(
        opener, f"{issuer}/protocol/openid-connect/token",
        data=urlencode({
            "grant_type": "authorization_code",
            "client_id": client_id,
            "code": values["code"][0],
            "redirect_uri": redirect_uri,
            "code_verifier": verifier,
        }).encode(),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    if response.status != 200:
        raise RuntimeError(f"OIDC authorization-code exchange returned {response.status}")
    token = json.loads(response.read()).get("id_token")
    if not isinstance(token, str) or token.count(".") != 2:
        raise RuntimeError("OIDC provider returned no compact ID token")
    return token


def provision_human(issuer, admin_username, admin_password, username, password):
    """Create one enabled, email-verified realm user using isolated admin setup."""
    issuer = issuer.rstrip("/")
    origin = issuer.split("/realms/", 1)[0]
    opener = build_opener(HTTPCookieProcessor())
    response = request(
        opener, f"{origin}/realms/master/protocol/openid-connect/token",
        data=urlencode({
            "grant_type": "password",
            "client_id": "admin-cli",
            "username": admin_username,
            "password": admin_password,
        }).encode(),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    if response.status != 200:
        raise RuntimeError(f"isolated Keycloak admin setup returned {response.status}")
    admin_token = json.loads(response.read()).get("access_token")
    if not isinstance(admin_token, str):
        raise RuntimeError("isolated Keycloak admin setup returned no access token")
    user = {
        "username": username,
        "enabled": True,
        "email": f"{username}@example.test",
        "emailVerified": True,
        "firstName": "Synthetic",
        "lastName": "Rehearsal Human",
        "credentials": [{"type": "password", "value": password, "temporary": False}],
    }
    response = request(
        opener, f"{origin}/admin/realms/devlog/users",
        data=json.dumps(user).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {admin_token}"},
    )
    if response.status != 201:
        raise RuntimeError(f"isolated synthetic-human provisioning returned {response.status}")
    user_id = urlsplit(response.headers.get("Location", "")).path.rstrip("/").rsplit("/", 1)[-1]
    try:
        return str(uuid.UUID(user_id))
    except ValueError as error:
        raise RuntimeError("isolated synthetic-human provisioning returned no user identity") from error


def main():
    request_data = json.load(sys.stdin)
    if request_data.get("mode") == "provision":
        result = provision_human(
            request_data["issuer"], request_data["adminUsername"], request_data["adminPassword"],
            request_data["username"], request_data["password"],
        )
        sys.stdout.write(result)
    else:
        token = authorize(
            request_data["issuer"], request_data["clientId"], request_data["redirectUri"],
            request_data["username"], request_data["password"],
        )
        sys.stdout.write(token)


if __name__ == "__main__":
    main()
