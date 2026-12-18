from copy import deepcopy
from typing import Any

# Intellex ingest, structure-based. Replaces the old prepare-document +
# deconstruct-document with three structuring stages:
#   normalize -> trim -> structure
# Structure produces the chapter/section model (taking over chapter grouping
# from the removed deconstruct-document). restyle-figures crops each captioned
# figure and redraws it before chunk turns the model into ndr_segments and
# document_chapters. Structure validation runs only when an electronic book is
# requested, immediately before web enrichment.
#
# Knowledge no longer comes from an extraction stage: wiki entries are
# produced by the wiki_knowledge production-run stages, then managed in Academy.
BASE_PIPELINE: list[dict[str, Any]] = [
    {
        "step": "store",
        "type": "deterministic",
        "module": "intellex",
        "status": "pending",
    },
    {
        "step": "parse",
        "type": "stage",
        "module": "intellex",
        "stage_id": "parse",
        "stage_version": "1.0",
        "status": "pending",
    },
    {
        "step": "normalize-document",
        "type": "stage",
        "module": "intellex",
        "stage_id": "normalize-document",
        "stage_version": "1.1",
        "status": "pending",
    },
    {
        "step": "trim-document-boundaries",
        "type": "stage",
        "module": "intellex",
        "stage_id": "trim-document-boundaries",
        "stage_version": "1.0",
        "status": "pending",
    },
    {
        "step": "structure-document",
        "type": "stage",
        "module": "intellex",
        "stage_id": "structure-document",
        "stage_version": "1.5",
        "status": "pending",
    },
    {
        "step": "restyle-figures",
        "type": "stage",
        "module": "intellex",
        "stage_id": "restyle-figures",
        "stage_version": "1.0",
        "status": "pending",
    },
    {
        "step": "chunk",
        "type": "deterministic",
        "module": "intellex",
        "status": "pending",
    },
    {
        "step": "source-research",
        "type": "stage",
        "module": "intellex",
        "stage_id": "source-research",
        "stage_version": "2.1",
        "status": "pending",
    },
]

# Cross-checks the structured book against the PDF text layer. A figure-heavy
# chapter often fails this, so ingest finishes without it. An electronic book
# still stops here before web enrichment.
VALIDATE_STRUCTURE_STEP: dict[str, Any] = {
    "step": "validate-structure",
    "type": "stage",
    "module": "intellex",
    "stage_id": "validate-structure",
    "stage_version": "1.0",
    "status": "pending",
}

# Verifies the extracted profile against the public record (status,
# canonical URL, public publication date) via LLM web search. Inserted
# immediately before create-ebook, and only when an electronic book is
# requested. Skipped per-source when the distribution line marks the
# document non-public.
WEB_ENRICHMENT_STEP: dict[str, Any] = {
    "step": "web-enrichment",
    "type": "stage",
    "module": "intellex",
    "stage_id": "web-enrichment",
    "stage_version": "1.0",
    "status": "pending",
}

OPTIONAL_PIPELINE_STEPS: dict[str, dict[str, Any]] = {
    "electronic_book": {
        "step": "create-ebook",
        "type": "stage",
        "module": "mathesys",
        "stage_id": "create-ebook",
        "stage_version": "1.0",
        "status": "pending",
    },
    "narration_audio": {
        "step": "generate-narration",
        "type": "stage",
        "module": "mathesys",
        "stage_id": "generate-narration",
        "stage_version": "1.0",
        "status": "pending",
    },
    "wiki_json": {
        "step": "export-wiki-json",
        "type": "stage",
        "module": "mathesys",
        "stage_id": "export-wiki-json",
        "stage_version": "1.0",
        "status": "pending",
    },
    "flashcards": {
        "step": "generate-flashcards",
        "type": "stage",
        "module": "qngen",
        "stage_id": "generate-flashcards",
        "stage_version": "2.0",
        "status": "pending",
    },
    "quizzes": {
        "step": "generate-questions",
        "type": "stage",
        "module": "qngen",
        "stage_id": "generate-questions",
        "stage_version": "2.0",
        "status": "pending",
    },
    "scenarios": {
        "step": "generate-scenarios",
        "type": "stage",
        "module": "qngen",
        "stage_id": "generate-scenarios",
        "stage_version": "2.0",
        "status": "pending",
    },
}

# Wiki knowledge is produced by two Intellex stages after ingest, before
# Mathesys/QnGen, so a later QnGen step in the same run can use the new entries.
WIKI_KNOWLEDGE_STEPS: list[dict[str, Any]] = [
    {
        "step": "transcribe-wiki-notes",
        "type": "stage",
        "module": "intellex",
        "stage_id": "transcribe-wiki-notes",
        "stage_version": "1.0",
        "status": "pending",
    },
    {
        "step": "structure-wiki-notes",
        "type": "stage",
        "module": "intellex",
        "stage_id": "structure-wiki-notes",
        "stage_version": "1.0",
        "status": "pending",
    },
]

QNGEN_TARGET_ARTIFACTS = frozenset({"flashcards", "quizzes", "scenarios"})

SUPPORTED_TARGET_ARTIFACTS = frozenset(
    {*OPTIONAL_PIPELINE_STEPS.keys(), "wiki_knowledge"},
)


def derive_qngen_assessment_types(target_artifacts: list[str]) -> list[str]:
    return [
        artifact
        for artifact in ("flashcards", "quizzes", "scenarios")
        if artifact in target_artifacts
    ]


def build_pipeline(target_artifacts: list[str]) -> list[dict[str, Any]]:
    pipeline = [deepcopy(step) for step in BASE_PIPELINE]

    if "wiki_knowledge" in target_artifacts:
        pipeline.extend(deepcopy(step) for step in WIKI_KNOWLEDGE_STEPS)

    for artifact in target_artifacts:
        if artifact == "wiki_knowledge":
            continue
        optional_step = OPTIONAL_PIPELINE_STEPS.get(artifact)

        if optional_step:
            pipeline.append(deepcopy(optional_step))

    ebook_index = next(
        (index for index, step in enumerate(pipeline) if step["step"] == "create-ebook"),
        None,
    )
    if ebook_index is not None:
        pipeline.insert(ebook_index, deepcopy(WEB_ENRICHMENT_STEP))
        pipeline.insert(ebook_index, deepcopy(VALIDATE_STRUCTURE_STEP))

    return pipeline


STUDY_MATERIAL_TARGET = "study_material"

# Study Material runs have no sources. Visual components generate before text so
# the text model can write around what already exists; the last three steps
# are the orchestrator's work.
STUDY_MATERIAL_PIPELINE: list[dict[str, Any]] = [
    {
        "step": "generate-diagrams",
        "type": "stage",
        "module": "mathesys",
        "stage_id": "generate-diagrams",
        "stage_version": "1.0",
        "status": "pending",
    },
    {
        "step": "generate-images",
        "type": "stage",
        "module": "mathesys",
        "stage_id": "generate-images",
        "stage_version": "1.0",
        "status": "pending",
    },
    {
        "step": "generate-text",
        "type": "stage",
        "module": "mathesys",
        "stage_id": "generate-text",
        "stage_version": "1.0",
        "status": "pending",
    },
    {
        "step": "introduce-theme",
        "type": "deterministic",
        "module": "mathesys",
        "status": "pending",
    },
    {
        "step": "organize-components",
        "type": "deterministic",
        "module": "mathesys",
        "status": "pending",
    },
    {
        "step": "orchestrate-layout",
        "type": "stage",
        "module": "mathesys",
        "stage_id": "orchestrate-layout",
        "stage_version": "1.0",
        "status": "pending",
    },
]

STUDY_MATERIAL_RENDER_STEP: dict[str, Any] = {
    "step": "render-pdf",
    "type": "deterministic",
    "module": "mathesys",
    "status": "pending",
}


def build_study_material_pipeline() -> list[dict[str, Any]]:
    return [deepcopy(step) for step in STUDY_MATERIAL_PIPELINE]


KNOWLEDGE_STRUCTURE_TARGET = "knowledge_structure"
KNOWLEDGE_DRAFT_TARGET = "knowledge_draft"
KNOWLEDGE_VISUAL_TARGET = "knowledge_visuals"

ATTACH_VISUALS_STEP: dict[str, Any] = {
    "step": "attach-visuals",
    "type": "deterministic",
    "module": "qngen",
    "status": "pending",
}


def build_knowledge_structure_pipeline() -> list[dict[str, Any]]:
    return [deepcopy(step) for step in WIKI_KNOWLEDGE_STEPS]


def build_knowledge_draft_pipeline(
    *,
    flashcards: bool,
    questions: bool,
    scenarios: bool,
) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []
    if flashcards:
        steps.append(deepcopy(OPTIONAL_PIPELINE_STEPS["flashcards"]))
    if questions:
        steps.append(deepcopy(OPTIONAL_PIPELINE_STEPS["quizzes"]))
    if scenarios:
        steps.append(deepcopy(OPTIONAL_PIPELINE_STEPS["scenarios"]))
    steps.append(deepcopy(ATTACH_VISUALS_STEP))
    return steps


def build_knowledge_visual_pipeline() -> list[dict[str, Any]]:
    return [deepcopy(ATTACH_VISUALS_STEP)]
