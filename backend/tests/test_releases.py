"""签发接替、乱序保护与当前交接窗。"""
from datetime import datetime

import pytest
from fastapi import HTTPException

from src.business.routes import spool_recheck
from src.config.settings import Session
from src.constants.workflow import Decision, Stage
from src.models.audit import Event
from src.models.dataset import Dataset
from src.models.release import Release
from src.models.review import Review
from src.models.run import Run
from src.schemas.requests import ReviewRequest
from src.services import exports, reviews
from src.services.releases import current

REVIEWER = "reviewer@demo.local"


def make_dataset(db, name, created_at):
    item = Dataset(name=name, checksum=name.encode().hex(), rows=[], author="test")
    item.created_at = created_at
    db.add(item)
    db.flush()
    return item


def make_run(db, dataset, created_at, windows, frame="PH-T1", decision="待签复验窗口"):
    run = Run(
        dataset_id=dataset.id, label="复验", parameter=42.0, actor="analyst@demo.local",
        status=Stage.SUCCEEDED.value,
        result={
            "rows": [{"sample_id": frame, "decision": decision, "mass": 0.9}],
            "cards": [{"sample_id": frame, "decision": decision, "windows_detail": windows}],
            "window_width": 42.0,
        },
    )
    run.created_at = created_at
    db.add(run)
    db.flush()
    return run


def window(center):
    return {
        "center_deg": center, "start_deg": (center - 21) % 360, "end_deg": (center + 21) % 360,
        "wraps_zero": False, "mass": 0.9,
    }


def sign(run_id, samples=("PH-T1",)):
    body = ReviewRequest(decision=Decision.APPROVE, samples=list(samples), note="同意签发")
    return reviews.sign(run_id, body, REVIEWER)


def releases_now():
    with Session() as db:
        return {release.frame: release for release in current(db)}


def test_signed_windows_take_over_only_after_review():
    with Session.begin() as db:
        old = make_dataset(db, "v1", datetime(2026, 11, 29, 8))
        new = make_dataset(db, "v2", datetime(2026, 11, 30, 8))
        run_old = make_run(db, old, datetime(2026, 11, 29, 9), [window(100)])
        run_new = make_run(db, new, datetime(2026, 11, 30, 9), [window(200)])
    sign(run_old.id)

    # 新窗尚未签发：复验检查与交接导出仍给上次签发的窗。
    cards = spool_recheck(run_new.id)["frame_cards"]
    assert cards[0]["released"] is False
    assert cards[0]["current_release"]["windows"][0]["center_deg"] == 100
    assert cards[0]["current_release"]["run_id"] == run_old.id
    assert "100" in exports.current_handoff().body.decode()

    # 签发后新窗接替。
    sign(run_new.id)
    cards = spool_recheck(run_new.id)["frame_cards"]
    assert cards[0]["released"] is True
    assert cards[0]["current_release"]["windows"][0]["center_deg"] == 200
    handoff = exports.current_handoff().body.decode()
    assert "200" in handoff and "100" not in handoff


def test_stale_reference_version_cannot_overwrite_newer_windows():
    with Session.begin() as db:
        old = make_dataset(db, "v1", datetime(2026, 11, 29, 8))
        new = make_dataset(db, "v2", datetime(2026, 11, 30, 8))
        run_new = make_run(db, new, datetime(2026, 11, 30, 9), [window(200)])
        # 旧参考版本的计算单更晚完成，也不能盖回已接替的新窗。
        run_old = make_run(db, old, datetime(2026, 11, 30, 10), [window(100)])
    sign(run_new.id)
    sign(run_old.id)

    release = releases_now()["PH-T1"]
    assert release.run_id == run_new.id
    assert release.windows[0]["center_deg"] == 200
    with Session() as db:
        actions = [event.action for event in db.query(Event).all()]
    assert actions.count("release_updated") == 1
    assert actions.count("release_kept") == 1


def test_failed_recheck_windows_never_enter_handoff():
    with Session.begin() as db:
        dataset = make_dataset(db, "v1", datetime(2026, 11, 29, 8))
        run = make_run(db, dataset, datetime(2026, 11, 29, 9), [window(100)], decision="复验故障组")
    sign(run.id)
    assert releases_now() == {}
    assert spool_recheck(run.id)["frame_cards"][0]["current_release"] is None


def test_interrupted_retry_does_not_hand_off_twice():
    with Session.begin() as db:
        dataset = make_dataset(db, "v1", datetime(2026, 11, 29, 8))
        run = make_run(db, dataset, datetime(2026, 11, 29, 9), [window(100)])
    sign(run.id)
    with pytest.raises(HTTPException) as excinfo:
        sign(run.id)
    assert excinfo.value.status_code == 409

    with Session() as db:
        assert db.query(Release).count() == 1
        assert db.query(Review).count() == 1
        actions = [event.action for event in db.query(Event).all()]
    assert actions.count("release_updated") == 1
    assert actions.count("review_approve") == 1
