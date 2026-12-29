# TechRetail voice standard (demo)

This is the standard that CI enforces. The data lives in `data/`. The rules live in
`python/validate_company.py`. Every number in this repo is fictional or a placeholder.

## Layers

| Layer | File | Holds |
|---|---|---|
| Company | `data/company.yaml` | Prefix, limits |
| Sites | `data/sites.yaml` | Site code, time zone, deploy mode |
| Numbering | `data/numbering.yaml` | DID block and extension block per site |
| Webex Calling | `data/calling.yaml` | Number inventory, users with extensions |
| Contact Center | `data/contact_center/*.yaml` | Teams, agents, queues, entry points, flows, business hours |

`deploy: sandbox` sites are sent to the Webex sandbox. `deploy: validate-only` sites are only checked.

## Naming

`TR_<SITE>_<Function>_<Type>`, for example `TR_US1_Support_Q`.
Types: `Team`, `Q`, `EP`, `Flow`. Business hours are `TR_<SITE>_Hours`.

## Rules

| Rule | Checks |
|---|---|
| R01 | Name follows the pattern and carries the object's own site code |
| R02 | Site exists |
| R03 | Names are unique |
| R04 | DIDs are E.164 |
| R05 | DID is inside the site's range |
| R06 | DID appears once in the inventory |
| R07 | Extension is inside the site's range and unique at the site |
| R08 | Agent has a Calling user and only joins teams at the same site |
| R09 | Queue teams exist and are at the queue's site |
| R10 | Queue has teams and each team has agents |
| R11 | Entry point flow, queue and hours exist at the same site. A flow that is not published is a warning |
| R12 | Entry point DIDs match the Calling number inventory in both directions |
| R14 | Business hours have a valid time zone matching the site, valid days and open before close |
| R15 | Queue has a service-level target inside the allowed range |
| R16 | Sandbox sites do not plan more agents than the sandbox allows |
| R20 | No secrets or tokens in data files |
| R21 | No phone number outside the declared fictional ranges |

## How to request a new queue

1. Create a branch.
2. Add the team (if new) in `teams.yaml`, then the queue in `queues.yaml`, with a name that follows the pattern, a site, teams and a service-level target.
3. Open a pull request. CI runs the validator and the tests.
4. Fix any error the validator prints. Warnings do not block.
5. A reviewer approves, the change merges, and the deploy step later applies it.

An AI agent follows the same path: it can only open the pull request, never merge or deploy.

## Real sandbox numbers

The two real sandbox numbers appear only as `${SANDBOX_DID_MAIN}` and `${SANDBOX_DID_SECOND}`.
They are filled in at deploy time from GitHub secrets.
