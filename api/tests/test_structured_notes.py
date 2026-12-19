import json
from pathlib import Path

import pytest

from app.intellex.wiki_candidates import WikiCandidate, promote_candidates
from app.knowledge.structured_notes import StructuredNotesError, parse_structured_notes

FIXTURE = Path(__file__).parent / "fixtures" / "warfighting-chapter-1.json"


def test_a_repeated_abbreviation_keeps_the_first_and_adds_a_new_title() -> None:
    notes = parse_structured_notes(
        json.dumps(
            {
                "abbreviations": [
                    {"abbreviation": "MAC", "title": "Media Access Control", "definition": "A hardware address."},
                    {"abbreviation": "MAC", "title": "Message Authentication Code", "definition": "A tag on a message."},
                    {"abbreviation": "MAC", "title": "Media Access Control", "definition": "A hardware address."},
                ],
            },
        ),
    )
    assert notes is not None
    assert len(notes.entries) == 1
    assert notes.entries[0]["label"] == "MAC"
    assert notes.entries[0]["definition"] == "A hardware address."
    assert notes.entries[0]["aliases"] == ["Media Access Control", "Message Authentication Code"]


def test_lists_is_the_canonical_list_key() -> None:
    notes = parse_structured_notes(
        json.dumps(
            {
                "lists": [
                    {
                        "concept": "The three MAGTFs",
                        "overview": "Marine air-ground task forces by size.",
                        "items": [{"name": "MEF", "details": "The largest."}],
                    },
                ],
            },
        ),
    )
    assert notes is not None
    assert notes.entries[0]["entry_kind"] == "list"
    assert notes.entries[0]["label"] == "The three MAGTFs"
    assert notes.entries[0]["items"][0]["name"] == "MEF"


def test_key_lists_is_still_read_as_lists() -> None:
    notes = parse_structured_notes(
        json.dumps(
            {
                "key_lists": [
                    {
                        "concept": "The three MAGTFs",
                        "overview": "Marine air-ground task forces by size.",
                        "items": [{"name": "MEF", "details": "The largest."}],
                    },
                ],
            },
        ),
    )
    assert notes is not None
    assert notes.entries[0]["entry_kind"] == "list"
    assert notes.entries[0]["label"] == "The three MAGTFs"


def test_lists_and_key_lists_together_are_rejected() -> None:
    with pytest.raises(StructuredNotesError, match="both lists and key_lists"):
        parse_structured_notes(
            json.dumps(
                {
                    "lists": [
                        {
                            "concept": "The three MAGTFs",
                            "overview": "By size.",
                            "items": [{"name": "MEF", "details": "The largest."}],
                        },
                    ],
                    "key_lists": [
                        {
                            "concept": "Forms of Friction",
                            "overview": "Kinds of resistance.",
                            "items": [{"name": "Physical", "details": "Terrain."}],
                        },
                    ],
                },
            ),
        )


def test_optional_source_is_kept_on_each_kind() -> None:
    notes = parse_structured_notes(
        json.dumps(
            {
                "terms": [
                    {
                        "term": "Friction",
                        "definition": "Resistance that slows action.",
                        "source": "MCDP 1 Warfighting",
                    },
                ],
                "lists": [
                    {
                        "concept": "Forms of Friction",
                        "overview": "Kinds of resistance.",
                        "items": [{"name": "Physical", "details": "Terrain."}],
                        "source": "MCDP 1 Warfighting",
                    },
                ],
                "abbreviations": [
                    {
                        "abbreviation": "MEF",
                        "title": "Marine Expeditionary Force",
                        "definition": "The largest MAGTF.",
                        "source": "MCDP 1 Warfighting",
                    },
                ],
                "elos": [
                    {
                        "elo": "Explain friction.",
                        "response": "Friction resists every action.",
                        "source": "MCDP 1 Warfighting",
                    },
                ],
                "compares": [
                    {
                        "a": "Offense",
                        "b": "Defense",
                        "overview": "Two forms of combat.",
                        "diffs": [{"dimension": "Initiative", "a": "Seizes it.", "b": "Yields it."}],
                        "source": "MCDP 1 Warfighting",
                    },
                ],
                "questions": [
                    {
                        "question": "What resists action?",
                        "correct": ["Friction"],
                        "distractors": ["Tempo"],
                        "source": "MCDP 1 Warfighting",
                    },
                ],
            },
        ),
    )
    assert notes is not None
    assert {entry["source"] for entry in notes.entries} == {"MCDP 1 Warfighting"}
    assert notes.questions[0]["source"] == "MCDP 1 Warfighting"


def test_warfighting_notes_become_terms_and_lists() -> None:
    notes = parse_structured_notes(FIXTURE.read_text())
    assert notes is not None

    terms = [entry for entry in notes.entries if entry["entry_kind"] == "term"]
    lists = [entry for entry in notes.entries if entry["entry_kind"] == "list"]
    assert len(terms) == 23
    assert len(lists) == 5

    friction = next(entry for entry in terms if entry["label"] == "Friction")
    assert friction["definition"].startswith("The collective force that resists all action")
    assert friction["significance"]
    assert friction["category"] == "Characteristics of War"

    characteristics = next(entry for entry in lists if entry["label"] == "Essential Characteristics of War")
    friction_item = next(item for item in characteristics["items"] if item["name"] == "Friction")
    assert friction_item["details"] != friction["definition"]
    assert characteristics["definition"].startswith("The fundamental environmental attributes")

    assert all(entry["label"] != "Human Will" for entry in terms)
    human_factors = next(entry for entry in lists if entry["label"] == "Human Factors in Combat")
    human_will = next(item for item in human_factors["items"] if item["name"] == "Human Will")
    assert human_will["details"].startswith("The central driving force")


def test_list_item_details_do_not_replace_the_term_definition() -> None:
    notes = parse_structured_notes(FIXTURE.read_text())
    assert notes is not None
    candidates = [
        WikiCandidate(
            label=entry["label"],
            definition=entry["definition"],
            entry_kind=entry["entry_kind"],
            significance=entry["significance"],
            category=entry["category"],
            items=entry["items"],
        )
        for entry in notes.entries
        if entry["label"] in {"Friction", "Essential Characteristics of War"}
    ]

    inserts, updates, conflicted = promote_candidates(
        workspace_id="ws-1",
        candidates=candidates,
        existing_entries=[],
    )

    assert updates == []
    assert conflicted == []
    by_label = {row["preferred_label"]: row for row in inserts}
    assert by_label["Friction"]["definition"].startswith("The collective force that resists all action")
    assert by_label["Essential Characteristics of War"]["entry_kind"] == "list"
    assert by_label["Essential Characteristics of War"]["canonical_slug"] == "essential-characteristics-of-war"


def test_entries_array_still_imports() -> None:
    raw = json.dumps(
        [
            {
                "label": "Tempo",
                "definition": "The rate of operations.",
                "entry_kind": "concept",
                "significance": "A competitive dynamic.",
            },
        ],
    )
    notes = parse_structured_notes(raw)
    assert notes is not None
    assert notes.entries[0]["entry_kind"] == "term"
    assert notes.entries[0]["significance"] == "A competitive dynamic."


def test_chapter_elos_stay_a_separate_kind() -> None:
    commission = "Explain the moral and professional obligations reposed in a USMC officer by the Commission."
    oath = "Explain the relationship between the Officer Oath, public trust, and the concept of unlimited liability."
    trust = "Identify the Marine Corps doctrine on Special Trust and Confidence and the officer's obligation under Paragraph 1100."
    notes = parse_structured_notes(
        json.dumps(
            {
                "metadata": {"document_title": "The Armed Forces Officer - Chapter 1"},
                "elos": [
                    {"elo": commission, "response": "A commission is a grant of authority."},
                    {"elo": oath, "response": "The oath commits the officer to unlimited liability."},
                    {"elo": trust, "response": "Paragraph 1100 defines special trust."},
                ],
                "terms": [
                    {
                        "term": "Special Trust and Confidence",
                        "elo_reference": commission,
                        "definition": "The presumption of character that underwrites command.",
                    },
                ],
                "lists": [
                    {
                        "concept": "The Four Commissioning Virtues",
                        "elo_reference": commission,
                        "overview": "The qualities attested in every commission.",
                        "items": [{"name": "Patriotism", "details": "Devotion to the nation."}],
                    },
                ],
            },
        ),
    )
    assert notes is not None

    elos = [entry for entry in notes.entries if entry["entry_kind"] == "elo"]
    terms = [entry for entry in notes.entries if entry["entry_kind"] == "term"]
    lists = [entry for entry in notes.entries if entry["entry_kind"] == "list"]
    assert [entry["label"] for entry in elos] == [commission, oath, trust]
    assert [entry["elo_index"] for entry in elos] == [0, 1, 2]
    assert elos[0]["definition"] == "A commission is a grant of authority."
    assert terms[0]["elo_reference"] == commission
    assert lists[0]["elo_reference"] == commission

    candidates = [
        WikiCandidate(
            label=entry["label"],
            definition=entry["definition"],
            entry_kind=entry["entry_kind"],
        )
        for entry in notes.entries
    ]
    inserts, updates, conflicted = promote_candidates(
        workspace_id="ws-1",
        candidates=candidates,
        existing_entries=[],
    )
    assert updates == []
    assert conflicted == []
    promoted = {row["preferred_label"]: row for row in inserts}
    assert promoted[commission]["entry_kind"] == "elo"
    assert promoted["Special Trust and Confidence"]["entry_kind"] == "term"
    assert promoted["The Four Commissioning Virtues"]["entry_kind"] == "list"


def test_question_pack_becomes_abbreviations_and_questions() -> None:
    notes = parse_structured_notes(
        json.dumps(
            {
                "abbreviations": [
                    {
                        "abbreviation": "MEF",
                        "title": "Marine Expeditionary Force",
                        "definition": "The largest MAGTF.",
                        "category": "MAGTF",
                    },
                ],
                "questions": [
                    {
                        "question": "What does MEF stand for?",
                        "abbreviation": "mef",
                        "correct": "Marine Expeditionary Force",
                        "distractors": [{"text": "Marine Expeditionary Brigade", "misconception": "That is an MEB."}],
                    },
                ],
            },
        ),
    )
    assert notes is not None
    assert notes.entries[0]["entry_kind"] == "abbreviation"
    assert notes.entries[0]["label"] == "MEF"
    assert notes.entries[0]["aliases"] == ["Marine Expeditionary Force"]
    assert notes.entries[0]["significance"] == "Marine Expeditionary Force"
    assert notes.entries[0]["category"] == "MAGTF"
    question = notes.questions[0]
    assert question["format"] == "multiple_choice"
    assert question["pool"]["correct"] == ["Marine Expeditionary Force"]
    assert question["citation"] == {"kind": "abbreviation", "label": "mef"}


def test_compares_become_compare_entries() -> None:
    notes = parse_structured_notes(
        json.dumps(
            {
                "compares": [
                    {
                        "a": "Offense",
                        "b": "Defense",
                        "overview": "Two complementary forms of combat.",
                        "category": "Forms of Combat",
                        "importance": "essential",
                        "diffs": [
                            {
                                "dimension": "Initiative",
                                "a": "Seizes and retains it.",
                                "b": "Yields it until the counterstroke.",
                            },
                        ],
                    },
                ],
                "questions": [
                    {
                        "question": "Which form of combat seizes initiative?",
                        "compare": "Offense vs Defense",
                        "correct": ["Offense"],
                        "distractors": ["Defense"],
                    },
                ],
            },
        ),
    )
    assert notes is not None
    compare = notes.entries[0]
    assert compare["entry_kind"] == "compare"
    assert compare["label"] == "Offense vs Defense"
    assert compare["definition"] == "Two complementary forms of combat."
    assert compare["aliases"] == ["Offense", "Defense"]
    assert compare["items"] == [
        {
            "name": "Initiative",
            "a": "Seizes and retains it.",
            "b": "Yields it until the counterstroke.",
        },
    ]
    assert notes.questions[0]["citation"] == {"kind": "compare", "label": "Offense vs Defense"}

    inserts, updates, conflicted = promote_candidates(
        workspace_id="ws-1",
        candidates=[
            WikiCandidate(
                label=compare["label"],
                definition=compare["definition"],
                entry_kind=compare["entry_kind"],
                items=compare["items"],
                aliases=compare["aliases"],
                category=compare["category"],
                importance=compare["importance"],
            ),
        ],
        existing_entries=[],
    )
    assert updates == []
    assert conflicted == []
    row = inserts[0]
    assert row["entry_kind"] == "compare"
    assert row["preferred_label"] == "Offense vs Defense"
    assert row["items"] == compare["items"]
    assert row["aliases"] == ["Offense", "Defense"]


def test_compare_without_diffs_is_rejected() -> None:
    with pytest.raises(StructuredNotesError):
        parse_structured_notes(
            json.dumps(
                {
                    "compares": [
                        {"a": "Offense", "b": "Defense", "diffs": []},
                    ],
                },
            ),
        )


def test_question_keeps_a_citation_that_is_not_in_the_file() -> None:
    notes = parse_structured_notes(
        json.dumps(
            {
                "questions": [
                    {
                        "question": "What does MEF stand for?",
                        "abbreviation": "MEF",
                        "correct": ["Marine Expeditionary Force"],
                        "distractors": [{"text": "Marine Expeditionary Brigade"}],
                    },
                ],
            },
        ),
    )
    assert notes is not None
    assert notes.questions[0]["citation"] == {"kind": "abbreviation", "label": "MEF"}
    assert notes.questions[0]["image"] is None


def test_question_image_is_a_filename_or_an_object_with_alt() -> None:
    named = parse_structured_notes(
        json.dumps(
            {
                "questions": [
                    {
                        "question": "What does the picture show?",
                        "correct": ["A column"],
                        "distractors": ["A line"],
                        "image": "figure.png",
                    },
                ],
            },
        ),
    )
    assert named is not None
    assert named.questions[0]["image"] == {"filename": "figure.png", "alt": ""}

    described = parse_structured_notes(
        json.dumps(
            {
                "questions": [
                    {
                        "question": "What does the picture show?",
                        "correct": ["A column"],
                        "distractors": ["A line"],
                        "image": {"filename": "figure.png", "alt": "A formation"},
                    },
                ],
            },
        ),
    )
    assert described is not None
    assert described.questions[0]["image"] == {"filename": "figure.png", "alt": "A formation"}


def test_question_image_filename_must_not_be_a_path() -> None:
    with pytest.raises(StructuredNotesError, match="not a path"):
        parse_structured_notes(
            json.dumps(
                {
                    "questions": [
                        {
                            "question": "What does the picture show?",
                            "correct": ["A column"],
                            "distractors": ["A line"],
                            "image": "images/figure.png",
                        },
                    ],
                },
            ),
        )
    with pytest.raises(StructuredNotesError, match="needs a filename"):
        parse_structured_notes(
            json.dumps(
                {
                    "questions": [
                        {
                            "question": "What does the picture show?",
                            "correct": ["A column"],
                            "distractors": ["A line"],
                            "image": {"alt": "A formation"},
                        },
                    ],
                },
            ),
        )


def test_short_answer_needs_criteria() -> None:
    notes = parse_structured_notes(
        json.dumps(
            {
                "questions": [
                    {
                        "question": "What is friction?",
                        "format": "short_answer",
                        "criteria": [
                            "Names the force that resists action",
                            "Says it is present in every war",
                        ],
                        "explanation": "Friction resists every action in war.",
                    },
                ],
            },
        ),
    )
    assert notes is not None
    question = notes.questions[0]
    assert question["format"] == "short_answer"
    assert question["criteria"] == [
        "Names the force that resists action",
        "Says it is present in every war",
    ]
    assert question["pool"]["correct"] == []
    assert question["explanation"] == "Friction resists every action in war."

    with pytest.raises(StructuredNotesError, match="at least one criterion"):
        parse_structured_notes(
            json.dumps(
                {
                    "questions": [
                        {
                            "question": "What is friction?",
                            "format": "short_answer",
                            "criteria": [],
                        },
                    ],
                },
            ),
        )
