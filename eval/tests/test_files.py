"""The test set is edited by hand in Excel or Google Sheets, so loading it must be forgiving,
and rebuilding it must never wipe hand-checked work."""

import pytest

from eval import build_test_set
from eval.evaluate import load_test_set

HEADER = "id,text,label,checked,correct_label,notes"


def test_a_file_saved_from_excel_still_loads(tmp_path):
    path = tmp_path / "test_set.csv"
    # Excel adds a byte-order mark and Windows line endings; people add spaces and capitals.
    path.write_bytes(
        ("\ufeff" + HEADER + "\r\n"
         "1,Where is my card?,card_arrival, Yes ,,\r\n"
         "2,Link my new card,card_arrival,yes,Card_Linking ,wrong label\r\n").encode("utf-8")
    )

    rows = load_test_set(path)

    assert [r["id"] for r in rows] == ["1", "2"]
    assert [r["gold"] for r in rows] == ["card_arrival", "card_linking"]


def test_a_corrected_label_that_is_not_one_of_the_77_stops_the_run(tmp_path):
    path = tmp_path / "test_set.csv"
    path.write_text(HEADER + "\n1,Hi,card_arrival,yes,card_lost,\n")

    with pytest.raises(SystemExit, match="card_lost"):
        load_test_set(path)


def test_rebuilding_does_not_overwrite_an_existing_test_set(tmp_path, monkeypatch):
    source = tmp_path / "banking77_test.csv"
    source.write_text("text,category\n" + "".join(f"message {i},card_arrival\n" for i in range(5)))
    out = tmp_path / "test_set_154.csv"
    out.write_text(HEADER + "\n1,Hi,card_arrival,yes,,checked by hand\n")
    monkeypatch.setattr(build_test_set, "OUT", out)

    monkeypatch.setattr("sys.argv", ["build_test_set", "--source", str(source)])
    with pytest.raises(SystemExit, match="--force"):
        build_test_set.main()
    assert "checked by hand" in out.read_text()

    monkeypatch.setattr("sys.argv", ["build_test_set", "--source", str(source), "--force"])
    build_test_set.main()
    assert "checked by hand" not in out.read_text()
