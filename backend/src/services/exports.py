from fastapi import HTTPException
from fastapi.responses import FileResponse, Response

from src.business.profile import PROFILE
from src.config.settings import ARTIFACTS, Session
from src.constants.workflow import Decision
from src.schemas.resources import release_view
from src.services import releases, reviews, runs
from src.utils.csv_data import render_csv

HANDOFF_KEYS = [
    "frame", "window", "center_deg", "start_deg", "end_deg", "wraps_zero",
    "mass", "window_width", "run_id", "reviewer", "released_at",
]


def result_keys():
    return [column["key"] for column in PROFILE["result_columns"]]


def download(run_id):
    with Session() as db:
        run = runs.require(db, run_id)
        if not run.artifact:
            raise HTTPException(409, "计算完成后才能导出。")
        path = ARTIFACTS / run.artifact
        if not path.is_file():
            raise HTTPException(409, "找不到导出产物，请创建新的计算单。")
        return FileResponse(path, media_type="text/csv; charset=utf-8", filename=f"{run_id}-analysis.csv")


def signed_download(run_id):
    with Session() as db:
        run = runs.require(db, run_id)
        review = reviews.lookup(db, run_id)
        if review is None or review.decision != Decision.APPROVE.value:
            raise HTTPException(409, "复核员签发后才能下载交接单。")
        selected = set(review.samples)
        rows = [
            {**row, "reviewer": review.reviewer, "review_note": review.note}
            for row in run.result["rows"] if row["sample_id"] in selected
        ]
        contents = render_csv(rows, result_keys() + ["reviewer", "review_note"], protect=True)
        return Response(
            "\ufeff" + contents,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{run_id}-handoff.csv"'},
        )


def current_handoff():
    """\u53f0\u67b6\u73ed\u5f53\u524d\u751f\u6548\u7684\u4ea4\u63a5\u7a97\uff1a\u5404\u67b6\u6700\u8fd1\u4e00\u6b21\u7b7e\u53d1\u63a5\u66ff\u7684\u7a97\u53e3\u3002"""
    with Session() as db:
        rows = []
        for release in releases.current(db):
            view = release_view(release)
            for index, window in enumerate(view["windows"], start=1):
                rows.append({
                    "frame": view["frame"], "window": index,
                    "center_deg": window["center_deg"], "start_deg": window["start_deg"],
                    "end_deg": window["end_deg"], "wraps_zero": window["wraps_zero"],
                    "mass": window["mass"], "window_width": view["window_width"],
                    "run_id": view["run_id"], "reviewer": view["reviewer"],
                    "released_at": view["released_at"],
                })
        return Response(
            "\ufeff" + render_csv(rows, HANDOFF_KEYS, protect=True),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="handoff-current.csv"'},
        )
