from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.config import settings


ProviderName = Literal["openai", "openrouter"]


@dataclass(frozen=True)
class ProviderConfig:
    provider: ProviderName
    api_key: str
    model: str
    base_url: str | None
    use_responses_api: bool


class ProviderConfigurationError(RuntimeError):
    pass


class ProviderService:
    def resolve(
        self,
        *,
        provider: str | None,
        api_key: str | None,
        model: str | None,
        base_url: str | None,
    ) -> ProviderConfig:
        resolved_provider = (provider or "openai").strip().lower()
        if resolved_provider not in {"openai", "openrouter"}:
            raise ProviderConfigurationError(f"Unsupported provider: {resolved_provider}")

        resolved_api_key = (api_key or settings.openai_api_key or "").strip()
        if not resolved_api_key:
            raise ProviderConfigurationError(
                "API key is not configured. Add it in .env or enter it in the frontend before processing documents."
            )

        if resolved_provider == "openai":
            return ProviderConfig(
                provider="openai",
                api_key=resolved_api_key,
                model=(model or settings.openai_model).strip(),
                base_url=(base_url or "").strip() or None,
                use_responses_api=True,
            )

        return ProviderConfig(
            provider="openrouter",
            api_key=resolved_api_key,
            model=(model or settings.openrouter_model).strip(),
            base_url=(base_url or settings.openrouter_base_url).strip(),
            use_responses_api=False,
        )
