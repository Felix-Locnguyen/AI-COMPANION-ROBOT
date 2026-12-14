import asyncio
import json
import time
from typing import AsyncIterator

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.crypto import KeyCryptoError
from app.core.errors import ModelUnavailableError, NotFoundError
from app.models import (
    AiModel,
    AiProvider,
    Conversation,
    ConversationSetting,
    Message,
    UsageLog,
    User,
)
from app.schemas.chat import ChatRequest, ChatResponse, SourceOut
from app.services import fallback_brain, key_service, prompts
from app.services.providers import factory
from app.services.providers.base import ProviderError, ReplyExtractor
from app.services.tools import ToolExecutor
from app.services.tools.web import FETCH_PAGE_SPEC, WEB_SEARCH_SPEC, fetch_page, web_search


def _build_tool_executor() -> ToolExecutor:
    """Tool mặc định của AI Cube — Phase 2: web_search + fetch_page (§2)."""
    return ToolExecutor(
        [WEB_SEARCH_SPEC, FETCH_PAGE_SPEC],
        {"web_search": web_search, "fetch_page": fetch_page},
    )


def _extract_sources(executor: ToolExecutor) -> list[SourceOut]:
    """Nguồn từ lượt web_search MỚI NHẤT (log đã ghi §4) → UI hiển thị link (§2)."""
    for call in reversed(executor.calls):
        if call.name != "web_search" or not call.ok:
            continue
        try:
            data = json.loads(call.result)
        except json.JSONDecodeError:
            continue
        sources: list[SourceOut] = []
        seen: set[str] = set()
        for item in data.get("results") or []:
            url = item.get("url") or ""
            if url and url not in seen:
                seen.add(url)
                sources.append(SourceOut(title=item.get("title") or url, url=url))
        if sources:
            return sources[:5]
    return []


async def prepare(db: Session, request: ChatRequest, user: User) -> dict:
    """Bước 1–3: validate → phiên chat → key → lưu tin user → history.

    Ném ValueError (→422) / NotFoundError (→404) TRƯỚC khi stream bắt đầu —
    dùng được cho cả endpoint stream (lỗi phải ra trước khi gửi header).
    """
    text = request.clean_message()   # ValueError → api/chat.py chuyển thành 422

    # 1. Lấy hoặc tạo phiên chat và settings mặc định
    conversation = _get_or_create_conversation(db, request.conversation_id, user)
    setting = conversation.settings
    model = setting.model

    # 1b. Key API cho provider — đọc TRƯỚC khi lưu tin nhắn (sau commit sẽ không
    #     query lại → không giữ connection trong lúc chờ AI). Lỗi giải mã → key_error,
    #     bước stream sẽ chuyển sang fallback.
    provider_name = model.provider.name
    try:
        api_key = key_service.resolve_key(db, user, provider_name)
        key_error = None
    except KeyCryptoError as e:
        api_key, key_error = None, f"Lỗi giải mã API key: {e}"

    # 2. Lưu tin user, commit — kết thúc transaction trước khi chờ AI
    db.add(Message(
        conversation_id=conversation.id,
        role="user",
        content=text,
        input_source=request.input_source,   # 'voice' | 'text' (AI Cube Pha 1)
    ))
    db.commit()

    # 3. history_limit tin gần nhất, bỏ cặp đã trả lời bằng fallback,
    #    luôn kết thúc bằng tin nhắn hiện tại
    history = _build_history(db, conversation.id, setting.history_limit, text)
    db.commit()   # đọc xong → thả connection trước khi chờ AI (đúng đặc tả)

    return {
        "text": text,
        "conversation": conversation,
        "setting": setting,
        "model": model,
        "provider_name": provider_name,
        "api_key": api_key,
        "key_error": key_error,
        "history": history,
        "user": user,
    }


async def send_message_stream(db: Session, prepared: dict) -> AsyncIterator[dict]:
    """Pipeline chat (S4): yield {"type":"delta","text":...}* rồi ĐÚNG MỘT
    {"type":"done","data":ChatResponse}. Mọi lỗi đều resolve inside done
    (fallback hoặc partial-finalize) — không có event error riêng.
    """
    text = prepared["text"]
    conversation = prepared["conversation"]
    setting = prepared["setting"]
    model = prepared["model"]
    user = prepared["user"]

    # 4. Chọn provider qua factory, stream CÓ tool (web_search/fetch_page)
    executor = _build_tool_executor()
    system_prompt = prompts.build_system_prompt(setting.system_prompt, with_tools=True)
    extractor = ReplyExtractor()
    started = time.monotonic()
    error_message: str | None = None
    total_timeout = get_settings().ai_total_timeout_seconds

    try:
        if prepared["key_error"]:
            raise ProviderError(prepared["key_error"])   # lỗi giải mã key → fallback
        provider = factory.get_provider(
            prepared["provider_name"], api_key=prepared["api_key"]
        )
        result = None
        # Trần TỔNG 1 lượt (retry × tool rounds có thể chạm hàng phút).
        async with asyncio.timeout(total_timeout):
            async for chunk in provider.generate_stream(
                model.name, system_prompt, prepared["history"], setting.temperature,
                tools=executor.specs_for_model(), execute_tool=executor.execute,
            ):
                if chunk.delta:
                    visible = extractor.feed(chunk.delta)
                    if visible:
                        yield {"type": "delta", "text": visible}
                if chunk.result is not None:
                    result = chunk.result
        if result is None:
            raise ProviderError("AI không trả về kết quả")
        source = "ai"
        reply, post_expression = result.reply, result.post_expression
        tokens_in, tokens_out = result.input_tokens, result.output_tokens
        message_model_id = model.id
        open_url = result.open_url
    except asyncio.CancelledError:
        # client ngắt giữa chừng → persist partial (thao tác sync, không await)
        if extractor.emitted:
            try:
                _finalize(
                    db, executor, conversation=conversation, model=model, user=user,
                    reply=extractor.emitted, post_expression="idle", source="ai",
                    tokens_in=0, tokens_out=0, open_url=None, message_model_id=model.id,
                    error_message="client ngắt kết nối",
                    latency_ms=int((time.monotonic() - started) * 1000),
                )
            except Exception:
                pass
        raise
    except (TimeoutError, ProviderError) as e:
        # 5. AI lỗi → partial nếu đã stream được text, không thì fallback_brain
        error_message = (
            str(e) if isinstance(e, ProviderError)
            else f"AI quá thời gian chờ ({total_timeout:g}s)"
        )
        if extractor.emitted:
            source = "ai"                   # partial-finalize: giữ text đã hiện
            reply, post_expression = extractor.emitted, "idle"
            tokens_in = tokens_out = 0
            message_model_id = model.id
            open_url = None
        else:
            source = "fallback"
            reply, post_expression = fallback_brain.fallback_reply(text)
            tokens_in = tokens_out = 0
            message_model_id = None         # fallback thì model_id để trống
            open_url = None

    latency_ms = int((time.monotonic() - started) * 1000)

    # 6+7. Lưu tin assistant + usage_logs (dù thành công hay lỗi)
    response = _finalize(
        db, executor, conversation=conversation, model=model, user=user,
        reply=reply, post_expression=post_expression, source=source,
        tokens_in=tokens_in, tokens_out=tokens_out, open_url=open_url,
        message_model_id=message_model_id, error_message=error_message,
        latency_ms=latency_ms,
    )

    # 8. done — data đúng shape ChatResponse (kèm nguồn web + nút Mở nếu có — §2)
    yield {"type": "done", "data": response}


def _finalize(
    db: Session,
    executor: ToolExecutor,
    *,
    conversation: Conversation,
    model: AiModel,
    user: User,
    reply: str,
    post_expression: str,
    source: str,
    tokens_in: int,
    tokens_out: int,
    open_url: str | None,
    message_model_id: int | None,
    error_message: str | None,
    latency_ms: int,
) -> ChatResponse:
    """Lưu assistant + usage_logs (sync) và trả ChatResponse."""
    assistant = Message(
        conversation_id=conversation.id,
        model_id=message_model_id,
        role="assistant",
        content=reply,
        post_expression=post_expression,
        source=source,
    )
    db.add(assistant)
    db.flush()

    db.add(UsageLog(
        user_id=user.id,
        model_id=model.id,        # usage_logs.model_id NOT NULL → luôn ghi model đã cấu hình
        message_id=assistant.id,
        input_tokens=tokens_in,
        output_tokens=tokens_out,
        latency_ms=latency_ms,
        status="error" if error_message else "success",
        error_message=error_message,
    ))
    db.commit()

    return ChatResponse(
        conversation_id=conversation.id,
        message_id=assistant.id,
        reply=reply,
        postExpression=post_expression,
        source=source,
        sources=_extract_sources(executor) if source == "ai" else [],
        openUrl=open_url if source == "ai" else None,
    )


async def send_message(db: Session, request: ChatRequest, user: User) -> ChatResponse:
    """Endpoint không stream: consume pipeline tới done và trả data (y nguyên
    shape cũ — toàn bộ test hiện có không đổi)."""
    prepared = await prepare(db, request, user)
    done: dict | None = None
    async for event in send_message_stream(db, prepared):
        if event["type"] == "done":
            done = event
    if done is None:
        raise ProviderError("Stream kết thúc mà không có event done")
    return done["data"]


def _get_or_create_conversation(
    db: Session, conversation_id: int | None, user: User
) -> Conversation:
    if conversation_id is None:
        model = _default_model(db)
        conversation = Conversation(user_id=user.id)
        db.add(conversation)
        db.flush()                                  # có id để ghi settings
        db.add(ConversationSetting(conversation_id=conversation.id, model_id=model.id))
        db.commit()
        return conversation

    conversation = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user.id,
            Conversation.deleted_at.is_(None),
        )
    )
    if conversation is None:
        raise NotFoundError(f"Không tìm thấy phiên chat {conversation_id}")
    return conversation


def _default_model(db: Session) -> AiModel:
    settings = get_settings()
    model = db.scalar(
        select(AiModel)
        .join(AiProvider, AiModel.provider_id == AiProvider.id)
        .where(
            AiProvider.name == settings.default_provider,
            AiModel.name == settings.default_model,
            AiModel.is_active.is_(True),
        )
    )
    if model is None:
        raise ModelUnavailableError(
            f"Model mặc định {settings.default_provider}/{settings.default_model} chưa có — chạy seed"
        )
    return model


def _build_history(
    db: Session, conversation_id: int, limit: int, current: str
) -> list[dict[str, str]]:
    """limit tin gần nhất (cũ → mới); bỏ cặp đã trả lời bằng fallback;
    luôn kết thúc bằng tin nhắn hiện tại."""
    rows = db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.id.desc())
        .limit(limit)
    ).all()[::-1]

    history: list[dict[str, str]] = []
    for i in range(len(rows) - 1):
        user_msg, assistant_msg = rows[i], rows[i + 1]
        if (
            user_msg.role == "user"
            and assistant_msg.role == "assistant"
            and assistant_msg.source == "ai"
        ):
            history.append({"role": "user", "content": user_msg.content})
            history.append({"role": "assistant", "content": assistant_msg.content})

    history.append({"role": "user", "content": current})
    return history
