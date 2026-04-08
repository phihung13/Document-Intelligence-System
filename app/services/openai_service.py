from __future__ import annotations

import json
from typing import Type, TypeVar

from openai import OpenAI
from pydantic import BaseModel, ValidationError

from app.config import settings
from app.services.provider_service import ProviderConfig, ProviderConfigurationError, ProviderService
from app.utils.json_utils import extract_json_object


T = TypeVar("T", bound=BaseModel)


class OpenAIConfigurationError(RuntimeError):
    pass


class OpenAIService:
    def __init__(self) -> None:
        self.clients: dict[str, OpenAI] = {}
        self.provider_service = ProviderService()

    def _get_client(self, config: ProviderConfig) -> OpenAI:
        cache_key = f"{config.base_url or 'default'}::{config.api_key}"
        if cache_key not in self.clients:
            client_kwargs = {"api_key": config.api_key}
            if config.base_url:
                client_kwargs["base_url"] = config.base_url
            self.clients[cache_key] = OpenAI(**client_kwargs)
        return self.clients[cache_key]

    def structured_completion(
        self,
        *,
        messages: list[dict],
        schema_name: str,
        schema: dict,
        response_model: Type[T],
        api_key: str | None = None,
        provider: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
    ) -> T:
        try:
            config = self.provider_service.resolve(
                provider=provider,
                api_key=api_key,
                model=model,
                base_url=base_url,
            )
        except ProviderConfigurationError as exc:
            raise OpenAIConfigurationError(str(exc)) from exc

        last_error: Exception | None = None
        client = self._get_client(config)

        for _ in range(3):
            try:
                if config.use_responses_api:
                    payload = self._responses_completion(
                        client=client,
                        model=config.model,
                        messages=messages,
                        schema_name=schema_name,
                        schema=schema,
                    )
                else:
                    payload = self._chat_completion(
                        client=client,
                        model=config.model,
                        messages=messages,
                        schema=schema,
                    )
                return response_model.model_validate(payload)
            except (ValidationError, json.JSONDecodeError, ValueError) as exc:
                last_error = exc
                messages = messages + [
                    {
                        "role": "system",
                        "content": (
                            "The previous response failed validation. "
                            "Return valid JSON only and strictly match the requested structure."
                        ),
                    }
                ]

        raise RuntimeError(f"Structured LLM response failed after retries: {last_error}")

    def _responses_completion(
        self,
        *,
        client: OpenAI,
        model: str,
        messages: list[dict],
        schema_name: str,
        schema: dict,
    ) -> dict:
        response = client.responses.create(
            model=model,
            input=messages,
            text={
                "format": {
                    "type": "json_schema",
                    "name": schema_name,
                    "schema": schema,
                    "strict": True,
                }
            },
        )
        return extract_json_object(response.output_text)

    def _chat_completion(
        self,
        *,
        client: OpenAI,
        model: str,
        messages: list[dict],
        schema: dict,
    ) -> dict:
        schema_instruction = {
            "role": "system",
            "content": (
                "Return a valid JSON object only. "
                f"Match this JSON schema exactly: {json.dumps(schema, ensure_ascii=True)}"
            ),
        }
        response = client.chat.completions.create(
            model=model,
            messages=[*messages, schema_instruction],
            response_format={"type": "json_object"},
        )
        content = response.choices[0].message.content or "{}"
        return extract_json_object(content)
