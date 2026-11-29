"""Grant or decline a QC4PDE join request when an approver labels it.

Run by .github/workflows/review.yml on an issues "labeled" event. The labeler
must be on the approvers team. On approval the requester (the issue author) is
added to, or invited to, the orgs and teams that config.json maps their form
choices to; on decline the request is closed. Standard library only.
"""

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.github.com"
CONFIG = json.loads(
    (Path(__file__).resolve().parent.parent / "config.json").read_text()
)
CHECKED = re.compile(r"^- \[[xX]\] (.+)$")


class ApiError(Exception):
    """A GitHub API call returned an error status."""


def call(
    method: str, path: str, token: str, body: dict | None = None
) -> tuple[int, object]:
    """Call the GitHub REST API. A GET that returns 404 is not an error."""
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(API + path, data=data, method=method)
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req) as resp:
            raw = resp.read()
            return resp.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as err:
        if method == "GET" and err.code == 404:
            return 404, None
        detail = err.read().decode(errors="replace")
        raise ApiError(f"{method} {path} returned {err.code}: {detail}") from err


def token_for(org: str) -> str:
    """Return the org-admin token for an org, from the secret config names."""
    name = CONFIG["tokens"].get(org)
    value = os.environ.get(name or "", "")
    if not value:
        raise ApiError(f"no token for org {org}: repo secret {name} is not set")
    return value


def parse_form(body: str) -> dict[str, list[str]]:
    """Split an issue-form body into its '### Label' sections."""
    sections: dict[str, list[str]] = {}
    current = None
    for line in body.splitlines():
        if line.startswith("### "):
            current = line[4:].strip()
            sections[current] = []
        elif current is not None:
            sections[current].append(line)
    return sections


def checked(lines: list[str]) -> list[str]:
    """Return the labels of the ticked checkboxes in a form section."""
    return [m.group(1).strip() for m in map(CHECKED.match, lines) if m]


def build_plan(committees: list[str], domains: list[str]) -> dict[str, list[str]]:
    """Map form choices to {org: [team slugs]}. Unmapped choices are ignored."""
    org = CONFIG["org"]
    plan: dict[str, list[str]] = {org: list(CONFIG["member_teams"])}
    for choice in committees:
        if choice in CONFIG["committees"]:
            plan[org].append(CONFIG["committees"][choice])
    for choice in domains:
        for grant in CONFIG["domains"].get(choice, []):
            plan.setdefault(grant["org"], []).append(grant["team"])
    return {o: list(dict.fromkeys(teams)) for o, teams in plan.items()}


def is_approver(login: str) -> bool:
    """True if login is an active member of the approvers team."""
    org = CONFIG["org"]
    team = CONFIG["approvers_team"]
    path = f"/orgs/{org}/teams/{team}/memberships/{login}"
    status, data = call("GET", path, token_for(org))
    return status == 200 and isinstance(data, dict) and data["state"] == "active"


def grant(org: str, teams: list[str], login: str, user_id: int) -> str:
    """Add a member to teams, or invite a non-member with those teams."""
    token = token_for(org)
    names = ", ".join(teams)
    status, _ = call("GET", f"/orgs/{org}/members/{login}", token)
    if status == 204:
        for team in teams:
            path = f"/orgs/{org}/teams/{team}/memberships/{login}"
            call("PUT", path, token, {"role": "member"})
        return f"{org}: already a member, added to teams {names}."
    _, pending = call("GET", f"/orgs/{org}/invitations?per_page=100", token)
    for invite in pending or []:
        if (invite.get("login") or "").lower() == login.lower():
            return (
                f"{org}: an invitation is already pending; accept it at "
                f"https://github.com/orgs/{org}/invitation"
            )
    team_ids = [call("GET", f"/orgs/{org}/teams/{t}", token)[1]["id"] for t in teams]
    body = {"invitee_id": user_id, "role": "direct_member", "team_ids": team_ids}
    call("POST", f"/orgs/{org}/invitations", token, body)
    return (
        f"{org}: invited, with teams {names}. Accept at "
        f"https://github.com/orgs/{org}/invitation"
    )


def main() -> int:
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    gh_token = os.environ["GITHUB_TOKEN"]
    label = event["label"]["name"]
    issue = event["issue"]
    sender = event["sender"]["login"]
    issue_path = f"/repos/{event['repository']['full_name']}/issues/{issue['number']}"

    def comment(text: str) -> None:
        call("POST", f"{issue_path}/comments", gh_token, {"body": text})

    def close(reason: str) -> None:
        call("PATCH", issue_path, gh_token, {"state": "closed", "state_reason": reason})

    def unlabel() -> None:
        call("DELETE", f"{issue_path}/labels/{urllib.parse.quote(label)}", gh_token)

    labels = {item["name"] for item in issue["labels"]}
    if CONFIG["request_label"] not in labels or issue["state"] != "open":
        print("Not an open join request; nothing to do.")
        return 0
    if not is_approver(sender):
        unlabel()
        comment(
            f"@{sender}, only members of the {CONFIG['approvers_team']} team "
            f"can approve or decline requests. I removed the `{label}` label."
        )
        return 0
    if label == CONFIG["decline_label"]:
        comment(f"Declined by @{sender}.")
        close("not_planned")
        return 0

    login = issue["user"]["login"]
    form = parse_form(issue.get("body") or "")
    plan = build_plan(
        checked(form.get(CONFIG["committee_field"], [])),
        checked(form.get(CONFIG["domain_field"], [])),
    )
    print(f"Plan for {login}: {plan}")
    results: list[str] = []
    try:
        for org, teams in plan.items():
            results.append(grant(org, teams, login, issue["user"]["id"]))
    except ApiError as err:
        print(err, file=sys.stderr)
        done = "\n".join(f"- {line}" for line in results) or "- nothing"
        unlabel()
        comment(
            f"Approval by @{sender} failed partway. Done so far:\n\n{done}\n\n"
            f"Error: `{err}`\n\nFix the problem, then add the `{label}` label "
            "again to retry."
        )
        return 1
    lines = "\n".join(f"- {line}" for line in results)
    comment(
        f"Approved by @{sender}. Welcome to QC4PDE, @{login}.\n\n{lines}\n\n"
        "GitHub also emails each invitation. Invitations expire after 7 days."
    )
    close("completed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
