from app.perf import parse_academy_perf, percentile


def test_percentile_interpolates() -> None:
    assert percentile([], 0.5) is None
    assert percentile([40], 0.95) == 40
    assert percentile([10, 20, 30, 40], 0.5) == 25


def test_parse_academy_perf_groups_surfaces() -> None:
    text = "\n".join(
        [
            "noise",
            "2026-01-01 INFO arsenal.perf: academy_perf surface=library ms=120 sources=4",
            "academy_perf surface=library ms=80 sources=4",
            "academy_perf surface=atlas_me ms=30",
        ]
    )
    grouped = parse_academy_perf(text)
    assert grouped["library"] == [120, 80]
    assert grouped["atlas_me"] == [30]
    assert percentile(grouped["library"], 0.5) == 100
