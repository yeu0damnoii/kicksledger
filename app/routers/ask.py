"""POST /ask: answer a question about the shop with AI-written SQL.

The steps live in app/ask_pipeline.py; this route only checks the input and
turns model failures into HTTP errors.
"""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.ai_client import AIUnavailable
from app.ask_pipeline import Answer, BadReply, answer_question

router = APIRouter(prefix="/ask", tags=["ask"])


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=300)


@router.post("", response_model=Answer)
def ask(body: AskIn, request: Request):
    state = request.app.state
    if state.ai_client is None:
        raise HTTPException(503, "Chưa cấu hình trợ lý AI trên máy chủ.")
    try:
        return answer_question(body.question.strip(), state.ai_client, state.pool,
                               state.ai_pool)
    except AIUnavailable as error:
        raise HTTPException(503, "Trợ lý AI đang không trả lời, thử lại sau.") from error
    except BadReply as error:
        raise HTTPException(502, "Trợ lý AI trả lời sai định dạng, thử hỏi lại.") from error
