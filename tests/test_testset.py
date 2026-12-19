"""Tests for the routes of the held-out review photos."""

import csv
import json

from asdama_test.dataset import DataLayout, write_jsonl
from asdama_test.labels import PhotoLabel
from asdama_test.split import Split
from tests.fakes import make_card, save_photo
from tests.served import serve


def test_held_out_photos_carry_their_label_and_outcome(evaluated: DataLayout) -> None:
    """Each test photo names the card the buyer received and how it was judged."""
    queries = Split.load(evaluated.split).part("test")
    with (evaluated.results / "evaluation.csv").open(encoding="utf-8") as rows:
        answers = list(csv.DictReader(rows))
    outcomes = {row["photo"]: row["outcome"] for row in answers}
    toys = {row["photo"]: int(row["toys"]) for row in answers}

    with serve(evaluated.root) as client:
        photos = client.get("/api/testset").json()

    assert len(photos) == len(queries)
    for photo, query in zip(photos, queries, strict=True):
        assert photo["truth"]["nm_id"] == query.nm_id
        assert photo["truth"]["in_base"] == query.in_base
        assert photo["sibling_in_base"] == query.sibling_in_base
        assert photo["outcome"] == outcomes[query.photo]
        assert photo["toys"] == toys[query.photo]
    assert {photo["truth"]["in_base"] for photo in photos} == {True, False}


def test_answers_from_an_older_evaluation_have_no_toy_count(
    evaluated: DataLayout,
) -> None:
    """Answers saved before the toy count was recorded read it as unknown."""
    path = evaluated.results / "evaluation.csv"
    with path.open(encoding="utf-8", newline="") as rows:
        answers = list(csv.DictReader(rows))
    with path.open("w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, [k for k in answers[0] if k != "toys"])
        writer.writeheader()
        writer.writerows({k: v for k, v in a.items() if k != "toys"} for a in answers)

    with serve(evaluated.root) as client:
        photos = client.get("/api/testset").json()

    assert {photo["toys"] for photo in photos} == {None}
    assert all(photo["outcome"] for photo in photos)


def test_photo_of_an_unlisted_variant_is_held_out(evaluated: DataLayout) -> None:
    """A labelled photo with no toy of an unlisted variant names that variant."""
    write_jsonl(evaluated.unlisted_cards, [make_card(99, title="Снятая фигурка")])
    photo = save_photo(evaluated.review_photo("gone", 0), (128, 128, 128))
    blank = PhotoLabel(
        photo=photo.relative_to(evaluated.root).as_posix(),
        product=99,
        verdict="unusable",
        packaged=True,
        agreed=True,
    )
    write_jsonl(evaluated.labels, [blank])

    with serve(evaluated.root) as client:
        response = client.get("/api/testset")

    assert response.status_code == 200
    truths = {photo["truth"]["nm_id"]: photo["truth"] for photo in response.json()}
    assert truths[99]["title"] == "Снятая фигурка"
    assert truths[99]["in_base"] is False
    blanks = [p for p in response.json() if p["truth"]["nm_id"] == 99]
    assert [(p["scene"], p["packaged"]) for p in blanks] == [("no_toy", True)]
    assert not any(p["packaged"] for p in response.json() if p["truth"]["nm_id"] != 99)


def test_held_out_photo_image_is_the_review_photo(evaluated: DataLayout) -> None:
    """A photo's `image_url` serves the buyer's photo itself."""
    query = Split.load(evaluated.split).part("test")[0]

    with serve(evaluated.root) as client:
        photo = client.get("/api/testset").json()[0]
        response = client.get(photo["image_url"])

    assert response.status_code == 200
    assert response.content == (evaluated.root / query.photo).read_bytes()


def test_summary_is_the_evaluation_of_held_out_photos(evaluated: DataLayout) -> None:
    """The totals are those `evaluate` saved for the test part."""
    saved = (evaluated.results / "evaluation.json").read_text(encoding="utf-8")
    report = json.loads(saved)["test (tuned)"]

    with serve(evaluated.root) as client:
        summary = client.get("/api/testset/summary").json()

    assert summary["photos_in_base"] == report["in_base"]
    assert summary["photos_not_in_base"] == report["not_in_base"]
    assert summary["exact"] == report["outcomes"]["exact"]
    assert summary["false_match"] == report["outcomes"]["false_match"]
    assert (summary["top1"], summary["top3"]) == (report["top1"], report["top3"])
    assert summary["accept"] == report["thresholds"]["accept"]
    # No checker ran, so there is no search alone to set the check against.
    assert (summary["search_exact"], summary["search_false_match"]) == (None, None)


def test_summary_sets_the_check_against_the_search_alone(
    evaluated: DataLayout,
) -> None:
    """With a check, the totals say what the search alone found and showed wrongly."""
    path = evaluated.results / "evaluation.json"
    reports = json.loads(path.read_text(encoding="utf-8"))
    alone = reports["test (tuned)"]
    alone["outcomes"] = {**alone["outcomes"], "exact": 7, "false_match": 5}
    reports["test (search only)"] = alone
    path.write_text(json.dumps(reports), encoding="utf-8")

    with serve(evaluated.root) as client:
        summary = client.get("/api/testset/summary").json()

    assert (summary["search_exact"], summary["search_false_match"]) == (7, 5)


def test_older_summary_reads_its_missing_totals_as_none(
    evaluated: DataLayout,
) -> None:
    """An evaluation saved before the check and the edge cases still has totals."""
    path = evaluated.results / "evaluation.json"
    reports = json.loads(path.read_text(encoding="utf-8"))
    reports.pop("checker", None)
    reports["test (tuned)"]["thresholds"].pop("checked", None)
    # Edge cases from before the unclear verdict, and a search-only report without
    # its outcomes.
    reports["labelled"] = True
    reports["edge cases (tuned)"] = {"single": 3, "extra_items": 0.0}
    reports["test (search only)"] = {"score": 0.5}
    path.write_text(json.dumps(reports), encoding="utf-8")

    with serve(evaluated.root) as client:
        summary = client.get("/api/testset/summary").json()

    assert summary["exact"] == reports["test (tuned)"]["outcomes"]["exact"]
    assert summary["search_score"] == 0.5
    assert (summary["search_exact"], summary["edges"]) == (None, None)
    assert (summary["checker"], summary["check_accept"]) == (None, None)


def test_unreadable_summary_is_left_out_not_fatal(evaluated: DataLayout) -> None:
    """A summary in a shape the app cannot read is missing; the app still starts."""
    path = evaluated.results / "evaluation.json"
    path.write_text(json.dumps({"test": {"score": 0.9}}), encoding="utf-8")

    with serve(evaluated.root) as client:
        summary = client.get("/api/testset/summary")
        photos = client.get("/api/testset")

    assert summary.status_code == 404
    assert photos.status_code == 200


def test_without_an_evaluation_there_is_no_summary(evaluated: DataLayout) -> None:
    """Before `evaluate` runs, photos have no outcome and the totals are missing."""
    for name in ("evaluation.json", "evaluation.csv"):
        (evaluated.results / name).unlink()

    with serve(evaluated.root) as client:
        summary = client.get("/api/testset/summary")
        photos = client.get("/api/testset").json()

    assert summary.status_code == 404
    assert {photo["outcome"] for photo in photos} == {None}


def test_photo_of_a_base_card_is_judged_exact(evaluated: DataLayout) -> None:
    """Searching a held-out photo finds the card the buyer received, and says so."""
    with serve(evaluated.root) as client:
        photo = next(
            p for p in client.get("/api/testset").json() if p["truth"]["in_base"]
        )
        checked = client.post(f"/api/testset/{photo['id']}/search").json()

    assert checked["photo"] == photo
    assert checked["outcome"] == "exact"
    assert checked["answer"]["verdict"] == "found"
    assert checked["answer"]["matches"][0]["card"] == photo["truth"]


def test_photo_outside_the_base_is_judged_rejected(evaluated: DataLayout) -> None:
    """With nothing close enough, a photo of a card outside the base is rejected."""
    with serve(evaluated.root, accept=4) as client:
        photo = next(
            p for p in client.get("/api/testset").json() if not p["truth"]["in_base"]
        )
        checked = client.post(f"/api/testset/{photo['id']}/search").json()

    assert checked["outcome"] == "rejected"
    assert checked["answer"]["verdict"] == "not_found"


def test_unknown_photo_is_not_found(evaluated: DataLayout) -> None:
    """An id that is not a held-out photo answers 404 to both routes."""
    with serve(evaluated.root) as client:
        image = client.get("/api/testset/nope-0/image")
        search = client.post("/api/testset/nope-0/search")

    assert (image.status_code, search.status_code) == (404, 404)
    assert search.json() == {"detail": "no held-out photo nope-0"}
