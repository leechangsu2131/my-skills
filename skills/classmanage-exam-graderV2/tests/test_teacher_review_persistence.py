import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from submission_store import score_project_submissions, score_submission


def test_teacher_confirmed_points_and_total_survive_rescore():
    submission = {
        "items": [{
            "item_id": "stu001_p1_q1", "page": 1, "question_number": 1,
            "type": "서술형", "recognized_answer": "다른 표현",
            "points_possible": 5, "points_earned": 4,
            "is_correct": True, "needs_review": False, "review_status": "approved",
        }]
    }
    score_submission(submission, [{"page": 1, "number": 1, "answer": "기준 답", "points": 5}])
    assert submission["items"][0]["points_earned"] == 4
    assert submission["items"][0]["is_correct"] is True
    assert submission["total_score"] == 4


def test_unreviewed_submission_is_still_scored():
    submission = {"items": [{
        "page": 1, "question_number": 1, "type": "객관식",
        "recognized_answer": "A", "needs_review": True,
    }]}
    score_submission(submission, [{"page": 1, "number": 1, "answer": "A", "points": 2}])
    assert submission["items"][0]["points_earned"] == 2


def test_teacher_review_is_preserved_even_if_answer_key_is_missing():
    submission = {"items": [{
        "page": 1, "question_number": 1, "points_possible": 5,
        "points_earned": 4, "is_correct": True, "needs_review": False,
        "review_status": "approved",
    }]}
    score_submission(submission, [])
    assert submission["items"][0]["points_earned"] == 4
    assert submission["items"][0]["is_correct"] is True
    assert submission["total_points"] == 5
    assert submission["total_score"] == 4


def test_teacher_confirmed_four_points_survive_bulk_rescore_with_half_point_items():
    submission = {"items": [
        {"page": 1, "question_number": 1, "type": "서술형", "points_possible": 5,
         "points_earned": 4, "is_correct": True, "review_status": "approved"},
        {"page": 1, "question_number": 2, "type": "선택형", "recognized_answer": "B"},
    ]}
    score_submission(submission, [
        {"page": 1, "number": 1, "answer": "기준", "points": 5},
        {"page": 1, "number": 2, "answer": "A", "points": 2.5},
    ])
    assert submission["items"][0]["points_earned"] == 4
    assert submission["items"][0]["is_correct"] is True
    assert submission["items"][1]["points_possible"] == 2.5
    assert submission["total_points"] == 7.5
    assert submission["total_score"] == 4


def test_unreviewed_item_is_scored_after_approved_item_in_same_submission():
    submission = {"items": [
        {"page": 1, "question_number": 1, "points_possible": 5,
         "points_earned": 4, "is_correct": True, "review_status": "approved"},
        {"page": 1, "question_number": 2, "recognized_answer": "A"},
    ]}
    score_submission(submission, [
        {"page": 1, "number": 1, "answer": "기준", "points": 5},
        {"page": 1, "number": 2, "answer": "A", "points": 2.5},
    ])
    assert submission["items"][1]["points_earned"] == 2.5
    assert submission["total_score"] == 6.5


def test_unreviewed_half_point_item_is_scored_normally():
    submission = {"items": [{
        "page": 1, "question_number": 1, "recognized_answer": "A",
    }]}
    score_submission(submission, [{"page": 1, "number": 1, "answer": "A", "points": 2.5}])
    assert submission["items"][0]["points_possible"] == 2.5
    assert submission["items"][0]["points_earned"] == 2.5


def test_bulk_marking_path_preserves_saved_review_points(tmp_path):
    submissions_dir = tmp_path / "submissions"
    submissions_dir.mkdir()
    manifest = submissions_dir / "sample.json"
    manifest.write_text(json.dumps({"items": [{
        "page": 1, "question_number": 1, "points_possible": 5,
        "points_earned": 4, "is_correct": True, "review_status": "approved",
    }]}), encoding="utf-8")
    paths = SimpleNamespace(submissions_dir=submissions_dir)

    assert score_project_submissions(paths, [{"page": 1, "number": 1, "answer": "기준", "points": 5}]) == 1
    saved = json.loads(manifest.read_text(encoding="utf-8"))
    assert saved["items"][0]["points_earned"] == 4
    assert saved["items"][0]["is_correct"] is True
    assert saved["total_score"] == 4
