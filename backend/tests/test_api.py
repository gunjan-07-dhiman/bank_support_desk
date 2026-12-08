"""The whole agent journey through the API: message in → sorted → draft → send."""

from datetime import datetime, timezone


def make_message(client, text="My new card still hasn't arrived, it's been a week."):
    response = client.post("/api/messages", json={"text": text})
    assert response.status_code == 201, response.text
    return response.json()


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_new_message_is_classified_and_saved_as_open(client, classifier):
    classifier.label = "card_arrival"
    classifier.confidence = 0.93

    msg = make_message(client)

    assert msg["predicted_label"] == "card_arrival"
    assert msg["confidence"] == 0.93
    assert msg["status"] == "open"
    assert msg["needs_review"] is False
    assert client.get(f"/api/messages/{msg['id']}").json()["text"].startswith("My new card")


def test_unsure_message_is_flagged_for_a_person(client, classifier):
    classifier.confidence = 0.31  # below the 0.5 threshold

    msg = make_message(client)

    assert msg["needs_review"] is True


def test_message_is_kept_for_a_person_when_the_model_is_down(client, classifier):
    classifier.error = TimeoutError("SageMaker endpoint did not answer")

    msg = make_message(client)

    assert msg["predicted_label"] == "unclassified"
    assert msg["confidence"] == 0.0
    assert msg["needs_review"] is True
    assert msg["status"] == "open"
    # The agent then picks the type by hand.
    fixed = client.patch(f"/api/messages/{msg['id']}", json={"label": "card_arrival"}).json()
    assert fixed["predicted_label"] == "card_arrival"


def test_empty_message_is_rejected(client):
    assert client.post("/api/messages", json={"text": "   "}).status_code == 422


def test_inbox_lists_newest_first_and_filters_by_status(client):
    first = make_message(client, "first message")
    second = make_message(client, "second message")
    client.post(f"/api/messages/{first['id']}/reply", json={"final_text": "Done."})

    all_ids = [m["id"] for m in client.get("/api/messages").json()]
    open_ids = [m["id"] for m in client.get("/api/messages?status=open").json()]
    replied_ids = [m["id"] for m in client.get("/api/messages?status=replied").json()]

    assert all_ids == [second["id"], first["id"]]
    assert open_ids == [second["id"]]
    assert replied_ids == [first["id"]]


def test_inbox_limit_must_be_sensible(client):
    assert client.get("/api/messages?limit=0").status_code == 422
    assert client.get("/api/messages?limit=1000").status_code == 422
    assert client.get("/api/messages?limit=10").status_code == 200


def test_agent_can_correct_the_label(client, classifier):
    classifier.confidence = 0.2
    msg = make_message(client)

    response = client.patch(f"/api/messages/{msg['id']}", json={"label": "lost_or_stolen_card"})

    assert response.status_code == 200
    assert response.json()["predicted_label"] == "lost_or_stolen_card"
    assert response.json()["needs_review"] is False


def test_unknown_label_is_rejected(client):
    msg = make_message(client)
    response = client.patch(f"/api/messages/{msg['id']}", json={"label": "not_a_real_label"})
    assert response.status_code == 422


def test_draft_uses_the_faq_for_the_predicted_type(client, classifier, drafter):
    classifier.label = "card_arrival"
    msg = make_message(client)

    response = client.post(f"/api/messages/{msg['id']}/draft")

    assert response.status_code == 200
    assert response.json()["draft_text"] == "Draft reply number 1"
    system, prompt = drafter.calls[0]
    assert "When will my card arrive" in prompt  # the matching FAQ entry
    assert "identity" not in prompt.lower()  # FAQ entries for other types are left out
    assert msg["text"] in prompt


def test_same_draft_is_not_sent_to_the_llm_twice(client, drafter):
    msg = make_message(client)

    first = client.post(f"/api/messages/{msg['id']}/draft").json()
    second = client.post(f"/api/messages/{msg['id']}/draft").json()

    assert len(drafter.calls) == 1
    assert first["cached"] is False
    assert second["cached"] is True
    assert second["draft_text"] == first["draft_text"]


def test_sending_a_reply_marks_the_message_replied(client):
    msg = make_message(client)
    client.post(f"/api/messages/{msg['id']}/draft")

    response = client.post(
        f"/api/messages/{msg['id']}/reply", json={"final_text": "Edited by the agent."}
    )

    assert response.status_code == 200
    detail = client.get(f"/api/messages/{msg['id']}").json()
    assert detail["status"] == "replied"
    assert detail["reply"]["final_text"] == "Edited by the agent."
    assert detail["reply"]["draft_text"] == "Draft reply number 1"
    assert detail["reply"]["sent_at"] is not None


def test_empty_reply_cannot_be_sent(client):
    msg = make_message(client)
    response = client.post(f"/api/messages/{msg['id']}/reply", json={"final_text": " "})
    assert response.status_code == 422


def test_a_message_cannot_be_replied_to_twice(client):
    msg = make_message(client)
    client.post(f"/api/messages/{msg['id']}/reply", json={"final_text": "First."})
    response = client.post(f"/api/messages/{msg['id']}/reply", json={"final_text": "Second."})
    assert response.status_code == 409


def test_missing_message_returns_404(client):
    assert client.get("/api/messages/999").status_code == 404
    assert client.post("/api/messages/999/draft").status_code == 404


def test_daily_counts_by_type(client, classifier):
    classifier.label = "card_arrival"
    make_message(client)
    make_message(client)
    classifier.label = "failed_transfer"
    make_message(client)

    rows = client.get("/api/stats/daily").json()

    today = datetime.now(timezone.utc).date().isoformat()
    counts = {(r["day"], r["label"]): r["count"] for r in rows}
    assert counts == {(today, "card_arrival"): 2, (today, "failed_transfer"): 1}


def test_labels_endpoint_lists_all_77_types(client):
    labels = client.get("/api/labels").json()
    assert len(labels) == 77
    assert "card_arrival" in labels


def test_llm_failure_gives_a_clean_error_without_aws_details(client, drafter):
    def broken(system, prompt):
        raise RuntimeError("AccessDenied: arn:aws:iam::123456789012:role/bank-desk-lambda-role")

    drafter.complete = broken
    msg = make_message(client)

    response = client.post(f"/api/messages/{msg['id']}/draft")

    assert response.status_code == 502
    assert "123456789012" not in response.text  # account details stay in the server log
    assert "try again" in response.json()["detail"].lower()
