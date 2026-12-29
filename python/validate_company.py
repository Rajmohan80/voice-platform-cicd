#!/usr/bin/env python3
"""Validate the TechRetail company data against the standard.

Usage:  python3 python/validate_company.py data

Exit code 0 = no errors (warnings allowed), 1 = at least one error.
"""
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

PLACEHOLDER = re.compile(r"^\$\{[A-Z0-9_]+\}$")
E164 = re.compile(r"^\+[1-9][0-9]{7,14}$")
E164_ANYWHERE = re.compile(r"\+[1-9][0-9]{7,14}")
TIME = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
DAYS = {"mon", "tue", "wed", "thu", "fri", "sat", "sun"}
NAME_SUFFIX = {
    "teams": "Team",
    "queues": "Q",
    "entry_points": "EP",
    "flows": "Flow",
    "business_hours": "Hours",
}
SECRET_PATTERNS = [
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"AIza[0-9A-Za-z_\-]{30,}"),
    re.compile(r"gsk_[A-Za-z0-9]{20,}"),
    re.compile(r"eyJ[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{10,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]{20,}"),
]


@dataclass
class Finding:
    rule: str
    severity: str  # ERROR or WARN
    obj: str
    message: str

    def __str__(self):
        return f"{self.severity:5} {self.rule} {self.obj}: {self.message}"


def _read(path):
    return yaml.safe_load(Path(path).read_text()) or {}


def load_data(root):
    root = Path(root)
    cc = root / "contact_center"
    calling = _read(root / "calling.yaml")
    return {
        "company": _read(root / "company.yaml"),
        "sites": _read(root / "sites.yaml").get("sites", []),
        "numbering": _read(root / "numbering.yaml").get("sites", {}),
        "numbers": calling.get("numbers", []),
        "users": calling.get("users", []),
        "teams": _read(cc / "teams.yaml").get("teams", []),
        "agents": _read(cc / "agents.yaml").get("agents", []),
        "queues": _read(cc / "queues.yaml").get("queues", []),
        "entry_points": _read(cc / "entry_points.yaml").get("entry_points", []),
        "flows": _read(cc / "flows.yaml").get("flows", []),
        "business_hours": _read(cc / "business_hours.yaml").get("business_hours", []),
    }


def _num(did):
    return int(did[1:])


def _in_ranges(did, ranges):
    n = _num(did)
    return any(_num(r["from"]) <= n <= _num(r["to"]) for r in ranges)


def _is_placeholder(value):
    return bool(PLACEHOLDER.match(str(value)))


def validate(d):
    f = []
    prefix = d["company"].get("prefix", "TR")
    sites = {s["code"]: s for s in d["sites"]}

    # R01 name pattern, R02 known site, R03 unique names
    for key, suffix in NAME_SUFFIX.items():
        seen = set()
        for o in d[key]:
            name = str(o.get("name", ""))
            site = o.get("site")
            pattern = rf"^{prefix}_{re.escape(str(site))}_(?:[A-Za-z0-9]+_)?{suffix}$"
            if not re.match(pattern, name):
                f.append(Finding("R01", "ERROR", name or "?",
                                 f"name must look like {prefix}_<SITE>_<Function>_{suffix} for site {site}"))
            if site not in sites:
                f.append(Finding("R02", "ERROR", name, f"unknown site '{site}'"))
            if name in seen:
                f.append(Finding("R03", "ERROR", name, f"duplicate {key[:-1]} name"))
            seen.add(name)

    # R04 DID format, R05 DID inside the site's range, R06 duplicate DIDs
    def check_did(did, site, where):
        if _is_placeholder(did):
            return
        if not E164.match(str(did)):
            f.append(Finding("R04", "ERROR", where, f"DID '{did}' is not in E.164 format"))
            return
        ranges = d["numbering"].get(site, {}).get("did_ranges", [])
        if not _in_ranges(did, ranges):
            f.append(Finding("R05", "ERROR", where, f"DID {did} is outside the number range of site {site}"))

    seen_dids = set()
    for n in d["numbers"]:
        check_did(n["did"], n.get("site"), f"number {n['did']}")
        if n["did"] in seen_dids:
            f.append(Finding("R06", "ERROR", str(n["did"]), "DID appears more than once in the inventory"))
        seen_dids.add(n["did"])

    # R07 extensions inside the site range and unique per site
    seen_ext = set()
    for u in d["users"]:
        rng = d["numbering"].get(u.get("site"), {}).get("extension_range")
        ext = u.get("extension")
        if rng and not (rng["from"] <= ext <= rng["to"]):
            f.append(Finding("R07", "ERROR", u["id"], f"extension {ext} is outside the range of site {u['site']}"))
        key = (u.get("site"), ext)
        if key in seen_ext:
            f.append(Finding("R07", "ERROR", u["id"], f"extension {ext} already used at site {u['site']}"))
        seen_ext.add(key)

    teams = {t["name"]: t for t in d["teams"]}
    users = {u["id"]: u for u in d["users"]}
    queues = {q["name"]: q for q in d["queues"]}
    flows = {x["name"]: x for x in d["flows"]}
    hours = {h["name"]: h for h in d["business_hours"]}

    # R08 agents: user exists at same site, teams exist at same site
    team_members = {t: 0 for t in teams}
    for a in d["agents"]:
        who = a.get("user", "?")
        u = users.get(who)
        if not u:
            f.append(Finding("R08", "ERROR", who, "agent has no matching Webex Calling user"))
        elif u["site"] != a.get("site"):
            f.append(Finding("R08", "ERROR", who, "agent site differs from the user's site"))
        for t in a.get("teams", []):
            if t not in teams:
                f.append(Finding("R08", "ERROR", who, f"team {t} does not exist"))
                continue
            team_members[t] += 1
            if teams[t]["site"] != a.get("site"):
                f.append(Finding("R08", "ERROR", who, f"agent at {a.get('site')} cannot join team {t} at {teams[t]['site']}"))

    # R09 queue teams exist and share the queue's site, R10 queue is staffed
    for q in d["queues"]:
        if not q.get("teams"):
            f.append(Finding("R10", "ERROR", q["name"], "queue has no teams"))
        for t in q.get("teams", []):
            if t not in teams:
                f.append(Finding("R09", "ERROR", q["name"], f"team {t} does not exist"))
                continue
            if teams[t]["site"] != q.get("site") and not q.get("allow_cross_site"):
                f.append(Finding("R09", "ERROR", q["name"], f"team {t} is at site {teams[t]['site']}, queue is at {q.get('site')}"))
            if team_members.get(t, 0) == 0:
                f.append(Finding("R10", "ERROR", q["name"], f"team {t} has no agents"))

    # R15 service-level targets
    lim = d["company"].get("limits", {})
    for q in d["queues"]:
        slo = q.get("slo") or {}
        a, p = slo.get("answer_within_seconds"), slo.get("target_pct")
        ra, rp = lim.get("slo_answer_seconds", {}), lim.get("slo_target_pct", {})
        if a is None or p is None:
            f.append(Finding("R15", "ERROR", q["name"], "queue needs slo.answer_within_seconds and slo.target_pct"))
        else:
            if not ra.get("min", 0) <= a <= ra.get("max", 10**6):
                f.append(Finding("R15", "ERROR", q["name"], f"answer_within_seconds {a} outside {ra.get('min')}-{ra.get('max')}"))
            if not rp.get("min", 0) <= p <= rp.get("max", 100):
                f.append(Finding("R15", "ERROR", q["name"], f"target_pct {p} outside {rp.get('min')}-{rp.get('max')}"))

    # R11 entry point wiring, R12 DID consistency between Calling and Contact Center
    inventory = {n["did"]: n for n in d["numbers"]}
    for ep in d["entry_points"]:
        name = ep["name"]
        fl, q, bh = flows.get(ep.get("flow")), queues.get(ep.get("queue")), hours.get(ep.get("business_hours"))
        for label, obj, ref in (("flow", fl, ep.get("flow")), ("queue", q, ep.get("queue")),
                                ("business hours", bh, ep.get("business_hours"))):
            if obj is None:
                f.append(Finding("R11", "ERROR", name, f"{label} '{ref}' does not exist"))
            elif obj["site"] != ep.get("site"):
                f.append(Finding("R11", "ERROR", name, f"{label} {ref} is at site {obj['site']}, entry point is at {ep.get('site')}"))
        if fl and q and fl.get("queue") != q["name"]:
            f.append(Finding("R11", "ERROR", name, f"flow {fl['name']} routes to {fl.get('queue')}, not {q['name']}"))
        if fl and fl.get("status") != "published":
            f.append(Finding("R11", "WARN", name, f"flow {fl['name']} is {fl.get('status')}, not published"))
        if not ep.get("dids"):
            f.append(Finding("R12", "ERROR", name, "entry point has no DID"))
        for did in ep.get("dids", []):
            check_did(did, ep.get("site"), name)
            n = inventory.get(did)
            if n is None:
                f.append(Finding("R12", "ERROR", name, f"DID {did} is not in the Webex Calling number inventory"))
            elif n.get("assigned_to") != name:
                f.append(Finding("R12", "ERROR", name, f"DID {did} is assigned to {n.get('assigned_to')}, not this entry point"))
    ep_names = {e["name"]: e for e in d["entry_points"]}
    for n in d["numbers"]:
        ep = ep_names.get(n.get("assigned_to"))
        if ep is None:
            f.append(Finding("R12", "ERROR", str(n["did"]), f"assigned to unknown entry point {n.get('assigned_to')}"))
        elif n["did"] not in ep.get("dids", []):
            f.append(Finding("R12", "ERROR", str(n["did"]), f"entry point {ep['name']} does not list this DID"))

    # R14 business hours
    for h in d["business_hours"]:
        site = sites.get(h.get("site"))
        try:
            ZoneInfo(h["timezone"])
        except Exception:
            f.append(Finding("R14", "ERROR", h["name"], f"unknown timezone '{h.get('timezone')}'"))
        else:
            if site and h["timezone"] != site["timezone"]:
                f.append(Finding("R14", "ERROR", h["name"], f"timezone {h['timezone']} differs from site timezone {site['timezone']}"))
        for s in h.get("schedule", []):
            if not set(s.get("days", [])) <= DAYS or not s.get("days"):
                f.append(Finding("R14", "ERROR", h["name"], f"bad days {s.get('days')}"))
            if not (TIME.match(str(s.get("open"))) and TIME.match(str(s.get("close")))):
                f.append(Finding("R14", "ERROR", h["name"], "open and close must be HH:MM"))
            elif s["open"] >= s["close"]:
                f.append(Finding("R14", "ERROR", h["name"], f"open {s['open']} is not before close {s['close']}"))

    # R16 trial-sandbox capacity
    sandbox_sites = {c for c, s in sites.items() if s.get("deploy") == "sandbox"}
    planned = sum(1 for a in d["agents"] if a.get("site") in sandbox_sites)
    cap = lim.get("sandbox_max_agents")
    if cap is not None and planned > cap:
        f.append(Finding("R16", "ERROR", "sandbox", f"{planned} agents planned for sandbox sites, the sandbox allows {cap}"))
    return f


def scan_text(text, name, d=None):
    """R20 secrets and R21 unknown phone numbers anywhere in a data file."""
    f = []
    for pat in SECRET_PATTERNS:
        if pat.search(text):
            f.append(Finding("R20", "ERROR", name, "looks like a secret or token, remove it and use a secret store"))
            break
    if d is not None:
        ranges = [r for s in d["numbering"].values() for r in s.get("did_ranges", [])]
        for m in E164_ANYWHERE.findall(text):
            if not _in_ranges(m, ranges):
                f.append(Finding("R21", "ERROR", name, f"phone number {m} is not inside any declared fictional range"))
    return f


def run(root):
    d = load_data(root)
    findings = validate(d)
    for p in sorted(Path(root).rglob("*.yaml")):
        findings += scan_text(p.read_text(), str(p.relative_to(root)), d)
    return findings


def main(argv):
    root = argv[1] if len(argv) > 1 else "data"
    findings = run(root)
    for x in findings:
        print(x)
    errors = sum(1 for x in findings if x.severity == "ERROR")
    warns = len(findings) - errors
    print(f"\n{errors} error(s), {warns} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
