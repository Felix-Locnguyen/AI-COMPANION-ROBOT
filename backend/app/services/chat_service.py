import asyncio
import json
import time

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
from app.services.providers.base import ProviderError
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


async def send_message(db: Session, request: ChatRequest, user: User) -> ChatResponse:
    text = request.clean_message()   # ValueError → api/chat.py chuyển thành 422

    # 1. Lấy hoặc tạo phiên chat và settings mặc định
    conversation = _get_or_create_conversation(db, request.conversation_id, user)
    setting = conversation.settings
    model = setting.model

    # 1b. Key API cho provider — đọc TRƯỚC khi lưu tin nhắn (sau commit sẽ không
    #     query lại → không giữ connection trong lúc chờ AI). Lỗi giải mã → key_error,
    #     bước 4 sẽ chuyển sang fallback.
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

    # 4. Chọn provider qua factory, gọi generate() CÓ tool (web_search/fetch_page)
    executor = _build_tool_executor()
    system_prompt = prompts.build_system_prompt(setting.system_prompt, with_tools=True)
    started = time.monotonic()
    error_message = None
    total_timeout = get_settings().ai_total_timeout_seconds
    try:
        if key_error:
            raise ProviderError(key_error)       # lỗi giải mã key → fallback
        provider = factory.get_provider(provider_name, api_key=api_key)
        try:
            # Trần TỔNG 1 lượt (retry × tool rounds có thể chạm hàng phút) —
            # quá hạn → ProviderError → fallback ở nhánh except dưới.
            result = await asyncio.wait_for(
                provider.generate(
                    model.name, system_prompt, history, setting.temperature,
                    tools=executor.specs_for_model(), execute_tool=executor.execute,
                ),
                timeout=total_timeout,
            )
        except TimeoutError as te:               # asyncio.TimeoutError is TimeoutError
            raise ProviderError(
                f"AI quá thời gian chờ ({total_timeout:g}s)", retryable=False
            ) from te
        source = "ai"
        reply, post_expression = result.reply, result.post_expression
        tokens_in, tokens_out = result.input_tokens, result.output_tokens
        message_model_id = model.id
        open_url = result.open_url
    except ProviderError as e:
        # 5. AI lỗi → dùng fallback_brain
        source = "fallback"
        reply, post_expression = fallback_brain.fallback_reply(text)
        tokens_in = tokens_out = 0
        message_model_id = None      # fallback thì model_id để trống
        error_message = str(e)
        open_url = None

    latency_ms = int((time.monotonic() - started) * 1000)

    # 6. Lưu tin assistant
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

    # 7. Ghi usage_logs, kể cả khi lỗi
    db.add(UsageLog(
        user_id=user.id,
        model_id=model.id,        # usage_logs.model_id NOT NULL → luôn ghi model đã cấu hình
        message_id=assistant.id,
        input_tokens=tokens_in,
        output_tokens=tokens_out,
        latency_ms=latency_ms,
        status="error" if source == "fallback" else "success",
        error_message=error_message,
    ))
    db.commit()

    # 8. Trả response (kèm nguồn web + nút Mở nếu có — §2)
    return ChatResponse(
        conversation_id=conversation.id,
        message_id=assistant.id,
        reply=reply,
        postExpression=post_expression,
        source=source,
        sources=_extract_sources(executor) if source == "ai" else [],
        openUrl=open_url if source == "ai" else None,
    )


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
