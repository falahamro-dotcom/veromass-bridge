import mapping


def test_expected_sample_count_uses_the_latest_run(tmp_path):
    (tmp_path / "alignment_log.txt").write_text(
        "Total MS files: 4\nDONE\nTotal MS files: 2\nDONE\n", encoding="utf-8")
    assert mapping._expected_sample_count(str(tmp_path / "aligned_features.xlsx")) == 2


def test_expected_sample_count_without_a_log(tmp_path):
    assert mapping._expected_sample_count(str(tmp_path / "aligned_features.xlsx")) is None


def test_expected_sample_count_without_the_line(tmp_path):
    (tmp_path / "alignment_log.txt").write_text("hello\n", encoding="utf-8")
    assert mapping._expected_sample_count(str(tmp_path / "aligned_features.xlsx")) is None
