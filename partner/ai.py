"""AI 聊天。這是選用功能：沒有設定金鑰時，其他工具完全不受影響。

支援兩種服務：
- claude：Anthropic 的 Claude
- openai：OpenAI，或任何相容的服務（Gemini、電腦上的 Ollama…），只要換網址就好
"""

from collections.abc import Iterator

import keyring  # 把金鑰交給 Windows 認證管理員保管，不寫進檔案
from keyring.errors import KeyringError

from .store import Settings

SERVICE = "desktop-partner"
HISTORY = 40  # 每次最多帶幾則舊訊息給 AI，太多會變慢也變貴


class ChatFailed(Exception):
    """聊天失敗；訊息會直接顯示給使用者看。"""


def get_key(provider: str) -> str:
    try:
        return keyring.get_password(SERVICE, provider) or ""
    except KeyringError:
        return ""


def set_key(provider: str, key: str) -> None:
    """儲存金鑰；傳入空字串代表刪除。"""
    try:
        if key:
            keyring.set_password(SERVICE, provider, key)
        elif get_key(provider):
            keyring.delete_password(SERVICE, provider)
    except KeyringError as error:
        raise ChatFailed("系統無法安全保存金鑰，因此沒有儲存") from error


def is_ready(settings: Settings) -> bool:
    """設定好了嗎？Ollama 這類本機服務不需要金鑰，所以只檢查模型名稱。"""
    if settings.ai_provider == "claude":
        return bool(get_key("claude"))
    return bool(settings.ai_models["openai"])


def recent(chat: list[dict]) -> list[dict]:
    """取最近的對話；API 規定第一則必須是使用者說的。"""
    messages = [{"role": m["role"], "content": m["content"]} for m in chat[-HISTORY:]]
    while messages and messages[0]["role"] != "user":
        messages.pop(0)
    return messages


def ask_for_mood(faces: list[str]) -> str:
    """請 AI 在回覆開頭附上表情，這樣桌寵的臉就能配合說話內容。"""
    if not faces:
        return ""
    names = "、".join(faces)
    return f"\n\n每次回覆的最開頭，先用半形方括號寫出一個最符合你此刻心情的表情，例如 [{faces[0]}]，然後才是回覆內容。只能從這些選：{names}"


def split_mood(text: str) -> tuple[str, str]:
    """把「[開心] 你好」拆成（開心, 你好）。

    還在串流、只收到「[開」時，先回傳空的內容，避免畫面閃過半截括號。
    """
    text = text.lstrip()
    if not text.startswith("["):
        return "", text
    mood, closed, rest = text[1:].partition("]")
    return (mood.strip(), rest.lstrip()) if closed else ("", "")


def stream_reply(settings: Settings, chat: list[dict], faces: list[str] = (), tone: str = "") -> Iterator[str]:
    """一段一段產生 AI 的回覆。tone 是目前好感度的語氣說明。

    用 yield 的函式叫做「產生器」：每收到一小段文字就先交出去，
    畫面就能像打字一樣慢慢出現，不必等整段寫完。
    """
    model = settings.ai_models[settings.ai_provider]
    key = get_key(settings.ai_provider)
    persona = settings.ai_persona
    if tone:
        persona += f"\n\n你和使用者目前的關係：{tone}"
    persona += ask_for_mood(list(faces))
    if settings.ai_provider == "claude":
        yield from _claude(key, model, persona, recent(chat))
    else:
        yield from _openai(key, settings.ai_url, model, persona, recent(chat))


def _claude(key: str, model: str, persona: str, messages: list[dict], base_url: str | None = None) -> Iterator[str]:
    import anthropic  # 真的要聊天時才載入，程式啟動會比較快

    options = {}
    if model.startswith(("claude-opus-5", "claude-sonnet-5-", "claude-fable-5")):
        # 訊息被安全機制誤擋時，讓伺服器自動換另一個模型回答
        options = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
    client = anthropic.Anthropic(api_key=key, base_url=base_url)
    try:
        with client.beta.messages.stream(
            model=model,
            max_tokens=16000,
            system=persona,
            messages=messages,
            output_config={"effort": "low"},  # 閒聊以反應速度為主
            **options,
        ) as stream:
            yield from stream.text_stream
            if stream.get_final_message().stop_reason == "refusal":
                raise ChatFailed("這個話題 AI 沒辦法回答，換個說法試試")
    except anthropic.AuthenticationError as error:
        raise ChatFailed("Claude API 金鑰無效，請到「設定」檢查") from error
    except anthropic.NotFoundError as error:
        raise ChatFailed(f"找不到模型「{model}」") from error
    except anthropic.RateLimitError as error:
        raise ChatFailed("使用太頻繁或額度不足，請稍後再試") from error
    except anthropic.APIStatusError as error:
        raise ChatFailed(f"Claude 回傳錯誤（{error.status_code}）：{error.message}") from error
    except anthropic.APIConnectionError as error:
        raise ChatFailed("連不上 Claude，請檢查網路") from error


def _openai(key: str, url: str, model: str, persona: str, messages: list[dict]) -> Iterator[str]:
    import openai

    client = openai.OpenAI(api_key=key or "not-needed", base_url=url)
    try:
        stream = client.chat.completions.create(
            model=model,
            messages=[{"role": "system", "content": persona}, *messages],
            stream=True,
        )
        for chunk in stream:
            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content
    except openai.AuthenticationError as error:
        raise ChatFailed("API 金鑰無效，請到「設定」檢查") from error
    except openai.APIStatusError as error:
        raise ChatFailed(f"AI 服務回傳錯誤（{error.status_code}）：{error.message}") from error
    except openai.APIConnectionError as error:
        raise ChatFailed(f"連不上 {url}，請檢查網址或服務是否啟動") from error
