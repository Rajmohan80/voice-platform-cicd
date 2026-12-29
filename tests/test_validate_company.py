import copy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

import validate_company as vc  # noqa: E402


@pytest.fixture()
def data():
    return vc.load_data(ROOT / "data")


def rules(findings, severity="ERROR"):
    return {x.rule for x in findings if x.severity == severity}


def test_demo_data_has_no_errors(data):
    assert rules(vc.validate(data)) == set()


def test_demo_data_files_pass_scan():
    assert not [x for x in vc.run(ROOT / "data") if x.severity == "ERROR"]


def test_planned_flows_are_warnings(data):
    assert "R11" in rules(vc.validate(data), "WARN")


# ---- the "add a new queue" request ----------------------------------------

def test_valid_new_queue_passes(data):
    data["teams"].append({"name": "TR_US1_Billing_Team", "site": "US1"})
    data["queues"].append({
        "name": "TR_US1_Billing_Q", "site": "US1",
        "routing": "longest_available_agent",
        "teams": ["TR_US1_Support_Team"],
        "slo": {"answer_within_seconds": 45, "target_pct": 75},
    })
    assert rules(vc.validate(data)) == set()


def test_new_queue_with_bad_name_is_rejected(data):
    data["queues"].append({
        "name": "Billing-Queue", "site": "US1",
        "teams": ["TR_US1_Support_Team"],
        "slo": {"answer_within_seconds": 30, "target_pct": 80},
    })
    assert "R01" in rules(vc.validate(data))


def test_new_queue_without_slo_is_rejected(data):
    data["queues"].append({"name": "TR_US1_Billing_Q", "site": "US1",
                           "teams": ["TR_US1_Support_Team"]})
    assert "R15" in rules(vc.validate(data))


def test_new_queue_with_team_from_other_site_is_rejected(data):
    data["queues"].append({
        "name": "TR_US1_Billing_Q", "site": "US1",
        "teams": ["TR_LON_Support_Team"],
        "slo": {"answer_within_seconds": 30, "target_pct": 80},
    })
    assert "R09" in rules(vc.validate(data))


# ---- one mutation per rule --------------------------------------------------

def m_bad_name(d):
    d["queues"][0]["name"] = "Support-Queue"


def m_unknown_site(d):
    d["queues"][0]["site"] = "XXX"


def m_duplicate_name(d):
    d["queues"].append(copy.deepcopy(d["queues"][0]))


def m_bad_e164(d):
    d["numbers"][2]["did"] = "442079460101"


def m_did_out_of_range(d):
    d["numbers"][2]["did"] = "+442079469999"


def m_duplicate_did(d):
    d["numbers"].append(copy.deepcopy(d["numbers"][2]))


def m_extension_out_of_range(d):
    d["users"][0]["extension"] = 1500


def m_extension_duplicate(d):
    d["users"][1]["extension"] = d["users"][0]["extension"]


def m_agent_other_site_team(d):
    d["agents"][0]["teams"] = ["TR_LON_Support_Team"]


def m_agent_no_user(d):
    d["agents"][0]["user"] = "ghost"


def m_queue_without_teams(d):
    d["queues"][0]["teams"] = []


def m_team_without_agents(d):
    d["agents"][0]["teams"] = []


def m_entry_point_missing_flow(d):
    d["entry_points"][0]["flow"] = "TR_US1_Nope_Flow"


def m_entry_point_did_not_in_inventory(d):
    d["entry_points"][2]["dids"] = ["+442079460111"]


def m_entry_point_without_did(d):
    d["entry_points"][2]["dids"] = []


def m_hours_wrong_timezone(d):
    d["business_hours"][1]["timezone"] = "America/New_York"


def m_hours_open_after_close(d):
    d["business_hours"][0]["schedule"][0]["open"] = "18:00"


def m_slo_out_of_range(d):
    d["queues"][0]["slo"]["answer_within_seconds"] = 500


def m_too_many_sandbox_agents(d):
    d["users"].append({"id": "user3", "display_name": "User3", "site": "US1", "extension": 1003})
    d["agents"].append({"user": "user3", "site": "US1", "teams": ["TR_US1_Support_Team"]})


@pytest.mark.parametrize("mutation, rule", [
    (m_bad_name, "R01"),
    (m_unknown_site, "R02"),
    (m_duplicate_name, "R03"),
    (m_bad_e164, "R04"),
    (m_did_out_of_range, "R05"),
    (m_duplicate_did, "R06"),
    (m_extension_out_of_range, "R07"),
    (m_extension_duplicate, "R07"),
    (m_agent_other_site_team, "R08"),
    (m_agent_no_user, "R08"),
    (m_queue_without_teams, "R10"),
    (m_team_without_agents, "R10"),
    (m_entry_point_missing_flow, "R11"),
    (m_entry_point_did_not_in_inventory, "R12"),
    (m_entry_point_without_did, "R12"),
    (m_hours_wrong_timezone, "R14"),
    (m_hours_open_after_close, "R14"),
    (m_slo_out_of_range, "R15"),
    (m_too_many_sandbox_agents, "R16"),
])
def test_rule_catches_mutation(data, mutation, rule):
    mutation(data)
    assert rule in rules(vc.validate(data))


def test_secret_in_file_is_caught(data):
    fake = "token: " + "gh" + "o_" + "A" * 30
    assert "R20" in rules(vc.scan_text(fake, "x.yaml", data))


def test_unknown_phone_number_in_file_is_caught(data):
    assert "R21" in rules(vc.scan_text("# call +14155552671", "x.yaml", data))


def test_fictional_number_in_file_is_allowed(data):
    assert rules(vc.scan_text("did: '+12025550101'", "x.yaml", data)) == set()
