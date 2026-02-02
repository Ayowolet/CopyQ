"""AI-powered clipboard intelligence with swappable LLM backends."""
from __future__ import annotations

import json
from abc import ABC, abstractmethod
from enum import Enum
from typing import Any

import structlog
from copyqng.app.settings import AISettings

logger = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# Backend enumeration
# ---------------------------------------------------------------------------

class AIBackend(str, Enum):
    OLLAMA = "ollama"
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    DISABLED = "disabled"


# ---------------------------------------------------------------------------
# Abstract provider
# ---------------------------------------------------------------------------

class AIProvider(ABC):
    """Abstract base class for all LLM providers."""

    @abstractmethod
    async def complete(self, prompt: str, system_prompt: str = "") -> str:
        """Send *prompt* (with an optional *system_prompt*) and return the
        model's text response."""
        ...

    @abstractmethod
    async def is_available(self) -> bool:
        """Return ``True`` when the underlying service is reachable."""
        ...


# ---------------------------------------------------------------------------
# Ollama provider  (local, no API key required)
# ---------------------------------------------------------------------------

class OllamaProvider(AIProvider):
    """Talks to a locally-running Ollama server over HTTP.

    Attributes:
        _model_name: The Ollama model tag (e.g. ``"mistral"``).
        _base_url:   Root URL of the Ollama daemon (default ``http://localhost:11434``).
    """

    def __init__(self, model_name: str, base_url: str = "http://localhost:11434") -> None:
        self._model_name: str = model_name
        self._base_url: str = base_url.rstrip("/")

    async def complete(self, prompt: str, system_prompt: str = "") -> str:
        """POST to ``/api/generate`` and return the generated text.

        If a *system_prompt* is provided it is prepended to *prompt* inside
        a ``[SYSTEM]`` / ``[/SYSTEM]`` block so that models that do not have
        a native system-message field still honour it.
        """
        import httpx

        full_prompt: str = prompt
        if system_prompt:
            full_prompt = f"[SYSTEM]\n{system_prompt}\n[/SYSTEM]\n\n{prompt}"

        payload: dict[str, Any] = {
            "model": self._model_name,
            "prompt": full_prompt,
            "stream": False,
        }

        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                response = await client.post(
                    f"{self._base_url}/api/generate",
                    json=payload,
                )
                response.raise_for_status()
                data: dict[str, Any] = response.json()
                return data.get("response", "")
        except Exception:
            logger.warning("ollama_complete_failed", model=self._model_name, exc_info=True)
            raise

    async def is_available(self) -> bool:
        """Probe the Ollama root endpoint; return ``True`` on HTTP 200."""
        import httpx

        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(self._base_url)
                return response.status_code == 200
        except Exception:
            logger.debug("ollama_not_reachable", base_url=self._base_url)
            return False


# ---------------------------------------------------------------------------
# OpenAI provider  (via langchain)
# ---------------------------------------------------------------------------

class OpenAIProvider(AIProvider):
    """Wraps LangChain's ``ChatOpenAI`` for OpenAI-compatible APIs.

    Attributes:
        _model_name: Model identifier (e.g. ``"gpt-4o-mini"``).
        _api_key:    OpenAI secret key.
    """

    def __init__(self, model_name: str, api_key: str) -> None:
        self._model_name: str = model_name
        self._api_key: str = api_key

    async def complete(self, prompt: str, system_prompt: str = "") -> str:
        """Build a message list and call ``ChatOpenAI.ainvoke``."""
        try:
            from langchain_openai import ChatOpenAI
            from langchain_core.messages import SystemMessage, HumanMessage

            llm = ChatOpenAI(
                model=self._model_name,
                api_key=self._api_key,
                max_tokens=512,
                temperature=0.3,
            )

            messages: list[Any] = []
            if system_prompt:
                messages.append(SystemMessage(content=system_prompt))
            messages.append(HumanMessage(content=prompt))

            result = await llm.ainvoke(messages)
            return str(result.content)
        except Exception:
            logger.warning("openai_complete_failed", model=self._model_name, exc_info=True)
            raise

    async def is_available(self) -> bool:
        """Return ``True`` when langchain_openai is importable and an API key
        is present."""
        try:
            from langchain_openai import ChatOpenAI  # noqa: F401
            return bool(self._api_key)
        except ImportError:
            logger.warning("langchain_openai_not_installed")
            return False


# ---------------------------------------------------------------------------
# Anthropic provider  (via langchain)
# ---------------------------------------------------------------------------

class AnthropicProvider(AIProvider):
    """Wraps LangChain's ``ChatAnthropic`` for Anthropic's API.

    Attributes:
        _model_name: Model identifier (e.g. ``"claude-3-5-sonnet-20241022"``).
        _api_key:    Anthropic secret key.
    """

    def __init__(self, model_name: str, api_key: str) -> None:
        self._model_name: str = model_name
        self._api_key: str = api_key

    async def complete(self, prompt: str, system_prompt: str = "") -> str:
        """Build a message list and call ``ChatAnthropic.ainvoke``."""
        try:
            from langchain_anthropic import ChatAnthropic
            from langchain_core.messages import SystemMessage, HumanMessage

            llm = ChatAnthropic(
                model=self._model_name,
                api_key=self._api_key,
                max_tokens=512,
                temperature=0.3,
            )

            messages: list[Any] = []
            if system_prompt:
                messages.append(SystemMessage(content=system_prompt))
            messages.append(HumanMessage(content=prompt))

            result = await llm.ainvoke(messages)
            return str(result.content)
        except Exception:
            logger.warning("anthropic_complete_failed", model=self._model_name, exc_info=True)
            raise

    async def is_available(self) -> bool:
        """Return ``True`` when langchain_anthropic is importable and an API
        key is present."""
        try:
            from langchain_anthropic import ChatAnthropic  # noqa: F401
            return bool(self._api_key)
        except ImportError:
            logger.warning("langchain_anthropic_not_installed")
            return False


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

class AIService:
    """Orchestrates AI operations across swappable providers.

    Degrades gracefully: every public method returns ``None`` (or an empty
    list) when the AI backend is unavailable rather than raising.
    """

    # Prompt templates kept as class-level constants for easy maintenance.
    _SUMMARISE_SYSTEM: str = (
        "You are a concise summariser.  Respond with only the summary — no preamble, no meta-commentary."
    )
    _TRANSLATE_SYSTEM: str = (
        "You are a translator.  Translate the user's text into the target language.  "
        "Respond with only the translated text."
    )
    _EXTRACT_SYSTEM: str = (
        "Extract structured information from the text.  Return a JSON object with the following keys "
        "(omit keys that have no matches): \"dates\", \"contacts\", \"tasks\".  "
        "Each value is a list of strings.  Return ONLY the JSON object."
    )
    _SUGGEST_SYSTEM: str = (
        "Given a piece of clipboard content and its detected type, suggest 2-4 useful actions "
        "the user might want to take.  Return a JSON array of short action-description strings."
    )

    def __init__(self, ai_settings: AISettings) -> None:
        self._settings: AISettings = ai_settings
        self._provider: AIProvider | None = None
        self._initialised: bool = False
        self._available: bool = False

    # -----------------------------------------------------------------
    # Lifecycle
    # -----------------------------------------------------------------

    async def initialise(self) -> None:
        """Instantiate the appropriate provider and probe availability.

        Sets ``_available`` to ``True`` only when the provider reports that
        it can serve requests.  Logs a warning if the backend is disabled or
        unreachable.
        """
        backend: AIBackend
        try:
            backend = AIBackend(self._settings.backend)
        except ValueError:
            logger.warning("unknown_ai_backend", backend=self._settings.backend)
            self._initialised = True
            self._available = False
            return

        if backend == AIBackend.DISABLED:
            logger.info("ai_backend_disabled")
            self._initialised = True
            self._available = False
            return

        # Respect local_only guard
        if self._settings.local_only and backend != AIBackend.OLLAMA:
            logger.warning(
                "ai_backend_blocked_by_local_only",
                requested=backend.value,
            )
            self._initialised = True
            self._available = False
            return

        # Construct provider
        if backend == AIBackend.OLLAMA:
            self._provider = OllamaProvider(
                model_name=self._settings.model_name,
                base_url=self._settings.base_url or "http://localhost:11434",
            )
        elif backend == AIBackend.OPENAI:
            self._provider = OpenAIProvider(
                model_name=self._settings.model_name,
                api_key=self._get_api_key(),
            )
        elif backend == AIBackend.ANTHROPIC:
            self._provider = AnthropicProvider(
                model_name=self._settings.model_name,
                api_key=self._get_api_key(),
            )

        # Probe
        if self._provider is not None:
            self._available = await self._provider.is_available()
            logger.info(
                "ai_provider_initialised",
                backend=backend.value,
                available=self._available,
            )
        else:
            self._available = False

        self._initialised = True

    # -----------------------------------------------------------------
    # Availability
    # -----------------------------------------------------------------

    @property
    def is_available(self) -> bool:
        """``True`` when the provider is reachable and not blocked by policy.

        When ``local_only`` is ``True`` only ``OLLAMA`` is permitted.
        """
        if not self._available:
            return False
        if self._settings.local_only:
            return self._settings.backend == AIBackend.OLLAMA
        return True

    # -----------------------------------------------------------------
    # High-level operations
    # -----------------------------------------------------------------

    async def summarise(self, text: str) -> str | None:
        """Summarise *text*.  Returns ``None`` when AI is unavailable or on error."""
        if not self.is_available or self._provider is None:
            logger.debug("summarise_skipped_unavailable")
            return None
        try:
            prompt: str = f"Summarise the following text:\n\n{text}"
            return await self._provider.complete(prompt, system_prompt=self._SUMMARISE_SYSTEM)
        except Exception:
            logger.warning("summarise_failed", exc_info=True)
            return None

    async def translate(self, text: str, target_language: str = "en") -> str | None:
        """Translate *text* into *target_language*.  Returns ``None`` on failure."""
        if not self.is_available or self._provider is None:
            logger.debug("translate_skipped_unavailable")
            return None
        try:
            prompt: str = (
                f"Translate the following text into {target_language}:\n\n{text}"
            )
            return await self._provider.complete(prompt, system_prompt=self._TRANSLATE_SYSTEM)
        except Exception:
            logger.warning("translate_failed", target_language=target_language, exc_info=True)
            return None

    async def extract_entities(self, text: str) -> dict[str, list[str]] | None:
        """Extract dates, contacts, and tasks from *text*.

        Returns a ``dict`` with keys ``"dates"``, ``"contacts"``, ``"tasks"``
        (each a ``list[str]``), or ``None`` on failure / unavailability.
        """
        if not self.is_available or self._provider is None:
            logger.debug("extract_entities_skipped_unavailable")
            return None
        try:
            prompt: str = f"Extract entities from the following text:\n\n{text}"
            raw: str = await self._provider.complete(prompt, system_prompt=self._EXTRACT_SYSTEM)
            # Best-effort JSON parse; fall back to empty structure
            try:
                parsed: dict[str, list[str]] = json.loads(raw)
                # Validate shape – keep only expected keys with list values
                result: dict[str, list[str]] = {}
                for key in ("dates", "contacts", "tasks"):
                    value = parsed.get(key, [])
                    result[key] = [str(v) for v in value] if isinstance(value, list) else []
                return result
            except (json.JSONDecodeError, AttributeError):
                logger.warning("extract_entities_json_parse_failed", raw_response=raw[:200])
                return {"dates": [], "contacts": [], "tasks": []}
        except Exception:
            logger.warning("extract_entities_failed", exc_info=True)
            return None

    async def suggest_actions(self, content: str, content_type: str) -> list[str] | None:
        """Suggest useful actions for *content* given its *content_type*.

        Returns a ``list[str]`` of action descriptions, or ``None`` on failure.
        """
        if not self.is_available or self._provider is None:
            logger.debug("suggest_actions_skipped_unavailable")
            return None
        try:
            prompt: str = (
                f"Content type: {content_type}\n\n"
                f"Clipboard content:\n{content}"
            )
            raw: str = await self._provider.complete(prompt, system_prompt=self._SUGGEST_SYSTEM)
            try:
                actions: list[str] = json.loads(raw)
                if isinstance(actions, list):
                    return [str(a) for a in actions]
                return [str(actions)]
            except (json.JSONDecodeError, TypeError):
                logger.warning("suggest_actions_json_parse_failed", raw_response=raw[:200])
                # Return the raw text as a single suggestion
                return [raw.strip()] if raw.strip() else []
        except Exception:
            logger.warning("suggest_actions_failed", exc_info=True)
            return None

    # -----------------------------------------------------------------
    # Helpers
    # -----------------------------------------------------------------

    def _get_api_key(self) -> str:
        """Retrieve the provider API key from the system keyring.

        Returns an empty string when no key is stored or when *keyring* is
        not installed.
        """
        try:
            import keyring

            key: str | None = keyring.get_password(
                "copyq-ng", f"{self._settings.backend}_api_key"
            )
            return key or ""
        except Exception:
            logger.warning("keyring_get_failed", backend=self._settings.backend, exc_info=True)
            return ""
