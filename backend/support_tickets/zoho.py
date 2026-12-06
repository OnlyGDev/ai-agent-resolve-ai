"""Zoho Desk transport. No network requests happen in the customer POST."""
import html
import json
import re
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from django.conf import settings

# The project has one verified .com portal. Do not send credentials to an
# arbitrary URL read from an environment file or redirect response.
ACCOUNTS_HOST = "https://accounts.zoho.com"
DESK_ROOT = "https://desk.zoho.com/api/v1"


class SyncFailure(Exception):
    def __init__(self, code, *, uncertain=False):
        super().__init__(code)
        self.code = code
        self.uncertain = uncertain


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@dataclass(frozen=True)
class DeskConfig:
    org: str
    department: str
    client_id: str
    client_secret: str
    refresh_token: str


def load_config():
    if (settings.ZOHO_DESK_ACCOUNTS_URL.rstrip("/") != ACCOUNTS_HOST
            or settings.ZOHO_DESK_API_BASE_URL.rstrip("/") != DESK_ROOT):
        raise SyncFailure("zoho_region_configuration")
    if not settings.ZOHO_DESK_ORG_ID.isdigit() or not settings.ZOHO_DESK_DEPARTMENT_ID.isdigit():
        raise SyncFailure("zoho_portal_configuration")
    app = (settings.ZOHO_DESK_CLIENT_ID, settings.ZOHO_DESK_CLIENT_SECRET, settings.ZOHO_DESK_REFRESH_TOKEN)
    if not all(app):
        raise SyncFailure("zoho_credentials_missing")
    return DeskConfig(settings.ZOHO_DESK_ORG_ID, settings.ZOHO_DESK_DEPARTMENT_ID, *app)


def _json(request, stage, *, writing=False):
    try:
        with build_opener(NoRedirect()).open(request, timeout=10) as response:
            if stage == "clickup_source" and getattr(response, "status", None) == 204:
                return {"data": []}
            data = json.loads(response.read(256_000))
    except HTTPError as exc:
        # Only definite upstream rejections can be safely retried after
        # checking configuration. Timeout/5xx/unknown results may have posted.
        rejected = exc.code in {400, 401, 403, 404, 415, 422, 429}
        raise SyncFailure(f"{stage}_http_{exc.code}", uncertain=writing and not rejected) from None
    except (URLError, TimeoutError, OSError, ValueError):
        raise SyncFailure(f"{stage}_response_unavailable", uncertain=writing) from None
    if not isinstance(data, dict):
        raise SyncFailure(f"{stage}_invalid_response", uncertain=writing)
    return data


def access_token(config):
    body = urlencode({"grant_type": "refresh_token", "client_id": config.client_id,
                      "client_secret": config.client_secret, "refresh_token": config.refresh_token}).encode()
    payload = _json(Request(ACCOUNTS_HOST + "/oauth/v2/token", data=body, headers={
        "Content-Type": "application/x-www-form-urlencoded",
    }), "oauth")
    token = payload.get("access_token")
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9._-]+", token):
        raise SyncFailure("oauth_no_access_token")
    return token


def subject_prefix(ticket):
    return f"[{ticket.reference}] "


def ticket_payload(config, ticket):
    # Send the reviewed report and contact only, never the transcript, address,
    # session, password, or shop order record. Escape text for Desk's HTML body.
    user = ticket.customer
    contact = {"lastName": (user.last_name or user.first_name or "Studio Shop customer")[:80]}
    if user.first_name and user.last_name:
        contact["firstName"] = user.first_name[:80]
    if user.email and not user.email.lower().endswith(("@example.test", "@example.invalid")):
        contact["email"] = user.email
    return {
        "departmentId": config.department, "subject": subject_prefix(ticket) + " ".join(ticket.subject.split()),
        "description": "<p>" + html.escape(ticket.summary).replace("\n", "<br>") + "</p>",
        "contact": contact,
    }


def post_ticket(config, ticket):
    token = access_token(config)
    payload = _json(Request(DESK_ROOT + "/tickets", data=json.dumps(ticket_payload(config, ticket)).encode(),
                            headers={"Authorization": "Zoho-oauthtoken " + token, "orgId": config.org,
                                     "Content-Type": "application/json", "Accept": "application/json"}),
                    "ticket", writing=True)
    remote_id = str(payload.get("id", ""))
    if not remote_id.isdigit() or len(remote_id) > 64:
        raise SyncFailure("ticket_missing_id", uncertain=True)
    number = str(payload.get("ticketNumber") or "")
    return remote_id, number if number.isdigit() else ""


def read_ticket(config, remote_id, *, token=None, include_contact=False):
    if not remote_id.isdigit() or len(remote_id) > 64:
        raise SyncFailure("invalid_zoho_id")
    token = token if token is not None else access_token(config)
    suffix = "?include=contacts" if include_contact else ""
    return _json(Request(DESK_ROOT + "/tickets/" + remote_id + suffix,
                         headers={"Authorization": "Zoho-oauthtoken " + token, "orgId": config.org,
                                  "Accept": "application/json"}), "read")


def read_ticket_page(config, token, *, offset, size):
    query = urlencode({
        "departmentId": config.department, "sortBy": "-createdTime",
        "from": offset, "limit": size, "fields": "id,ticketNumber,departmentId,createdTime,webUrl",
    })
    request = Request(DESK_ROOT + "/tickets?" + query, headers={
        "Authorization": "Zoho-oauthtoken " + token, "orgId": config.org, "Accept": "application/json",
    })
    payload = _json(request, "clickup_source")
    rows = payload.get("data")
    if not isinstance(rows, list) or len(rows) > size:
        raise SyncFailure("clickup_source_invalid_page")
    return rows


def post_private_clickup_comment(config, ticket_id, task_id):
    """Post only a private comment to Zoho; never fall back to a ticket reply."""
    if not isinstance(ticket_id, str) or not re.fullmatch(r"[0-9]{1,64}", ticket_id):
        raise SyncFailure("invalid_zoho_id")
    if not isinstance(task_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", task_id):
        raise SyncFailure("invalid_clickup_task_id")
    token = access_token(config)
    url = "https://app.clickup.com/t/" + task_id
    body = {
        "isPublic": False,
        "contentType": "html",
        "content": f'<p><a href="{url}">Open the linked ClickUp task</a></p>',
    }
    request = Request(DESK_ROOT + f"/tickets/{ticket_id}/comments", data=json.dumps(body).encode(),
                      headers={"Authorization": "Zoho-oauthtoken " + token, "orgId": config.org,
                               "Content-Type": "application/json", "Accept": "application/json"}, method="POST")
    result = _json(request, "comment", writing=True)
    comment_id = result.get("id")
    if result.get("isPublic") is not False:
        raise SyncFailure("comment_privacy_unverified", uncertain=True)
    if not isinstance(comment_id, str) or not re.fullmatch(r"[0-9]{1,64}", comment_id):
        raise SyncFailure("comment_id_unverified", uncertain=True)
    return comment_id
