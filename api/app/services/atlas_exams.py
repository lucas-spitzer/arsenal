"""Full Practice and Subject exam question assembly."""

from __future__ import annotations

import random
from typing import Any

from app.knowledge.answer_pool import AnswerPoolError, draw, pool_or_none

FULL_PRACTICE_SIZE = 30
SUBJECT_EXAM_SIZE = 10
WARFIGHTING_QUOTA = 10
LAND_NAV_QUOTA = 5
OTHER_QUOTA = 15
FULL_PRACTICE_SHORT_ANSWER_TARGET = 5
SUBJECT_EXAM_SHORT_ANSWER_TARGET = 2
SHORT_ANSWER = "short_answer"

# Mild floors (~30%): reserve unseen and weak seats, then fill by weight.
EXAM_10_UNSEEN_FLOOR = 2
EXAM_10_WEAK_FLOOR = 1
EXAM_10_MASTERED_CAP = 2
LAND_NAV_UNSEEN_FLOOR = 1
LAND_NAV_WEAK_FLOOR = 1
LAND_NAV_MASTERED_CAP = 1
OTHER_UNSEEN_FLOOR = 3
OTHER_WEAK_FLOOR = 2
OTHER_MASTERED_CAP = 3

PROGRESS_BUCKETS = ("unseen", "weak", "learning", "mastered")
_SPILL_ORDER = ("weak", "unseen", "learning", "mastered")
_BUCKET_BASE = {"unseen": 8, "weak": 10, "learning": 4, "mastered": 1}
_MISS_WEIGHT_CAP = 5

WARFIGHTING_SOURCE = "MCDP 1 Warfighting"
LAND_NAV_LESSON = "Land Navigation"

# Exact labels only: "MCDP 1-1", "MCDP 1-2", and "MCDP 1-4" are other publications.
WARFIGHTING_LABELS = frozenset({"mcdp 1 warfighting", "mcdp 1", "warfighting"})


class ExamAssemblyError(Exception):
    def __init__(self, detail: str) -> None:
        self.detail = detail
        super().__init__(detail)


def normalize_label(value: str | None) -> str:
    return " ".join((value or "").split()).casefold()


def source_label(source: dict[str, Any]) -> str:
    meta = source.get("source_metadata")
    if isinstance(meta, dict):
        display = meta.get("display_name")
        if isinstance(display, str) and display.strip():
            return display.strip()
    filename = str(source.get("filename") or "").strip()
    if "." in filename:
        return filename.rsplit(".", 1)[0]
    return filename or "Untitled source"


def is_warfighting_source(source: dict[str, Any]) -> bool:
    return normalize_label(source_label(source)) in WARFIGHTING_LABELS


def is_tactics_source(source: dict[str, Any]) -> bool:
    """MCDP 1-3 Tactics. Other 1-series publications are separate subjects."""
    slug = str(source.get("slug") or "").casefold()
    if "1-3" in slug and "tactic" in slug:
        return True
    label = normalize_label(source_label(source))
    return "1-3" in label and "tactic" in label


def is_land_nav_lesson(lesson: dict[str, Any]) -> bool:
    return normalize_label(str(lesson.get("title") or "")) == normalize_label(LAND_NAV_LESSON)


def subject_key(kind: str, subject_id: str) -> str:
    return f"{kind}:{subject_id}"


def quiz_kind(quiz: dict[str, Any]) -> str:
    return str(quiz.get("subtype") or quiz.get("question_type") or "multiple_choice")


def is_short_answer_quiz(quiz: dict[str, Any]) -> bool:
    return quiz_kind(quiz) == SHORT_ANSWER


def has_grading_criteria(quiz: dict[str, Any]) -> bool:
    return any(str(item).strip() for item in (quiz.get("evaluation_criteria") or []))


def eligible_quizzes(quizzes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Choice items with a usable stem and answer, plus gradable short answers."""
    out: list[dict[str, Any]] = []
    for quiz in quizzes:
        question = str(quiz.get("question") or "").strip()
        if not question:
            continue
        if is_short_answer_quiz(quiz):
            if has_grading_criteria(quiz):
                out.append(quiz)
            continue
        options = quiz.get("options")
        pool = pool_or_none(quiz.get("answer_pool"))
        if pool is None and (not isinstance(options, list) or len(options) < 2):
            continue
        out.append(quiz)
    return out


def choice_quizzes(quizzes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [quiz for quiz in quizzes if not is_short_answer_quiz(quiz)]


def short_answer_quizzes(quizzes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [quiz for quiz in quizzes if is_short_answer_quiz(quiz)]


def quizzes_for_source(quizzes: list[dict[str, Any]], source_id: str) -> list[dict[str, Any]]:
    return [quiz for quiz in quizzes if str(quiz.get("source_id") or "") == source_id]


def quizzes_for_lesson(quizzes: list[dict[str, Any]], lesson_id: str) -> list[dict[str, Any]]:
    return [quiz for quiz in quizzes if str(quiz.get("lesson_id") or "") == lesson_id]


def quizzes_for_lesson_home(quizzes: list[dict[str, Any]], lesson: dict[str, Any]) -> list[dict[str, Any]]:
    """Questions on the class, or on the source that class now lives on."""
    lesson_id = str(lesson.get("id") or "")
    source_id = str(lesson.get("source_id") or "")
    seen: set[str] = set()
    matched: list[dict[str, Any]] = []
    for quiz in quizzes:
        quiz_id = str(quiz.get("id") or "")
        if not quiz_id or quiz_id in seen:
            continue
        on_lesson = lesson_id and str(quiz.get("lesson_id") or "") == lesson_id
        on_source = source_id and str(quiz.get("source_id") or "") == source_id
        if on_lesson or on_source:
            seen.add(quiz_id)
            matched.append(quiz)
    return matched


def draw_shown_question(quiz: dict[str, Any], rng: random.Random) -> dict[str, Any]:
    subtype = quiz_kind(quiz)
    if subtype == SHORT_ANSWER:
        return {
            "quiz_id": str(quiz["id"]),
            "question": str(quiz.get("question") or ""),
            "options": [],
            "subtype": SHORT_ANSWER,
        }
    pool = pool_or_none(quiz.get("answer_pool"))
    if pool is not None:
        try:
            drawn = draw(pool, subtype, rng=rng)
            return {
                "quiz_id": str(quiz["id"]),
                "question": drawn.question or str(quiz.get("question") or ""),
                "options": list(drawn.options),
                "subtype": subtype,
            }
        except AnswerPoolError:
            pass
    options = [str(option) for option in (quiz.get("options") or [])]
    shuffled = list(options)
    rng.shuffle(shuffled)
    return {
        "quiz_id": str(quiz["id"]),
        "question": str(quiz.get("question") or ""),
        "options": shuffled,
        "subtype": subtype,
    }


def progress_bucket(row: dict[str, Any] | None) -> str:
    """Classify one student's progress row. Missing or untouched rows are unseen.

    A later miss does not clear mastery: mastered rows stay mastered.
    """
    if not row:
        return "unseen"
    if row.get("mastered_at"):
        return "mastered"
    correct = int(row.get("correct_count") or 0)
    incorrect = int(row.get("incorrect_count") or 0)
    if incorrect > 0:
        return "weak"
    if correct <= 0:
        return "unseen"
    return "learning"


def selection_mix(
    quiz_ids: list[str],
    progress_by_quiz: dict[str, dict[str, Any]] | None = None,
) -> dict[str, int]:
    progress = progress_by_quiz or {}
    mix = {bucket: 0 for bucket in PROGRESS_BUCKETS}
    for quiz_id in quiz_ids:
        mix[progress_bucket(progress.get(quiz_id))] += 1
    return mix


def _question_weight(row: dict[str, Any] | None) -> int:
    bucket = progress_bucket(row)
    misses = 0 if bucket == "unseen" or row is None else int(row.get("incorrect_count") or 0)
    return _BUCKET_BASE[bucket] * (1 + min(misses, _MISS_WEIGHT_CAP))


def _fit_floor_counts(unseen_need: int, weak_need: int, seats: int) -> tuple[int, int]:
    """Shrink floor requests so they fit in `seats`, keeping weak seats first."""
    seats = max(seats, 0)
    weak = min(max(weak_need, 0), seats)
    unseen = min(max(unseen_need, 0), seats - weak)
    return unseen, weak


def _weighted_choice(
    available: list[dict[str, Any]],
    rng: random.Random,
    progress_by_quiz: dict[str, dict[str, Any]],
    *,
    mastered_room: int | None = None,
) -> dict[str, Any]:
    candidates = available
    if mastered_room is not None and mastered_room <= 0:
        non_mastered = [
            quiz
            for quiz in available
            if progress_bucket(progress_by_quiz.get(str(quiz["id"]))) != "mastered"
        ]
        if non_mastered:
            candidates = non_mastered
    weights = [_question_weight(progress_by_quiz.get(str(quiz["id"]))) for quiz in candidates]
    return rng.choices(candidates, weights=weights, k=1)[0]


def _sample_progress_aware(
    pool: list[dict[str, Any]],
    count: int,
    rng: random.Random,
    used: set[str],
    progress_by_quiz: dict[str, dict[str, Any]],
    floors: dict[str, int],
    mastered_cap: int,
) -> list[dict[str, Any]]:
    """Reserve unseen/weak floors, spill gaps, then weighted-fill the rest.

    Empty floor buckets spill Weak → Unseen → Learning → Mastered.
    Mastered questions stay under the cap while any other bucket can fill the seat.
    """
    if count <= 0:
        return []
    available = [quiz for quiz in pool if str(quiz["id"]) not in used]
    if len(available) < count:
        raise ExamAssemblyError(
            f"Need {count} eligible questions but only {len(available)} remain in this pool.",
        )

    by_bucket: dict[str, list[dict[str, Any]]] = {bucket: [] for bucket in PROGRESS_BUCKETS}
    for quiz in available:
        by_bucket[progress_bucket(progress_by_quiz.get(str(quiz["id"])))].append(quiz)

    picked: list[dict[str, Any]] = []
    picked_ids: set[str] = set()
    mastered_cap = max(0, mastered_cap)

    def mastered_count() -> int:
        return sum(
            1
            for quiz in picked
            if progress_bucket(progress_by_quiz.get(str(quiz["id"]))) == "mastered"
        )

    def take(bucket: str, needed: int, *, respect_cap: bool) -> int:
        if needed <= 0:
            return 0
        candidates = [quiz for quiz in by_bucket[bucket] if str(quiz["id"]) not in picked_ids]
        if bucket == "mastered" and respect_cap:
            room = mastered_cap - mastered_count()
            if room <= 0:
                return 0
            needed = min(needed, room)
        needed = min(needed, len(candidates))
        if needed <= 0:
            return 0
        chosen = rng.sample(candidates, needed)
        picked.extend(chosen)
        picked_ids.update(str(quiz["id"]) for quiz in chosen)
        return len(chosen)

    unseen_need, weak_need = _fit_floor_counts(floors.get("unseen", 0), floors.get("weak", 0), count)
    weak_got = take("weak", weak_need, respect_cap=True)
    unseen_got = take("unseen", unseen_need, respect_cap=True)
    shortfall = (weak_need - weak_got) + (unseen_need - unseen_got)
    for bucket in _SPILL_ORDER:
        if shortfall <= 0:
            break
        shortfall -= take(bucket, shortfall, respect_cap=True)
    if shortfall > 0:
        take("mastered", shortfall, respect_cap=False)

    while len(picked) < count:
        rest = [quiz for quiz in available if str(quiz["id"]) not in picked_ids]
        if not rest:
            break
        candidates = rest
        if mastered_count() >= mastered_cap:
            non_mastered = [
                quiz
                for quiz in rest
                if progress_bucket(progress_by_quiz.get(str(quiz["id"]))) != "mastered"
            ]
            if non_mastered:
                candidates = non_mastered
        weights = [_question_weight(progress_by_quiz.get(str(quiz["id"]))) for quiz in candidates]
        choice = rng.choices(candidates, weights=weights, k=1)[0]
        picked.append(choice)
        picked_ids.add(str(choice["id"]))

    for quiz in picked:
        used.add(str(quiz["id"]))
    return picked


def _subject_meta(subject: dict[str, Any]) -> dict[str, str]:
    return {"kind": str(subject["kind"]), "id": str(subject["id"]), "name": str(subject["name"])}


def _quiz_home_meta(
    quiz: dict[str, Any],
    sources: list[dict[str, Any]],
    lessons: list[dict[str, Any]],
) -> dict[str, str]:
    source_id = str(quiz.get("source_id") or "")
    if source_id:
        source = next((row for row in sources if str(row.get("id") or "") == source_id), None)
        name = source_label(source) if source else "Untitled source"
        return {"kind": "source", "id": source_id, "name": name}
    lesson_id = str(quiz.get("lesson_id") or "")
    if lesson_id:
        lesson = next((row for row in lessons if str(row.get("id") or "") == lesson_id), None)
        title = str((lesson or {}).get("title") or "").strip() or "Untitled source"
        return {"kind": "lesson", "id": lesson_id, "name": title}
    return {"kind": "source", "id": "", "name": "Untitled source"}


def _shown_exam_item(
    quiz: dict[str, Any],
    rng: random.Random,
    subject: dict[str, Any],
) -> dict[str, Any]:
    item = draw_shown_question(quiz, rng)
    item.update(
        {
            "subject_kind": subject["kind"],
            "subject_id": subject["id"],
            "subject_name": subject["name"],
            "visual": quiz.get("visual") if isinstance(quiz.get("visual"), dict) else None,
        }
    )
    return item


def _pick_other_quota(
    other_subjects: dict[str, dict[str, Any]],
    *,
    quota: int,
    rng: random.Random,
    used: set[str],
    progress_by_quiz: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """One weighted question from each other class, then a floor-aware fill."""
    if quota <= 0:
        return [], []
    picked: list[dict[str, Any]] = []
    meta: list[dict[str, Any]] = []
    subject_for_quiz: dict[str, dict[str, str]] = {}
    for subject in other_subjects.values():
        label = _subject_meta(subject)
        for quiz in subject["pool"]:
            subject_for_quiz[str(quiz["id"])] = label

    mastered_picked = 0
    subject_items = list(other_subjects.values())
    rng.shuffle(subject_items)
    for subject in subject_items:
        if len(picked) >= quota:
            break
        available = [quiz for quiz in subject["pool"] if str(quiz["id"]) not in used]
        if not available:
            continue
        quiz = _weighted_choice(
            available,
            rng,
            progress_by_quiz,
            mastered_room=OTHER_MASTERED_CAP - mastered_picked,
        )
        if progress_bucket(progress_by_quiz.get(str(quiz["id"]))) == "mastered":
            mastered_picked += 1
        used.add(str(quiz["id"]))
        picked.append(quiz)
        meta.append(dict(subject_for_quiz[str(quiz["id"])]))

    remaining_needed = quota - len(picked)
    if remaining_needed <= 0:
        return picked, meta

    already = selection_mix([str(quiz["id"]) for quiz in picked], progress_by_quiz)
    extra = _sample_progress_aware(
        [
            quiz
            for subject in other_subjects.values()
            for quiz in subject["pool"]
            if str(quiz["id"]) not in used
        ],
        remaining_needed,
        rng,
        used,
        progress_by_quiz,
        {
            "unseen": max(0, OTHER_UNSEEN_FLOOR - already["unseen"]),
            "weak": max(0, OTHER_WEAK_FLOOR - already["weak"]),
        },
        max(0, OTHER_MASTERED_CAP - already["mastered"]),
    )
    for quiz in extra:
        picked.append(quiz)
        meta.append(dict(subject_for_quiz[str(quiz["id"])]))
    return picked, meta


def assemble_subject_exam(
    quizzes: list[dict[str, Any]],
    *,
    subject_kind: str,
    subject_id: str,
    subject_name: str,
    rng: random.Random | None = None,
    progress_by_quiz: dict[str, dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rng = rng or random.Random()
    progress = progress_by_quiz or {}
    pool = eligible_quizzes(
        quizzes_for_source(quizzes, subject_id) if subject_kind == "source" else quizzes_for_lesson(quizzes, subject_id)
    )
    if len(pool) < SUBJECT_EXAM_SIZE:
        raise ExamAssemblyError(
            f"{subject_name} needs at least {SUBJECT_EXAM_SIZE} eligible questions (has {len(pool)}).",
        )
    used: set[str] = set()
    short_pool = short_answer_quizzes(pool)
    choice_pool = choice_quizzes(pool)
    short_count = min(SUBJECT_EXAM_SHORT_ANSWER_TARGET, len(short_pool))
    picked = _sample_progress_aware(
        short_pool,
        short_count,
        rng,
        used,
        progress,
        {"unseen": EXAM_10_UNSEEN_FLOOR, "weak": EXAM_10_WEAK_FLOOR},
        EXAM_10_MASTERED_CAP,
    )
    remaining = SUBJECT_EXAM_SIZE - len(picked)
    choice_take = min(remaining, len([quiz for quiz in choice_pool if str(quiz["id"]) not in used]))
    if choice_take:
        picked.extend(
            _sample_progress_aware(
                choice_pool,
                choice_take,
                rng,
                used,
                progress,
                {"unseen": EXAM_10_UNSEEN_FLOOR, "weak": EXAM_10_WEAK_FLOOR},
                EXAM_10_MASTERED_CAP,
            )
        )
    leftover = SUBJECT_EXAM_SIZE - len(picked)
    if leftover:
        picked.extend(
            _sample_progress_aware(
                short_pool,
                leftover,
                rng,
                used,
                progress,
                {"unseen": EXAM_10_UNSEEN_FLOOR, "weak": EXAM_10_WEAK_FLOOR},
                EXAM_10_MASTERED_CAP,
            )
        )
    rng.shuffle(picked)
    subject = {"kind": subject_kind, "id": subject_id, "name": subject_name}
    shown = [_shown_exam_item(quiz, rng, subject) for quiz in picked]
    snapshot = {
        "exam_type": "subject",
        "subject_kind": subject_kind,
        "subject_id": subject_id,
        "subject_name": subject_name,
        "question_count": SUBJECT_EXAM_SIZE,
        "short_answer_count": sum(1 for quiz in picked if is_short_answer_quiz(quiz)),
        "selection_mix": selection_mix([str(item["quiz_id"]) for item in shown], progress),
    }
    return shown, snapshot


def assemble_full_practice(
    quizzes: list[dict[str, Any]],
    sources: list[dict[str, Any]],
    lessons: list[dict[str, Any]],
    *,
    rng: random.Random | None = None,
    progress_by_quiz: dict[str, dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rng = rng or random.Random()
    progress = progress_by_quiz or {}
    all_eligible = eligible_quizzes(quizzes)
    choice_eligible = choice_quizzes(all_eligible)
    short_eligible = short_answer_quizzes(all_eligible)
    by_id = {str(quiz["id"]): quiz for quiz in all_eligible}

    warfighting_candidates = [
        (source, quizzes_for_source(choice_eligible, str(source["id"])))
        for source in sources
        if is_warfighting_source(source)
    ]
    land_nav = next((lesson for lesson in lessons if is_land_nav_lesson(lesson)), None)
    if not warfighting_candidates:
        raise ExamAssemblyError(f"Missing source {WARFIGHTING_SOURCE}.")
    if land_nav is None:
        raise ExamAssemblyError(f"Missing lesson {LAND_NAV_LESSON}.")

    warfighting, warfighting_pool = max(warfighting_candidates, key=lambda candidate: len(candidate[1]))
    warfighting_name = source_label(warfighting)
    land_nav_name = str(land_nav.get("title") or LAND_NAV_LESSON)
    land_nav_pool = quizzes_for_lesson_home(choice_eligible, land_nav)
    if len(warfighting_pool) < WARFIGHTING_QUOTA:
        raise ExamAssemblyError(
            f"{warfighting_name} needs {WARFIGHTING_QUOTA} questions (has {len(warfighting_pool)}).",
        )
    if len(land_nav_pool) < LAND_NAV_QUOTA:
        raise ExamAssemblyError(
            f"{land_nav_name} needs {LAND_NAV_QUOTA} questions (has {len(land_nav_pool)}).",
        )

    other_subjects: dict[str, dict[str, Any]] = {}
    for lesson in lessons:
        if is_land_nav_lesson(lesson):
            continue
        title = str(lesson.get("title") or "").strip() or "Untitled class"
        pool = quizzes_for_lesson_home(choice_eligible, lesson)
        if not pool:
            continue
        other_subjects[subject_key("lesson", str(lesson["id"]))] = {
            "kind": "lesson",
            "id": str(lesson["id"]),
            "name": title,
            "pool": pool,
        }

    used: set[str] = set()
    picked: list[dict[str, Any]] = []
    meta: list[dict[str, Any]] = []

    short_count = min(FULL_PRACTICE_SHORT_ANSWER_TARGET, len(short_eligible))
    for quiz in _sample_progress_aware(
        short_eligible,
        short_count,
        rng,
        used,
        progress,
        {"unseen": EXAM_10_UNSEEN_FLOOR, "weak": EXAM_10_WEAK_FLOOR},
        EXAM_10_MASTERED_CAP,
    ):
        picked.append(quiz)
        meta.append(_quiz_home_meta(quiz, sources, lessons))

    other_quota = OTHER_QUOTA - short_count
    other_total = sum(len(subject["pool"]) for subject in other_subjects.values())
    leftover_shorts = [quiz for quiz in short_eligible if str(quiz["id"]) not in used]
    if other_total + len(leftover_shorts) < other_quota:
        raise ExamAssemblyError(
            f"Other classes need {other_quota} questions outside {land_nav_name} (have {other_total} "
            f"across {len(other_subjects)} classes).",
        )

    for quiz in _sample_progress_aware(
        warfighting_pool,
        WARFIGHTING_QUOTA,
        rng,
        used,
        progress,
        {"unseen": EXAM_10_UNSEEN_FLOOR, "weak": EXAM_10_WEAK_FLOOR},
        EXAM_10_MASTERED_CAP,
    ):
        picked.append(quiz)
        meta.append({"kind": "source", "id": str(warfighting["id"]), "name": warfighting_name})
    for quiz in _sample_progress_aware(
        land_nav_pool,
        LAND_NAV_QUOTA,
        rng,
        used,
        progress,
        {"unseen": LAND_NAV_UNSEEN_FLOOR, "weak": LAND_NAV_WEAK_FLOOR},
        LAND_NAV_MASTERED_CAP,
    ):
        picked.append(quiz)
        meta.append({"kind": "lesson", "id": str(land_nav["id"]), "name": land_nav_name})

    other_choice_quota = min(other_quota, other_total)
    guaranteed, guaranteed_meta = _pick_other_quota(
        other_subjects,
        quota=other_choice_quota,
        rng=rng,
        used=used,
        progress_by_quiz=progress,
    )
    picked.extend(guaranteed)
    meta.extend(guaranteed_meta)

    other_shortfall = other_quota - len(guaranteed)
    if other_shortfall:
        for quiz in _sample_progress_aware(
            leftover_shorts,
            other_shortfall,
            rng,
            used,
            progress,
            {"unseen": OTHER_UNSEEN_FLOOR, "weak": OTHER_WEAK_FLOOR},
            OTHER_MASTERED_CAP,
        ):
            picked.append(quiz)
            meta.append(_quiz_home_meta(quiz, sources, lessons))

    if len(picked) != FULL_PRACTICE_SIZE:
        raise ExamAssemblyError(f"Full practice must contain {FULL_PRACTICE_SIZE} questions (built {len(picked)}).")

    order = list(range(FULL_PRACTICE_SIZE))
    rng.shuffle(order)
    shown: list[dict[str, Any]] = []
    for index in order:
        quiz = by_id[str(picked[index]["id"])]
        shown.append(_shown_exam_item(quiz, rng, meta[index]))

    snapshot = {
        "exam_type": "full_practice",
        "quotas": {
            "warfighting": WARFIGHTING_QUOTA,
            "land_navigation": LAND_NAV_QUOTA,
            "other": other_quota,
        },
        "warfighting_source_id": str(warfighting["id"]),
        "land_nav_lesson_id": str(land_nav["id"]),
        "other_subjects": [
            {"kind": item["kind"], "id": item["id"], "name": item["name"]} for item in other_subjects.values()
        ],
        "question_count": FULL_PRACTICE_SIZE,
        "short_answer_count": short_count,
        "selection_mix": selection_mix([str(item["quiz_id"]) for item in shown], progress),
    }
    return shown, snapshot
