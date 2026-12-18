"""Curated catalog of selectable narration TTS models and voices.

``price_per_million`` is the published list price in USD per million characters
(Starter / pay-as-you-go sticker rate). It feeds the Stage Models UI and is the
fallback for billing in app.services.api_pricing; an env override always wins.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.tts_defaults import (
    AUDIO_NARRATION_ACTION,
    DEFAULT_NARRATION_MODEL,
    ELEVEN_V4_MODEL,
    ELEVEN_V4_TURBO_MODEL,
    GEMINI_FLASH_LITE_TTS_MODEL,
    GEMINI_FLASH_TTS_MODEL,
    SIMBA_MODEL,
    SONIC_MODEL,
    tts_provider_for_model,
)

ELEVENLABS_DEFAULT_VOICE_ID = "4YYIPFl9wE5c4L2eu2Gb"
CARTESIA_DEFAULT_VOICE_ID = "4df027cb-2920-4a1f-8c34-f21529d5c3fe"
CARTESIA_JAMESON_VOICE_ID = "a5136bf9-224c-4d76-b823-52bd5efcffcc"
GEMINI_DEFAULT_VOICE_ID = "Charon"
GEMINI_ALGENIB_VOICE_ID = "Algenib"

# Speechify Starter list for Simba 3.5: $15 / 1M characters.
# Simba 3.0 and 3.2 stay at $10 / $8 / $6 (Starter / Pro / Scale).
# https://speechify.ai/pricing — 3.5 Pro is $12/1M, Scale $10/1M.
SPEECHIFY_LIST_PRICE_PER_MILLION = 15.00

# ElevenLabs API list for Multilingual v2 / v3 / v4: $0.10 / 1K characters = $100 / 1M.
# https://elevenlabs.io/pricing/api
ELEVENLABS_V3_LIST_PRICE_PER_MILLION = 100.00

# Cartesia Sonic TTS is ~1 credit per character. Pro is $5 / 100K credits = $50 / 1M.
# https://docs.cartesia.ai/pricing — Scale is ~$37.38 ($299 / 8M credits).
CARTESIA_SONIC_LIST_PRICE_PER_MILLION = 50.00

# Gemini TTS has no per-character list price. Paid standard audio output is
# billed at 25 tokens/sec. At 750 chars/min that converts output to a
# per-character sticker (input tokens are a rounding error next to audio).
# Rates below are the introductory paid tier through 2026-12-31. On 2027-01-01
# both output prices double ($18 and $12 per 1M audio tokens), which would
# make these stickers $36 and $24.
# https://ai.google.dev/gemini-api/docs/pricing
# Flash: $9 / 1M audio tokens ≈ $0.0135/min → $18 / 1M characters.
GEMINI_38_FLASH_TTS_LIST_PRICE_PER_MILLION = 18.00
# Flash-Lite: $6 / 1M audio tokens ≈ $0.009/min → $12 / 1M characters.
GEMINI_38_FLASH_LITE_TTS_LIST_PRICE_PER_MILLION = 12.00

SIMBA_VOICES: tuple[tuple[str, str], ...] = (
    ("hugh_32", "Hugh"),
    ("beatrice_32", "Beatrice"),
    ("dominic_32", "Dominic"),
    ("edmund_32", "Edmund"),
    ("geffen_32", "Geffen"),
    ("harper_32", "Harper"),
    ("imogen_32", "Imogen"),
    ("wyatt_32", "Wyatt"),
)


@dataclass(frozen=True)
class TtsVoice:
    id: str
    display_name: str


@dataclass(frozen=True)
class TtsCatalogModel:
    model: str
    provider: str
    display_name: str
    default_voice_id: str
    voices: tuple[TtsVoice, ...]
    price_per_million: float | None = None
    capability_tier: int = 3


def _voices(*pairs: tuple[str, str]) -> tuple[TtsVoice, ...]:
    return tuple(TtsVoice(id=voice_id, display_name=name) for voice_id, name in pairs)


TTS_MODEL_CATALOG: tuple[TtsCatalogModel, ...] = (
    TtsCatalogModel(
        model=SIMBA_MODEL,
        provider="speechify",
        display_name="Simba 3.5",
        default_voice_id="hugh_32",
        voices=_voices(*SIMBA_VOICES),
        price_per_million=SPEECHIFY_LIST_PRICE_PER_MILLION,
        capability_tier=1,
    ),
    TtsCatalogModel(
        model=ELEVEN_V4_MODEL,
        provider="elevenlabs",
        display_name="Eleven v4",
        default_voice_id=ELEVENLABS_DEFAULT_VOICE_ID,
        voices=_voices((ELEVENLABS_DEFAULT_VOICE_ID, "Burt Reynolds")),
        price_per_million=ELEVENLABS_V3_LIST_PRICE_PER_MILLION,
        capability_tier=5,
    ),
    TtsCatalogModel(
        model=ELEVEN_V4_TURBO_MODEL,
        provider="elevenlabs",
        display_name="Eleven v4 Turbo",
        default_voice_id=ELEVENLABS_DEFAULT_VOICE_ID,
        voices=_voices((ELEVENLABS_DEFAULT_VOICE_ID, "Burt Reynolds")),
        price_per_million=ELEVENLABS_V3_LIST_PRICE_PER_MILLION,
        capability_tier=4,
    ),
    TtsCatalogModel(
        model=SONIC_MODEL,
        provider="cartesia",
        display_name="Sonic 3.6",
        default_voice_id=CARTESIA_DEFAULT_VOICE_ID,
        voices=_voices(
            (CARTESIA_DEFAULT_VOICE_ID, "Carson"),
            (CARTESIA_JAMESON_VOICE_ID, "Jameson"),
        ),
        price_per_million=CARTESIA_SONIC_LIST_PRICE_PER_MILLION,
        capability_tier=4,
    ),
    TtsCatalogModel(
        model=GEMINI_FLASH_TTS_MODEL,
        provider="google",
        display_name="Gemini 3.8 Flash TTS",
        default_voice_id=GEMINI_DEFAULT_VOICE_ID,
        voices=_voices(
            (GEMINI_DEFAULT_VOICE_ID, "Charon"),
            (GEMINI_ALGENIB_VOICE_ID, "Algenib"),
        ),
        price_per_million=GEMINI_38_FLASH_TTS_LIST_PRICE_PER_MILLION,
        capability_tier=3,
    ),
    TtsCatalogModel(
        model=GEMINI_FLASH_LITE_TTS_MODEL,
        provider="google",
        display_name="Gemini 3.8 Flash-Lite TTS",
        default_voice_id=GEMINI_DEFAULT_VOICE_ID,
        voices=_voices(
            (GEMINI_DEFAULT_VOICE_ID, "Charon"),
            (GEMINI_ALGENIB_VOICE_ID, "Algenib"),
        ),
        price_per_million=GEMINI_38_FLASH_LITE_TTS_LIST_PRICE_PER_MILLION,
        capability_tier=2,
    ),
)

TTS_SELECTABLE_PROVIDERS: frozenset[str] = frozenset(
    {"speechify", "elevenlabs", "cartesia", "google"},
)

TTS_CATALOG_BY_MODEL: dict[str, TtsCatalogModel] = {
    entry.model: entry for entry in TTS_MODEL_CATALOG
}


def get_tts_catalog_model(model: str | None) -> TtsCatalogModel | None:
    normalized = (model or "").strip().lower()
    if not normalized:
        return None
    for entry in TTS_MODEL_CATALOG:
        if entry.model.lower() == normalized:
            return entry
    return None


def default_voice_for_model(model: str | None) -> str:
    entry = get_tts_catalog_model(model)
    if entry is not None:
        return entry.default_voice_id
    provider = tts_provider_for_model(model or DEFAULT_NARRATION_MODEL)
    if provider == "elevenlabs":
        return ELEVENLABS_DEFAULT_VOICE_ID
    if provider == "cartesia":
        return CARTESIA_DEFAULT_VOICE_ID
    if provider == "google":
        return GEMINI_DEFAULT_VOICE_ID
    return "hugh_32"


# Gemini's prebuilt voice names. Only a few are offered in the picker, but any
# of them can be set through AUDIO_NARRATION_VOICE_ID.
GEMINI_PREBUILT_VOICES: frozenset[str] = frozenset(
    {
        "Achernar", "Achird", "Algenib", "Algieba", "Alnilam", "Aoede",
        "Autonoe", "Callirrhoe", "Charon", "Despina", "Enceladus", "Erinome",
        "Fenrir", "Gacrux", "Iapetus", "Kore", "Laomedeia", "Leda", "Orus",
        "Puck", "Pulcherrima", "Rasalgethi", "Sadachbia", "Sadaltager",
        "Schedar", "Sulafat", "Umbriel", "Vindemiatrix", "Zephyr",
        "Zubenelgenubi",
    }
)


def _provider_of_known_voice(voice_id: str) -> str | None:
    if voice_id in GEMINI_PREBUILT_VOICES:
        return "google"
    for entry in TTS_MODEL_CATALOG:
        if any(voice.id == voice_id for voice in entry.voices):
            return entry.provider
    return None


def voice_for_model(voice_id: str | None, model: str | None) -> str:
    """Keep `voice_id` unless it is known to belong to another provider.

    Unknown ids pass through so a voice outside the catalog still works.
    """
    voice = (voice_id or "").strip()
    if not voice:
        return default_voice_for_model(model)
    owner = _provider_of_known_voice(voice)
    if owner is not None and owner != tts_provider_for_model(model or DEFAULT_NARRATION_MODEL):
        return default_voice_for_model(model)
    return voice


def tts_catalog_list_price(model: str | None) -> float | None:
    entry = get_tts_catalog_model(model)
    if entry is None:
        return None
    return entry.price_per_million


def validate_tts_selection(provider: str | None, model: str | None) -> str | None:
    normalized_provider = (provider or "").strip().lower()
    normalized_model = (model or "").strip()

    if normalized_provider not in TTS_SELECTABLE_PROVIDERS:
        return f"Unsupported TTS provider '{provider}'."

    if not normalized_model:
        return "Model is required."

    inferred = tts_provider_for_model(normalized_model)
    if inferred != normalized_provider:
        return (
            f"Model '{normalized_model}' belongs to provider '{inferred}', "
            f"not '{normalized_provider}'."
        )

    entry = get_tts_catalog_model(normalized_model)
    if entry is not None and entry.provider != normalized_provider:
        return (
            f"Model '{normalized_model}' belongs to provider '{entry.provider}', "
            f"not '{normalized_provider}'."
        )

    return None


__all__ = [
    "AUDIO_NARRATION_ACTION",
    "TTS_MODEL_CATALOG",
    "TTS_SELECTABLE_PROVIDERS",
    "TtsCatalogModel",
    "TtsVoice",
    "default_voice_for_model",
    "get_tts_catalog_model",
    "tts_catalog_list_price",
    "validate_tts_selection",
    "voice_for_model",
]
