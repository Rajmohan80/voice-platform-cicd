"""Pass/fail check of call results against simple SLO targets."""

def check_slo(results, min_success_rate=0.95, max_setup_seconds=3.0):
    """results: list of dicts like {"ok": True, "setup_seconds": 1.2}"""
    if not results:
        return {"passed": False, "reason": "no results"}
    total = len(results)
    ok = sum(1 for r in results if r["ok"])
    rate = ok / total
    slowest = max(r["setup_seconds"] for r in results)
    passed = rate >= min_success_rate and slowest <= max_setup_seconds
    return {
        "passed": passed,
        "success_rate": rate,
        "slowest_setup_seconds": slowest,
    }