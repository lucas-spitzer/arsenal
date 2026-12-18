from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

from app.services.llm.model_catalog import catalog_list_price
from app.services.tts.catalog import tts_catalog_list_price


@dataclass(frozen=True)
class TokenRates:
    input_per_million: float
    output_per_million: float


def _float_env(name: str, default: float) -> float:
    raw = os.getenv(name)

    if raw is None or not raw.strip():
        return default

    return float(raw)


# Published list prices; override via env when your contract differs.
OPENAI_MODEL_RATES: dict[str, TokenRates] = {
    "gpt-6.3-astra": TokenRates(
        input_per_million=_float_env("OPENAI_GPT63_ASTRA_INPUT_PER_M", 8.00),
        output_per_million=_float_env("OPENAI_GPT63_ASTRA_OUTPUT_PER_M", 40.00),
    ),
    # Previous Astra id. Prefix matching does not cover gpt-6.3-astra.
    "gpt-6-astra": TokenRates(
        input_per_million=_float_env("OPENAI_GPT6_ASTRA_INPUT_PER_M", 10.00),
        output_per_million=_float_env("OPENAI_GPT6_ASTRA_OUTPUT_PER_M", 50.00),
    ),
    "gpt-6.2-sol": TokenRates(
        input_per_million=_float_env("OPENAI_GPT6_SOL_INPUT_PER_M", 2.00),
        output_per_million=_float_env("OPENAI_GPT6_SOL_OUTPUT_PER_M", 10.00),
    ),
    "gpt-6.1-sol": TokenRates(
        input_per_million=_float_env("OPENAI_GPT6_SOL_INPUT_PER_M", 2.00),
        output_per_million=_float_env("OPENAI_GPT6_SOL_OUTPUT_PER_M", 10.00),
    ),
    "gpt-6-luna": TokenRates(
        input_per_million=_float_env("OPENAI_GPT6_LUNA_INPUT_PER_M", 0.10),
        output_per_million=_float_env("OPENAI_GPT6_LUNA_OUTPUT_PER_M", 0.50),
    ),
}

DEFAULT_OPENAI_RATES = TokenRates(
    input_per_million=_float_env("OPENAI_DEFAULT_INPUT_PER_M", 0.10),
    output_per_million=_float_env("OPENAI_DEFAULT_OUTPUT_PER_M", 0.50),
)

# Published list prices — override via env before relying on cost_usd for billing.
ANTHROPIC_MODEL_RATES: dict[str, TokenRates] = {
    "claude-opus-5-5": TokenRates(
        input_per_million=_float_env("ANTHROPIC_OPUS_INPUT_PER_M", 4.00),
        output_per_million=_float_env("ANTHROPIC_OPUS_OUTPUT_PER_M", 20.00),
    ),
    # Sonnet 5.5 list price matches Sonnet 5: $2 / $10 per million tokens.
    "claude-sonnet-5-5": TokenRates(
        input_per_million=_float_env("ANTHROPIC_SONNET_INPUT_PER_M", 2.00),
        output_per_million=_float_env("ANTHROPIC_SONNET_OUTPUT_PER_M", 10.00),
    ),
    # Floor price. Higher effort can cost more than this single rate.
    "claude-haiku-5-5": TokenRates(
        input_per_million=_float_env("ANTHROPIC_HAIKU_55_INPUT_PER_M", 0.10),
        output_per_million=_float_env("ANTHROPIC_HAIKU_55_OUTPUT_PER_M", 0.50),
    ),
    "claude-haiku-4-5": TokenRates(
        input_per_million=_float_env("ANTHROPIC_HAIKU_INPUT_PER_M", 1.00),
        output_per_million=_float_env("ANTHROPIC_HAIKU_OUTPUT_PER_M", 5.00),
    ),
}

DEFAULT_ANTHROPIC_RATES = TokenRates(
    input_per_million=_float_env("ANTHROPIC_DEFAULT_INPUT_PER_M", 2.00),
    output_per_million=_float_env("ANTHROPIC_DEFAULT_OUTPUT_PER_M", 10.00),
)

GOOGLE_MODEL_RATES: dict[str, TokenRates] = {
    # Introductory standard rates through 2026-12-31. Standard after that is $1.50 / $7.50.
    "gemini-3.8-flash": TokenRates(
        input_per_million=_float_env("GOOGLE_GEMINI_38_FLASH_INPUT_PER_M", 0.75),
        output_per_million=_float_env("GOOGLE_GEMINI_38_FLASH_OUTPUT_PER_M", 3.75),
    ),
    # Short-context standard rate (prompts <= 200k tokens). Longer prompts are $4 / $18.
    "gemini-3.1-pro-preview": TokenRates(
        input_per_million=_float_env("GOOGLE_GEMINI_31_PRO_INPUT_PER_M", 2.00),
        output_per_million=_float_env("GOOGLE_GEMINI_31_PRO_OUTPUT_PER_M", 12.00),
    ),
    # Standard rate. The introductory $2 / $10 period ended 2026-11-30.
    # Argon requests route to Carbon and bill at this rate.
    "gemini-4-carbon": TokenRates(
        input_per_million=_float_env("GOOGLE_GEMINI_4_CARBON_INPUT_PER_M", 4.00),
        output_per_million=_float_env("GOOGLE_GEMINI_4_CARBON_OUTPUT_PER_M", 20.00),
    ),
    "gemini-4-argon": TokenRates(
        input_per_million=_float_env("GOOGLE_GEMINI_4_ARGON_INPUT_PER_M", 4.00),
        output_per_million=_float_env("GOOGLE_GEMINI_4_ARGON_OUTPUT_PER_M", 20.00),
    ),
}

DEFAULT_GOOGLE_RATES = TokenRates(
    input_per_million=_float_env("GOOGLE_DEFAULT_INPUT_PER_M", 0.75),
    output_per_million=_float_env("GOOGLE_DEFAULT_OUTPUT_PER_M", 3.75),
)

LLAMAPARSE_PRICE_PER_CREDIT = _float_env("LLAMAPARSE_PRICE_PER_CREDIT", 0.00125)

# Image generation list prices per 1M tokens: input is text/reference-image
# tokens, output is generated-image tokens.
IMAGE_MODEL_RATES: dict[str, TokenRates] = {
    # Text input is $5 / 1M. Reference-image input is $8 / 1M; this table keeps
    # one input rate, so both 2.6 and 2.5 use $5.
    "gpt-image-2.6-flare": TokenRates(
        input_per_million=_float_env("OPENAI_IMAGE_FLARE_INPUT_PER_M", 5.00),
        output_per_million=_float_env("OPENAI_IMAGE_FLARE_OUTPUT_PER_M", 30.00),
    ),
    "gpt-image-2.6-sunburst": TokenRates(
        input_per_million=_float_env("OPENAI_IMAGE_SUNBURST_INPUT_PER_M", 5.00),
        output_per_million=_float_env("OPENAI_IMAGE_SUNBURST_OUTPUT_PER_M", 30.00),
    ),
    "gpt-image-2.5-flare": TokenRates(
        input_per_million=_float_env("OPENAI_IMAGE_FLARE_INPUT_PER_M", 5.00),
        output_per_million=_float_env("OPENAI_IMAGE_FLARE_OUTPUT_PER_M", 30.00),
    ),
    "gpt-image-2.5-sunburst": TokenRates(
        input_per_million=_float_env("OPENAI_IMAGE_SUNBURST_INPUT_PER_M", 5.00),
        output_per_million=_float_env("OPENAI_IMAGE_SUNBURST_OUTPUT_PER_M", 30.00),
    ),
    "gemini-3.1-flash-image": TokenRates(
        input_per_million=_float_env("GOOGLE_FLASH_IMAGE_INPUT_PER_M", 0.50),
        output_per_million=_float_env("GOOGLE_FLASH_IMAGE_OUTPUT_PER_M", 60.00),
    ),
    # Image output is $30 / 1M. Text and thinking output is $7.50 / 1M;
    # this single rate keeps the image-token price, matching Nano Banana 2.1.
    "gemini-nano-banana-3": TokenRates(
        input_per_million=_float_env("GOOGLE_NANO_BANANA_3_INPUT_PER_M", 1.50),
        output_per_million=_float_env("GOOGLE_NANO_BANANA_3_OUTPUT_PER_M", 30.00),
    ),
    "gemini-nano-banana-2.1": TokenRates(
        input_per_million=_float_env("GOOGLE_NANO_BANANA_21_INPUT_PER_M", 1.50),
        output_per_million=_float_env("GOOGLE_NANO_BANANA_21_OUTPUT_PER_M", 30.00),
    ),
    "gemini-3-pro-image": TokenRates(
        input_per_million=_float_env("GOOGLE_PRO_IMAGE_INPUT_PER_M", 2.00),
        output_per_million=_float_env("GOOGLE_PRO_IMAGE_OUTPUT_PER_M", 120.00),
    ),
}

# grok-imagine-image-2.0 bills per image, not per token.
# https://docs.x.ai/developers/models/grok-imagine-image-2.0
XAI_IMAGE_INPUT_USD = 0.01
XAI_IMAGE_OUTPUT_USD: dict[tuple[str, str], float] = {
    ("1K", "low"): 0.04,
    ("1.5K", "low"): 0.05,
    ("2K", "low"): 0.06,
    ("1K", "medium"): 0.06,
    ("1.5K", "medium"): 0.07,
    ("2K", "medium"): 0.08,
}
XAI_IMAGE_1K_MEDIUM_PRICE = XAI_IMAGE_OUTPUT_USD[("1K", "medium")]

DEFAULT_IMAGE_RATES = TokenRates(
    input_per_million=_float_env("IMAGE_DEFAULT_INPUT_PER_M", 5.00),
    output_per_million=_float_env("IMAGE_DEFAULT_OUTPUT_PER_M", 60.00),
)

# Server-side web search is billed per search on top of tokens ($10 / 1k
# searches at both providers' list price).
ANTHROPIC_WEB_SEARCH_PRICE_PER_SEARCH = _float_env("ANTHROPIC_WEB_SEARCH_PRICE_PER_SEARCH", 0.01)
OPENAI_WEB_SEARCH_PRICE_PER_SEARCH = _float_env("OPENAI_WEB_SEARCH_PRICE_PER_SEARCH", 0.01)

# ElevenLabs API list for Multilingual v2 / v3 is $0.10 / 1K characters
# ($100 / 1M). Override if your plan's effective rate differs.
ELEVENLABS_PRICE_PER_CHARACTER = _float_env("ELEVENLABS_PRICE_PER_CHARACTER", 0.0001)

# Fallback when the model is absent from the TTS catalog. Simba 3.0 and 3.2
# Starter list is $10 / 1M characters. Simba 3.5's catalog sticker is $15.
# Override for Pro or Scale.
SPEECHIFY_PRICE_PER_CHARACTER = _float_env("SPEECHIFY_PRICE_PER_CHARACTER", 0.00001)

# Cartesia Pro sticker: $5 / 100K credits ≈ $50 / 1M characters.
CARTESIA_PRICE_PER_CHARACTER = _float_env("CARTESIA_PRICE_PER_CHARACTER", 0.00005)

# Fallback when a Google TTS model is missing from the catalog. Catalog
# stickers are $18 / 1M (Flash) and $12 / 1M (Flash-Lite) through 2026-12-31.
# This env override, when set, replaces both.
GOOGLE_TTS_PRICE_PER_CHARACTER = _float_env("GOOGLE_TTS_PRICE_PER_CHARACTER", 0.000018)

_TTS_PRICE_ENV: dict[str, str] = {
    "speechify": "SPEECHIFY_PRICE_PER_CHARACTER",
    "elevenlabs": "ELEVENLABS_PRICE_PER_CHARACTER",
    "cartesia": "CARTESIA_PRICE_PER_CHARACTER",
    "google": "GOOGLE_TTS_PRICE_PER_CHARACTER",
}

_TTS_DEFAULT_RATES: dict[str, float] = {
    "speechify": SPEECHIFY_PRICE_PER_CHARACTER,
    "elevenlabs": ELEVENLABS_PRICE_PER_CHARACTER,
    "cartesia": CARTESIA_PRICE_PER_CHARACTER,
    "google": GOOGLE_TTS_PRICE_PER_CHARACTER,
}


def _round_usd(value: float) -> float:
    return round(value, 6)


def openai_rates_for_model(model: str | None) -> TokenRates:
    normalized = (model or "").strip().lower()

    if normalized in OPENAI_MODEL_RATES:
        return OPENAI_MODEL_RATES[normalized]

    # Longest prefix first so "gpt-6-luna-..." beats a shorter family prefix.
    for key, rates in sorted(
        OPENAI_MODEL_RATES.items(), key=lambda item: len(item[0]), reverse=True
    ):
        if normalized.startswith(key):
            return rates

    catalog = catalog_list_price(model)
    if catalog is not None:
        return TokenRates(input_per_million=catalog[0], output_per_million=catalog[1])

    return DEFAULT_OPENAI_RATES


def cost_openai_usage(
    *,
    model: str | None,
    input_tokens: int,
    output_tokens: int,
) -> dict[str, Any]:
    rates = openai_rates_for_model(model)
    input_cost = (input_tokens / 1_000_000) * rates.input_per_million
    output_cost = (output_tokens / 1_000_000) * rates.output_per_million
    total = input_cost + output_cost

    return {
        "provider": "openai",
        "model": model or "unknown",
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "input_cost_usd": _round_usd(input_cost),
        "output_cost_usd": _round_usd(output_cost),
        "cost_usd": _round_usd(total),
    }


def anthropic_rates_for_model(model: str | None) -> TokenRates:
    normalized = (model or "").strip().lower()

    for key, rates in sorted(
        ANTHROPIC_MODEL_RATES.items(), key=lambda item: len(item[0]), reverse=True
    ):
        if normalized.startswith(key):
            return rates

    catalog = catalog_list_price(model)
    if catalog is not None:
        return TokenRates(input_per_million=catalog[0], output_per_million=catalog[1])

    return DEFAULT_ANTHROPIC_RATES


def cost_anthropic_usage(
    *,
    model: str | None,
    input_tokens: int,
    output_tokens: int,
) -> dict[str, Any]:
    rates = anthropic_rates_for_model(model)
    input_cost = (input_tokens / 1_000_000) * rates.input_per_million
    output_cost = (output_tokens / 1_000_000) * rates.output_per_million
    total = input_cost + output_cost

    return {
        "provider": "anthropic",
        "model": model or "unknown",
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "input_cost_usd": _round_usd(input_cost),
        "output_cost_usd": _round_usd(output_cost),
        "cost_usd": _round_usd(total),
    }


def google_rates_for_model(model: str | None) -> TokenRates:
    normalized = (model or "").strip().lower()

    if normalized in GOOGLE_MODEL_RATES:
        return GOOGLE_MODEL_RATES[normalized]

    for key, rates in sorted(
        GOOGLE_MODEL_RATES.items(), key=lambda item: len(item[0]), reverse=True
    ):
        if normalized.startswith(key):
            return rates

    catalog = catalog_list_price(model)
    if catalog is not None:
        return TokenRates(input_per_million=catalog[0], output_per_million=catalog[1])

    return DEFAULT_GOOGLE_RATES


def cost_google_usage(
    *,
    model: str | None,
    input_tokens: int,
    output_tokens: int,
) -> dict[str, Any]:
    rates = google_rates_for_model(model)
    input_cost = (input_tokens / 1_000_000) * rates.input_per_million
    output_cost = (output_tokens / 1_000_000) * rates.output_per_million
    total = input_cost + output_cost

    return {
        "provider": "google",
        "model": model or "unknown",
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "input_cost_usd": _round_usd(input_cost),
        "output_cost_usd": _round_usd(output_cost),
        "cost_usd": _round_usd(total),
    }


def cost_llm_usage(
    *,
    provider: str,
    model: str | None,
    input_tokens: int,
    output_tokens: int,
) -> dict[str, Any]:
    if provider == "anthropic":
        return cost_anthropic_usage(
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )

    if provider == "google":
        return cost_google_usage(
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )

    return cost_openai_usage(
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
    )


def cost_image_usage(
    *,
    provider: str,
    model: str | None,
    input_tokens: int,
    output_tokens: int,
) -> dict[str, Any]:
    normalized = (model or "").strip().lower()
    rates = DEFAULT_IMAGE_RATES
    for key, candidate in sorted(IMAGE_MODEL_RATES.items(), key=lambda item: len(item[0]), reverse=True):
        if normalized.startswith(key):
            rates = candidate
            break
    input_cost = (input_tokens / 1_000_000) * rates.input_per_million
    output_cost = (output_tokens / 1_000_000) * rates.output_per_million

    return {
        "provider": provider,
        "model": model or "unknown",
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "input_cost_usd": _round_usd(input_cost),
        "output_cost_usd": _round_usd(output_cost),
        "cost_usd": _round_usd(input_cost + output_cost),
    }


def cost_xai_image_usage(
    *,
    model: str | None,
    resolution: str,
    quality: str,
    reference_images: int,
) -> dict[str, Any]:
    """Per-image list price. Text in the prompt is free. Each reference image is $0.01."""
    output_cost = XAI_IMAGE_OUTPUT_USD.get((resolution, quality), XAI_IMAGE_1K_MEDIUM_PRICE)
    input_cost = max(reference_images, 0) * XAI_IMAGE_INPUT_USD
    return {
        "provider": "xai",
        "model": model or "unknown",
        "input_tokens": 0,
        "output_tokens": 0,
        "input_cost_usd": _round_usd(input_cost),
        "output_cost_usd": _round_usd(output_cost),
        "cost_usd": _round_usd(input_cost + output_cost),
    }


def cost_web_search_usage(*, provider: str, search_count: int) -> dict[str, Any]:
    rate = (
        ANTHROPIC_WEB_SEARCH_PRICE_PER_SEARCH
        if provider == "anthropic"
        else OPENAI_WEB_SEARCH_PRICE_PER_SEARCH
    )

    return {
        "provider": provider,
        "model": "web_search",
        "search_count": search_count,
        "cost_usd": _round_usd(search_count * rate),
    }


def cost_llamaparse_usage(*, credit_count: int) -> dict[str, Any]:
    total = credit_count * LLAMAPARSE_PRICE_PER_CREDIT

    return {
        "provider": "llamaparse",
        "credit_count": credit_count,
        "cost_usd": _round_usd(total),
    }


def _tts_character_rate(*, provider: str, model: str | None) -> float:
    env_name = _TTS_PRICE_ENV.get(provider)
    if env_name:
        raw = os.getenv(env_name)
        if raw is not None and raw.strip():
            return float(raw)

    catalog = tts_catalog_list_price(model)
    if catalog is not None:
        return catalog / 1_000_000.0

    return _TTS_DEFAULT_RATES.get(provider, ELEVENLABS_PRICE_PER_CHARACTER)


def cost_elevenlabs_usage(*, model: str | None, character_count: int) -> dict[str, Any]:
    rate = _tts_character_rate(provider="elevenlabs", model=model)
    total = character_count * rate

    return {
        "provider": "elevenlabs",
        "model": model or "unknown",
        "character_count": character_count,
        "cost_usd": _round_usd(total),
    }


def cost_speechify_usage(*, model: str | None, character_count: int) -> dict[str, Any]:
    rate = _tts_character_rate(provider="speechify", model=model)
    total = character_count * rate

    return {
        "provider": "speechify",
        "model": model or "unknown",
        "character_count": character_count,
        "cost_usd": _round_usd(total),
    }


def cost_tts_usage(
    *,
    provider: str,
    model: str | None,
    character_count: int,
) -> dict[str, Any]:
    rate = _tts_character_rate(provider=provider, model=model)
    total = character_count * rate

    return {
        "provider": provider,
        "model": model or "unknown",
        "character_count": character_count,
        "cost_usd": _round_usd(total),
    }
