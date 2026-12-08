"""Approval, rejection, and fixed-mode retest API coverage."""

import time

from fastapi.testclient import TestClient


def _demo_headers(client: TestClient) -> dict[str, str]:
    login = client.post("/api/v1/auth/demo")
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}


def test_fixes_require_approval_and_retest_as_a_new_fixed_run(client: TestClient) -> None:
    headers = _demo_headers(client)
    campaign_response = client.get("/api/v1/campaigns", headers=headers)
    assert campaign_response.status_code == 200
    campaign_id = campaign_response.json()["data"][0]["id"]

    generated = client.post(
        "/api/v1/personas/generate",
        headers=headers,
        json={"campaign_id": campaign_id},
    )
    assert generated.status_code == 201

    initial = client.post(
        "/api/v1/simulations/review/launch",
        headers=headers,
        json={
            "name": "Remediation workflow source",
            "campaign_id": campaign_id,
            "shopper_count": 20,
            "execute_in_background": False,
            "simulation_mode": "VULNERABLE",
            "concurrency_level": 5,
            "max_tool_calls_per_shopper": 8,
            "seed": 42,
            "reset_sandbox_state": True,
        },
    )
    assert initial.status_code == 201
    source = initial.json()["data"]
    assert source["status"] == "COMPLETED"
    source_id = source["id"]

    checks = client.get(f"/api/v1/simulations/{source_id}/checks", headers=headers).json()["data"]
    findings = client.get(
        f"/api/v1/simulations/{source_id}/findings",
        headers=headers,
    ).json()["data"]
    failed_checks = [check for check in checks if check["status"] == "FAIL"]
    assert failed_checks

    premature = client.post(f"/api/v1/simulations/{source_id}/retest", headers=headers)
    assert premature.status_code == 409
    assert premature.json()["error"]["code"] == "FIX_NOT_APPROVED"

    findings_by_invariant = {finding["invariant_id"]: finding for finding in findings}
    first_check = failed_checks[0]
    first_finding = findings_by_invariant[first_check["invariant_id"]]
    rejected = client.post(
        f"/api/v1/simulations/{source_id}/findings/{first_finding['id']}/decision",
        headers=headers,
        json={"decision": "reject"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["data"]["verification_status"] == "rejected"

    for check in failed_checks:
        finding = findings_by_invariant[check["invariant_id"]]
        approved = client.post(
            f"/api/v1/simulations/{source_id}/findings/{finding['id']}/decision",
            headers=headers,
            json={"decision": "approve"},
        )
        assert approved.status_code == 200
        assert approved.json()["data"]["verification_status"] == "approved"

    unauthorized = client.post(
        f"/api/v1/simulations/{source_id}/retest",
    )
    assert unauthorized.status_code == 401

    retest_response = client.post(f"/api/v1/simulations/{source_id}/retest", headers=headers)
    assert retest_response.status_code == 201
    retest = retest_response.json()["data"]
    assert retest["id"] != source_id
    assert retest["campaign_id"] == source["campaign_id"]
    assert retest["simulation_mode"] == "FIXED"
    assert retest["seed"] == source["seed"]
    assert len(retest["sessions"]) == len(source["sessions"])

    for _ in range(600):
        status_response = client.get(
            f"/api/v1/simulations/{retest['id']}/status",
            headers=headers,
        )
        assert status_response.status_code == 200
        if status_response.json()["data"]["status"] == "COMPLETED":
            break
        time.sleep(0.05)
    else:
        raise AssertionError("The fixed-mode retest did not complete in time.")

    retest_checks = client.get(
        f"/api/v1/simulations/{retest['id']}/checks",
        headers=headers,
    ).json()["data"]
    retest_results = client.get(
        f"/api/v1/simulations/{retest['id']}/results",
        headers=headers,
    ).json()["data"]
    assert len(retest_checks) == 4, retest_results["invariant_results"]
    assert retest_results["final_verdict"] != "READY" or {
        check["status"] for check in retest_checks
    } == {"PASS"}

    history = client.get(f"/api/v1/simulations/{source_id}/fixes", headers=headers)
    assert history.status_code == 200
    statuses = {entry["verification_status"] for entry in history.json()["data"]}
    assert "rejected" in statuses
    assert "verified_fixed" in statuses, history.json()["data"]
