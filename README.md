# Join QC4PDE

To join the QC4PDE consortium,
[open a join request](https://github.com/qc4pde/join/issues/new?template=join.yml)
while signed in to your own GitHub account. An approver reviews it. Once it
is approved, GitHub emails you an invitation to each organization your
choices give you; accept each within 7 days.

What approval gives you:

| Choice on the form | Access |
|---|---|
| Any approved request | the qc4pde organization, its `members` team and the [member forum](https://github.com/qc4pde/forum) |
| Committee: Benchmarks, Software or Steering | that committee's team, `@qc4pde/<committee>` |
| Domain area: CFD | the `qc4pde` team in [Q8020-CFD](https://github.com/Q8020-CFD), with read on all its repos |

## For approvers

Add a label to the request:

- `approved` grants the access above, comments with the result and closes
  the request.
- `declined` comments and closes the request.

Only members of the `approvers` team can do this. If anyone else adds one
of these labels, the workflow removes it. If an approval fails partway, the
workflow comments with the error and removes the label; fix the problem and
add the label again.

## Upkeep

- **Approvers:** add or remove people on the
  [approvers team](https://github.com/orgs/qc4pde/teams/approvers). The team
  has triage on this repo, which is what lets its members add labels.
- **A new committee or domain area:** add the option to
  `.github/ISSUE_TEMPLATE/join.yml`, and map it to its teams in
  `config.json`. An option with no mapping, such as None, grants nothing
  beyond membership.
- **Tokens:** the workflow needs two repo secrets, each a fine-grained
  personal access token from an owner of that org, with the organization
  permission Members set to read and write:
  - `QC4PDE_TOKEN`, resource owner qc4pde;
  - `Q8020_TOKEN`, resource owner Q8020-CFD.

  When a token expires, create a new one and replace the secret.

The workflow is `.github/workflows/review.yml`; the logic is
`scripts/review.py`, which uses only the Python standard library.
