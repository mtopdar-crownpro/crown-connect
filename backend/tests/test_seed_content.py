from sqlalchemy import func, select

from app.models.content import ContentItem, Event, LearningVideo
from app.seed_content import seed_content


def test_sample_content_is_labelled_public_and_repeatable(client, db):
    for _ in range(2):
        seed_content(db)
        db.commit()
    for path, model in (("content", ContentItem), ("events", Event), ("learning", LearningVideo)):
        items = client.get(f"/v1/{path}").json()["items"]
        assert len(items) == db.scalar(select(func.count()).select_from(model)) >= 3
        assert all(i["title"].startswith("[SAMPLE]") for i in items)
        for i in items:
            urls = [v for k, v in i.items() if k.endswith("_url") and v]
            assert all(".example.com/" in u for u in urls)


def test_reseeding_does_not_restore_removed_samples(client, db, desk):
    seed_content(db)
    db.commit()
    id_ = client.get("/v1/content").json()["items"][0]["id"]
    desk.unpublish("content", id_)
    seed_content(db)
    db.commit()
    assert client.get(f"/v1/content/{id_}").status_code == 404
