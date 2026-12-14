"""FastAPI backend: the endpoints the React screens call.

GET   /api/health                 is the backend up, which model/LLM is in use
GET   /api/labels                 the 77 query types (for the "change type" menu)
POST  /api/messages               new customer message → sorted and saved
GET   /api/messages?status=open   the inbox, newest first
GET   /api/messages/{id}          one message, its reply and its FAQ entries
PATCH /api/messages/{id}          agent corrects the query type
POST  /api/messages/{id}/draft    LLM drafts a reply (cached)
POST  /api/messages/{id}/reply    agent sends the edited reply → status "replied"
GET   /api/stats/daily            messages per type per day (stretch page)
"""

import logging
from datetime import datetime
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, StringConstraints, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .classifier import Classifier, Prediction, build_classifier
from .config import Settings, get_settings
from .db import Message, Reply, make_session_factory, utcnow
from .drafter import Drafter, build_draft_prompt, build_drafter, cached_complete, plain_text
from .faq import entries_for_label, faq_from_db, seed_faq
from .labels import LABEL_SET, LABELS, UNCLASSIFIED

logger = logging.getLogger("bankdesk")  # on Lambda these lines land in CloudWatch

CleanText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


# ---------- request and response shapes ----------


class MessageIn(BaseModel):
    text: CleanText


class LabelIn(BaseModel):
    label: str

    @field_validator("label")
    @classmethod
    def must_be_known(cls, value: str) -> str:
        if value not in LABEL_SET:
            raise ValueError("unknown query type")
        return value


class ReplyIn(BaseModel):
    final_text: CleanText


class ReplyOut(BaseModel):
    draft_text: str | None
    final_text: str | None
    sent_at: datetime | None


class MessageOut(BaseModel):
    id: int
    text: str
    created_at: datetime
    predicted_label: str
    confidence: float
    needs_review: bool
    status: Literal["open", "replied"]


class MessageDetail(MessageOut):
    reply: ReplyOut | None
    faq: list[dict]


class DraftOut(BaseModel):
    draft_text: str
    cached: bool


class DailyCount(BaseModel):
    day: str
    label: str
    count: int


def to_out(m: Message) -> MessageOut:
    return MessageOut(
        id=m.id,
        text=m.text,
        created_at=m.created_at,
        predicted_label=m.predicted_label,
        confidence=round(m.confidence, 4),
        needs_review=m.needs_review,
        status=m.status,
    )


# ---------- the app ----------


def create_app(
    settings: Settings | None = None,
    classifier: Classifier | None = None,
    drafter: Drafter | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="Bank Support Desk API")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.settings = settings
    app.state.classifier = classifier or build_classifier(settings)
    app.state.drafter = drafter or build_drafter(settings)
    app.state.sessions = make_session_factory(settings.database_url)
    with app.state.sessions() as session:
        seed_faq(session)

    def get_session(request: Request):
        with request.app.state.sessions() as session:
            yield session

    SessionDep = Annotated[Session, Depends(get_session)]

    def get_message(session: Session, message_id: int) -> Message:
        message = session.get(Message, message_id)
        if message is None:
            raise HTTPException(status_code=404, detail="message not found")
        return message

    @app.get("/api/health")
    def health(request: Request):
        return {
            "status": "ok",
            "classifier": request.app.state.classifier.name,
            "drafter": request.app.state.drafter.model_id,
        }

    @app.get("/api/labels")
    def labels() -> list[str]:
        return LABELS

    @app.post("/api/messages", status_code=201)
    def create_message(body: MessageIn, request: Request, session: SessionDep) -> MessageOut:
        try:
            prediction = request.app.state.classifier.predict(body.text)
        except Exception:
            # Model endpoint down or still waking up: keep the message and let a person sort it.
            logger.exception("classifier failed; message saved as %s", UNCLASSIFIED)
            prediction = Prediction(label=UNCLASSIFIED, confidence=0.0)
        message = Message(
            text=body.text,
            predicted_label=prediction.label,
            confidence=prediction.confidence,
            needs_review=prediction.confidence < settings.confidence_threshold,
            status="open",
        )
        session.add(message)
        session.commit()
        return to_out(message)

    @app.get("/api/messages")
    def list_messages(
        session: SessionDep,
        status: Literal["open", "replied"] | None = None,
        limit: Annotated[int, Query(ge=1, le=500)] = 200,
    ) -> list[MessageOut]:
        query = select(Message).order_by(Message.created_at.desc(), Message.id.desc()).limit(limit)
        if status:
            query = query.where(Message.status == status)
        return [to_out(m) for m in session.scalars(query)]

    @app.get("/api/messages/{message_id}")
    def message_detail(message_id: int, session: SessionDep) -> MessageDetail:
        message = get_message(session, message_id)
        reply = message.reply
        return MessageDetail(
            **to_out(message).model_dump(),
            reply=ReplyOut(draft_text=reply.draft_text, final_text=reply.final_text, sent_at=reply.sent_at)
            if reply
            else None,
            faq=entries_for_label(faq_from_db(session), message.predicted_label),
        )

    @app.patch("/api/messages/{message_id}")
    def correct_label(message_id: int, body: LabelIn, session: SessionDep) -> MessageOut:
        message = get_message(session, message_id)
        message.predicted_label = body.label
        message.needs_review = False
        session.commit()
        return to_out(message)

    @app.post("/api/messages/{message_id}/draft")
    def draft_reply(message_id: int, request: Request, session: SessionDep) -> DraftOut:
        message = get_message(session, message_id)
        faq = entries_for_label(faq_from_db(session), message.predicted_label)
        # A flagged message gets a "please tell us more" draft, not an answer from the guessed type.
        system, prompt = build_draft_prompt(message.text, message.predicted_label, faq,
                                            needs_review=message.needs_review)
        try:
            text, cached = cached_complete(session, request.app.state.drafter, system, prompt)
            # The reply box is plain text, so strip any Markdown the model wrote.
            text = plain_text(text)
        except Exception as exc:  # Bedrock down, throttled or not allowed
            # The real error (it can contain account IDs and ARNs) goes to the log, not the browser.
            logger.exception("LLM draft failed for message %s", message_id)
            raise HTTPException(
                status_code=502, detail="The reply draft could not be written. Please try again, or write the reply yourself."
            ) from exc
        reply = message.reply or Reply(message_id=message.id)
        reply.draft_text = text
        session.add(reply)
        session.commit()
        return DraftOut(draft_text=text, cached=cached)

    @app.post("/api/messages/{message_id}/reply")
    def send_reply(message_id: int, body: ReplyIn, session: SessionDep) -> MessageOut:
        message = get_message(session, message_id)
        if message.status == "replied":
            raise HTTPException(status_code=409, detail="message already replied")
        reply = message.reply or Reply(message_id=message.id)
        reply.final_text = body.final_text
        reply.sent_at = utcnow()
        message.status = "replied"
        session.add(reply)
        session.commit()
        return to_out(message)

    @app.get("/api/stats/daily")
    def daily_counts(session: SessionDep) -> list[DailyCount]:
        day = func.date(Message.created_at)
        rows = session.execute(
            select(day, Message.predicted_label, func.count())
            .group_by(day, Message.predicted_label)
            .order_by(day, Message.predicted_label)
        )
        return [DailyCount(day=str(d), label=label, count=n) for d, label, n in rows]

    return app