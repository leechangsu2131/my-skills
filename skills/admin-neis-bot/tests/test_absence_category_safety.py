import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import neis_absence_report as absence


def test_absence_category_display_uses_label_then_code_and_marks_blank():
    assert absence.absence_category_display({"code": "01", "label": "질병결석"}) == "질병결석"
    assert absence.absence_category_display({"code": "04"}) == "04"
    assert absence.absence_category_display({}) == "(빈칸)"


def test_detail_save_does_not_overwrite_selected_absence_category():
    source = Path(absence.__file__).read_text(encoding="utf-8")
    assert 'cmbAbeDclrScCd.value = "01"' not in source
    assert 'cmbAbeDclrScCd.value = ""' not in source


def test_category_inspection_reports_blank_without_applying_a_default():
    class FakeDriver:
        def execute_script(self, _script):
            return {"code": "", "label": ""}

    assert absence.inspect_absence_category(FakeDriver()) == {"code": "", "label": ""}


def test_missing_popup_is_not_treated_as_successful_processing():
    class FakeDriver:
        def execute_script(self, _script):
            return False

    assert absence.process_detail_popup(FakeDriver(), "학생A") is False


def test_category_review_collects_each_row_and_reports_read_failures(monkeypatch):
    monkeypatch.setattr(absence, "click_student_name", lambda _driver, index: index != 2)
    monkeypatch.setattr(absence, "inspect_absence_category", lambda _driver: {"code": "01", "label": "질병결석"})
    rows = [{"dsIndex": 1, "stuFlnm": "학생A"}, {"dsIndex": 2, "stuFlnm": "학생B"}]
    inspected, failures = absence.inspect_absence_categories(object(), rows)
    assert [row["absenceCategory"]["code"] for row in inspected] == ["01"]
    assert failures == ["학생B"]
