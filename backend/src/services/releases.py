from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from src.models.dataset import Dataset
from src.models.release import Release
from src.services.audit import record

PASSED = "待签复验窗口"


def version_of(run, dataset):
    """参考版本时间优先，其次计算单时间；用于乱序完成时裁决新旧窗口。"""
    return (dataset.created_at, dataset.id, run.created_at, run.id)


def stored_version(release):
    return (release.dataset_created_at, release.dataset_id, release.run_created_at, release.run_id)


def by_frame(db, frames):
    if not frames:
        return {}
    found = db.scalars(select(Release).where(Release.frame.in_(frames)))
    return {release.frame: release for release in found}


def current(db):
    return list(db.scalars(select(Release).order_by(Release.frame)))


def apply(db, run, frames, reviewer):
    """签发后接替各架当前交接窗。

    只有通过复验（待签复验窗口）且被签发的架才进入交接；旧参考版本的
    计算单不得盖回已接替的新窗。交接仅在此处发生，每个计算单只签发一次，
    计算中断重试不会重复交接。
    """
    dataset = db.get(Dataset, run.dataset_id)
    version = version_of(run, dataset)
    rows = {row["sample_id"]: row for row in run.result["rows"]}
    cards = {card["sample_id"]: card for card in run.result["cards"]}
    released = []
    for frame in frames:
        row, card = rows.get(frame), cards.get(frame)
        if row is None or card is None or row["decision"] != PASSED:
            continue
        payload = {
            "run_id": run.id, "dataset_id": dataset.id,
            "dataset_created_at": dataset.created_at, "run_created_at": run.created_at,
            "window_width": run.result["window_width"], "windows": card["windows_detail"],
            "reviewer": reviewer,
        }
        existing = db.scalar(select(Release).where(Release.frame == frame).with_for_update())
        if existing is None:
            try:
                with db.begin_nested():
                    db.add(Release(frame=frame, **payload))
                    db.flush()
            except IntegrityError:
                existing = db.scalar(select(Release).where(Release.frame == frame).with_for_update())
        if existing is not None:
            if stored_version(existing) > version:
                record(db, reviewer, "release_kept", frame[:100])
                continue
            for key, value in payload.items():
                setattr(existing, key, value)
        record(db, reviewer, "release_updated", frame[:100])
        released.append(frame)
    return released
