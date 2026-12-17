"""DL-178: the owner rates a reply 👍/👎 (a 👎 may say why); the rating is kept with the reply, a backup carries it,
and only replies can be rated. Real app over HTTP."""
from __future__ import annotations

import asyncio

from backup_fixture import BackupFixture

from app.domain.models.enums import MessageRole


def test_rating_kept_with_reply(api):
    api.setup_owner()
    instance = BackupFixture(api)
    store = instance.container.conversation

    async def chat() -> None:
        assert (await store.add("q1", MessageRole.USER, "how much on groceries?")).is_success
        assert (await store.add("r1", MessageRole.ASSISTANT, "You spent 42,10 €.")).is_success
    asyncio.run(chat())

    def rate(message_id: str, body: dict) -> dict:
        response = instance.client.put(f"/api/messages/{message_id}/rating", json=body)
        return {"status": response.status_code, **(response.json() if response.status_code == 200 else {})}

    def shown() -> dict:
        reply = next(m for m in instance.client.get("/api/messages").json()["messages"] if m["id"] == "r1")
        return {"rating": reply["rating"], "rating_reason": reply["rating_reason"]}

    assert rate("r1", {"rating": -1, "reason": "wrong_figure"})["rating_reason"] == "wrong_figure"
    assert shown() == {"rating": -1, "rating_reason": "wrong_figure"}
    rate("r1", {"rating": 1})
    assert shown() == {"rating": 1, "rating_reason": None}       # 👍 drops the 👎's reason

    assert rate("q1", {"rating": 1})["status"] == 404               # the owner's own message is not rated
    assert rate("r1", {"rating": 1, "reason": "wrong_figure"})["status"] == 422   # a reason goes only with 👎
    assert rate("r1", {"rating": -1, "reason": "made_up"})["status"] == 422
    assert rate("r1", {"rating": 5})["status"] == 422

    backup = instance.backup()
    rate("r1", {"rating": None})
    assert shown() == {"rating": None, "rating_reason": None}      # cleared
    prepared = instance.prepare(backup)
    assert prepared.status_code == 200, prepared.text
    assert instance.client.post(f"/api/restore/{prepared.json()['id']}/confirm",
                                json={"confirm": "RESTORE"}).status_code == 200
    assert shown() == {"rating": 1, "rating_reason": None}          # the backup carried it
