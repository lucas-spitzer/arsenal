from app.pipeline import (
    STUDY_MATERIAL_TARGET,
    SUPPORTED_TARGET_ARTIFACTS,
    build_pipeline,
    build_study_material_pipeline,
    derive_qngen_assessment_types,
)


def test_build_pipeline_always_includes_intellex_steps() -> None:
    pipeline = build_pipeline([])

    step_names = [step["step"] for step in pipeline]

    assert step_names == [
        "store",
        "parse",
        "normalize-document",
        "trim-document-boundaries",
        "structure-document",
        "restyle-figures",
        "chunk",
        "source-research",
    ]


def test_build_pipeline_appends_selected_targets() -> None:
    pipeline = build_pipeline(
        ["electronic_book", "flashcards", "quizzes", "scenarios"],
    )

    step_names = [step["step"] for step in pipeline]

    assert step_names[-4:] == [
        "create-ebook",
        "generate-flashcards",
        "generate-questions",
        "generate-scenarios",
    ]


def test_electronic_book_target_maps_to_create_ebook() -> None:
    pipeline = build_pipeline(["electronic_book"])
    step_names = [step["step"] for step in pipeline]
    create_ebook = next(step for step in pipeline if step["step"] == "create-ebook")

    assert create_ebook["module"] == "mathesys"
    assert create_ebook["stage_id"] == "create-ebook"
    assert step_names[step_names.index("create-ebook") - 1] == "web-enrichment"


def test_web_enrichment_stays_off_ingest_and_other_targets() -> None:
    assert all(step["step"] != "web-enrichment" for step in build_pipeline([]))
    assert all(
        step["step"] != "web-enrichment"
        for step in build_pipeline(["narration_audio", "wiki_knowledge", "flashcards"])
    )


def test_structuring_stage_versions_are_current() -> None:
    pipeline = build_pipeline([])
    normalize = next(step for step in pipeline if step["step"] == "normalize-document")
    structure = next(step for step in pipeline if step["step"] == "structure-document")
    assert normalize["stage_version"] == "1.1"
    assert structure["stage_version"] == "1.5"


def test_prepare_and_deconstruct_are_gone() -> None:
    step_names = [step["step"] for step in build_pipeline([])]

    assert "prepare-document" not in step_names
    assert "deconstruct-document" not in step_names


def test_extract_knowledge_is_gone() -> None:
    step_names = [step["step"] for step in build_pipeline([])]

    assert "extract-knowledge" not in step_names


def test_wiki_knowledge_appends_transcribe_and_structure_before_qngen() -> None:
    pipeline = build_pipeline(["wiki_knowledge", "flashcards"])
    step_names = [step["step"] for step in pipeline]

    assert step_names[-3:] == [
        "transcribe-wiki-notes",
        "structure-wiki-notes",
        "generate-flashcards",
    ]


def test_ingest_skips_structure_validation() -> None:
    assert all(step["step"] != "validate-structure" for step in build_pipeline([]))
    assert "chapter_source" not in SUPPORTED_TARGET_ARTIFACTS


def test_wiki_json_target_maps_to_export_stage() -> None:
    pipeline = build_pipeline(["wiki_json"])
    export_step = next(step for step in pipeline if step["step"] == "export-wiki-json")

    assert export_step["module"] == "mathesys"
    assert export_step["stage_id"] == "export-wiki-json"


def test_electronic_book_still_validates_before_enrichment() -> None:
    step_names = [step["step"] for step in build_pipeline(["electronic_book"])]
    validate_at = step_names.index("validate-structure")
    enrich_at = step_names.index("web-enrichment")
    ebook_at = step_names.index("create-ebook")

    assert validate_at < enrich_at < ebook_at


def test_study_sheet_is_no_longer_a_target() -> None:
    assert "study_sheet" not in SUPPORTED_TARGET_ARTIFACTS
    assert all(step["step"] != "generate-study-sheet" for step in build_pipeline(["study_sheet"]))


def test_study_material_pipeline_generates_visuals_before_text() -> None:
    steps = [step["step"] for step in build_study_material_pipeline()]

    assert steps == [
        "generate-diagrams",
        "generate-images",
        "generate-text",
        "introduce-theme",
        "organize-components",
        "orchestrate-layout",
    ]
    assert STUDY_MATERIAL_TARGET not in SUPPORTED_TARGET_ARTIFACTS


def test_derive_qngen_assessment_types() -> None:
    assert derive_qngen_assessment_types(["flashcards", "electronic_book"]) == [
        "flashcards",
    ]
    assert derive_qngen_assessment_types(
        ["flashcards", "quizzes", "scenarios"],
    ) == ["flashcards", "quizzes", "scenarios"]
