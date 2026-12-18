# Shared LLM defaults — kept outside app.services.llm to avoid import cycles with config.
HAIKU_55_MODEL = "claude-haiku-5-5"
SONNET_55_MODEL = "claude-sonnet-5-5"
OPUS_55_MODEL = "claude-opus-5-5"
GPT_6_ASTRA_MODEL = "gpt-6.3-astra"
GPT_6_SOL_MODEL = "gpt-6.2-sol"
GPT_6_LUNA_MODEL = "gpt-6-luna"
GEMINI_38_FLASH_MODEL = "gemini-3.8-flash"
GEMINI_31_PRO_MODEL = "gemini-3.1-pro-preview"
GEMINI_4_CARBON_MODEL = "gemini-4-carbon"
# Image generation (Study Material image components).
# 2.6 is the default. 2.5 stays callable for saved components and env pins.
OPENAI_IMAGE_FLARE_MODEL = "gpt-image-2.6-flare"
OPENAI_IMAGE_SUNBURST_MODEL = "gpt-image-2.6-sunburst"
OPENAI_IMAGE_FLARE_25_MODEL = "gpt-image-2.5-flare"
OPENAI_IMAGE_SUNBURST_25_MODEL = "gpt-image-2.5-sunburst"
GEMINI_NANO_BANANA_3_MODEL = "gemini-nano-banana-3"
GEMINI_NANO_BANANA_21_MODEL = "gemini-nano-banana-2.1"
GEMINI_3_PRO_IMAGE_MODEL = "gemini-3-pro-image"
GROK_IMAGINE_IMAGE_2_MODEL = "grok-imagine-image-2.0"
# Constructor fallback when an OpenAI client is built without a model.
# Per-action defaults live in env vars (SOURCE_RESEARCH_MODEL, etc.).
DEFAULT_OPENAI_MODEL = GPT_6_LUNA_MODEL

# Stable names for local .env. A version bump changes the id on the right.
# The name on the left stays, so that file does not need a matching edit.
MODEL_FAMILIES: dict[str, str] = {
    "astra": GPT_6_ASTRA_MODEL,
    "luna": GPT_6_LUNA_MODEL,
    "sol": GPT_6_SOL_MODEL,
    "haiku": HAIKU_55_MODEL,
    "opus": OPUS_55_MODEL,
    "sonnet": SONNET_55_MODEL,
    "gemini-flash": GEMINI_38_FLASH_MODEL,
    "gemini-pro": GEMINI_31_PRO_MODEL,
    # Argon was deprecated 2026-12-15 and routes to Carbon. The family name
    # stays so an existing .env pin of ``argon`` follows the replacement.
    "argon": GEMINI_4_CARBON_MODEL,
    "carbon": GEMINI_4_CARBON_MODEL,
}
