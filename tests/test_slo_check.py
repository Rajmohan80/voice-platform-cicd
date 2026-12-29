import sys

sys.path.insert(0, "python")
from slo_check import check_slo  # noqa: E402

def test_passes_when_all_good():
    results = [{"ok": True, "setup_seconds": 1.0}] * 20
    assert check_slo(results)["passed"] is True

def test_fails_on_low_success_rate():
    results = [{"ok": True, "setup_seconds": 1.0}] * 9
    results.append({"ok": False, "setup_seconds": 1.0})
    assert check_slo(results)["passed"] is False

def test_fails_on_slow_setup():
    results = [{"ok": True, "setup_seconds": 5.0}]
    assert check_slo(results)["passed"] is False

def test_fails_on_no_results():
    assert check_slo([])["passed"] is False