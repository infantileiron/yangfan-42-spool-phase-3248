from fastapi import APIRouter, HTTPException

from src.config.settings import Session
from src.constants.workflow import Decision, Stage
from src.schemas.resources import release_view
from src.services import releases
from src.services.reviews import lookup
from src.services.runs import require

router = APIRouter()


@router.get("/domain/spool-recheck/{run_id}", summary="读取绕线架相位复验和签发工位")
def spool_recheck(run_id: str):
    with Session() as db:
        run = require(db, run_id)
        if run.status != Stage.SUCCEEDED.value or run.result is None:
            raise HTTPException(409, "计算完成后才能读取落纱相位复验单。")
        result = run.result
        review = lookup(db, run_id)
        authorized = set(review.samples) if review and review.decision == Decision.APPROVE.value else set()
        # 新窗通过复验并签发前，交接仍以注册表中上次签发的窗口为准。
        handed_off = releases.by_frame(db, [card["sample_id"] for card in result["cards"]])
        cards = [{
            **card,
            "released": card["decision"] == "待签复验窗口" and card["sample_id"] in authorized,
            "current_release": release_view(handed_off[card["sample_id"]]) if card["sample_id"] in handed_off else None,
        } for card in result["cards"]]
        return {"run_id": run.id, "rows": result["rows"], "window_width": result["window_width"], "frame_cards": cards}
