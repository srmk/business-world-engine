"""Tests for backend validation and launch gating in the simulation review flow."""

from fastapi.testclient import TestClient


def _demo_headers(client: TestClient) -> dict[str, str]:
    response = client.post("/api/v1/auth/demo")
    assert response.status_code == 200
    token = response.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_review_launch_requires_valid_saved_inputs(client: TestClient) -> None:
    unauthenticated_list = client.get("/api/v1/simulations")
    assert unauthenticated_list.status_code == 401

    headers = _demo_headers(client)
    before_invalid_launch = client.get("/api/v1/simulations", headers=headers)
    assert before_invalid_launch.status_code == 200
    campaigns_response = client.get("/api/v1/campaigns", headers=headers)
    assert campaigns_response.status_code == 200
    campaign = campaigns_response.json()["data"][0]
    campaign_id = campaign["id"]

    unauthenticated = client.post(
        "/api/v1/simulations/review/validate",
        json={"campaign_id": campaign_id},
    )
    assert unauthenticated.status_code == 401

    invalid_launch = client.post(
        "/api/v1/simulations/review/launch",
        headers=headers,
        json={
            "name": "Invalid review attempt",
            "campaign_id": "not-a-saved-campaign",
            "shopper_count": 20,
            "execute_in_background": True,
            "simulation_mode": "VULNERABLE",
        },
    )
    assert invalid_launch.status_code == 422
    assert invalid_launch.json()["error"]["code"] == "SIMULATION_REVIEW_INVALID"
    assert (
        client.get("/api/v1/simulations", headers=headers).json()["data"]
        == before_invalid_launch.json()["data"]
    )

    generated = client.post(
        "/api/v1/personas/generate",
        headers=headers,
        json={"campaign_id": campaign_id},
    )
    assert generated.status_code == 201
    assert generated.json()["data"]["shoppers_count"] == 20

    validation = client.post(
        "/api/v1/simulations/review/validate",
        headers=headers,
        json={"campaign_id": campaign_id},
    )
    assert validation.status_code == 200
    validation_data = validation.json()["data"]
    assert validation_data["configuration_valid"] is True, validation_data["errors"]
    assert validation_data["product_count"] == 20
    assert validation_data["expected_shopper_count"] == 20
    assert validation_data["active_shopper_count"] == 20
    assert validation_data["channel_distribution"] == {
        "ecommerce": 10,
        "physical_store": 10,
    }

    launched = client.post(
        "/api/v1/simulations/review/launch",
        headers=headers,
        json={
            "name": "Validated Weekend Sale simulation",
            "campaign_id": campaign_id,
            "shopper_count": 20,
            "execute_in_background": True,
            "simulation_mode": "VULNERABLE",
            "concurrency_level": 5,
            "max_tool_calls_per_shopper": 8,
            "seed": 42,
            "reset_sandbox_state": False,
        },
    )
    assert launched.status_code == 201
    assert launched.json()["data"]["campaign_id"] == campaign_id
    assert launched.json()["data"]["id"]
