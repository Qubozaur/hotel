def test_admin_can_create_room(client, admin_headers):
    response = client.post(
        "/rooms", json={"name": "Orion", "capacity": 12, "floor": 3}, headers=admin_headers
    )

    assert response.status_code == 201
    assert response.json()["name"] == "Orion"
    assert response.json()["is_active"] is True


def test_regular_user_cannot_create_room(client, user_headers):
    response = client.post("/rooms", json={"name": "Orion", "capacity": 12}, headers=user_headers)

    assert response.status_code == 403


def test_room_name_must_be_unique(client, admin_headers, room):
    response = client.post("/rooms", json={"name": room.name, "capacity": 4}, headers=admin_headers)

    assert response.status_code == 409


def test_list_rooms_filters_by_capacity_and_hides_inactive(client, admin_headers):
    for name, capacity in [("Small", 4), ("Medium", 10), ("Large", 30)]:
        client.post("/rooms", json={"name": name, "capacity": capacity}, headers=admin_headers)
    large_id = next(
        r["id"] for r in client.get("/rooms", headers=admin_headers).json() if r["name"] == "Large"
    )
    client.patch(f"/rooms/{large_id}", json={"is_active": False}, headers=admin_headers)

    names = [r["name"] for r in client.get("/rooms?min_capacity=8", headers=admin_headers).json()]
    assert names == ["Medium"]

    all_names = {
        r["name"] for r in client.get("/rooms?include_inactive=true", headers=admin_headers).json()
    }
    assert all_names == {"Small", "Medium", "Large"}


def test_update_room_changes_only_sent_fields(client, admin_headers, room):
    response = client.patch(f"/rooms/{room.id}", json={"capacity": 20}, headers=admin_headers)

    assert response.status_code == 200
    assert response.json()["capacity"] == 20
    assert response.json()["name"] == room.name


def test_get_missing_room_returns_404(client, user_headers):
    assert client.get("/rooms/999", headers=user_headers).status_code == 404
