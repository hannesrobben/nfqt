"""Qt-free CSV writer: locale-neutral defaults, decimal separator, atomic, no silent overwrite."""

import math
from fractions import Fraction

import numpy as np
import pytest

from nfqt.table_io import format_value, read_csv, write_csv

HEADER = ["Parameter", "A", "B"]
ROWS = [
    ["Fensterform", "Tukey", "Gauß"],
    ["Randabfall", 0.18, None],
    ["Filterradius_px", 94, 48],
    ["Abstand_um", 18.4, float("nan")],
    ["Text", "a;b", 'say "x"'],
]


def test_german_round_trip_with_semicolon_and_decimal_comma(tmp_path):
    path = write_csv(tmp_path / "table.csv", HEADER, ROWS, delimiter=";", decimal=",")
    assert path == tmp_path / "table.csv"
    lines = path.read_bytes().decode("utf-8").split("\r\n")
    assert lines[0] == "Parameter;A;B"
    assert lines[1] == "Fensterform;Tukey;Gauß"
    assert lines[2] == "Randabfall;0,18;"
    assert lines[3] == "Filterradius_px;94;48"
    assert lines[4] == "Abstand_um;18,4;"
    header, rows = read_csv(path, delimiter=";")
    assert header == HEADER
    assert rows == [["Fensterform", "Tukey", "Gauß"], ["Randabfall", "0,18", ""],
                    ["Filterradius_px", "94", "48"], ["Abstand_um", "18,4", ""],
                    ["Text", "a;b", 'say "x"']]
    assert float(rows[1][1].replace(",", ".")) == 0.18


def test_defaults_are_locale_neutral(tmp_path):
    path = write_csv(tmp_path / "table.csv", HEADER, ROWS)
    text = path.read_bytes().decode("utf-8")
    assert "Randabfall,0.18,\r\n" in text
    assert "Abstand_um,18.4,\r\n" in text
    header, rows = read_csv(path)
    assert header == HEADER
    assert rows[4] == ["Text", "a;b", 'say "x"']


def test_cell_containing_the_delimiter_is_quoted_and_round_trips(tmp_path):
    path = write_csv(tmp_path / "t.csv", ["a", "b"], [["x,y", 1.5]], decimal=".")
    assert '"x,y",1.5' in path.read_text(encoding="utf-8")
    assert read_csv(path)[1] == [["x,y", "1.5"]]


def test_float_format_and_number_types():
    assert format_value(18.4, decimal=",", float_format=".3f") == "18,400"
    assert format_value(1.5e-5) == "1.5e-05"
    assert format_value(1.5e-5, decimal=",") == "1,5e-05"
    assert format_value(np.float32(0.1)) == "0.1"
    assert format_value(np.float64(0.25), decimal=",") == "0,25"
    assert format_value(np.int64(7)) == "7"
    assert format_value(7, float_format=".2f") == "7"  # integers stay integers
    assert format_value(Fraction(1, 4), decimal=",") == "0,25"
    assert format_value(np.float64("nan")) == ""
    assert format_value(None) == ""
    assert format_value(math.inf) == "inf"
    assert format_value(-math.inf, decimal=",") == "-inf"
    assert format_value(True) == "True"
    assert format_value(np.bool_(False)) == "False"
    assert format_value("1.5", decimal=",") == "1.5"  # text is never changed


def test_existing_file_is_refused_unless_overwrite(tmp_path):
    path = tmp_path / "t.csv"
    path.write_text("keep", encoding="utf-8")
    with pytest.raises(FileExistsError):
        write_csv(path, ["a"], [[1]])
    assert path.read_text(encoding="utf-8") == "keep"
    write_csv(path, ["a"], [[1]], overwrite=True)
    assert read_csv(path) == (["a"], [["1"]])
    assert sorted(p.name for p in tmp_path.iterdir()) == ["t.csv"]


def test_excel_encoding_with_byte_order_mark(tmp_path):
    path = write_csv(tmp_path / "t.csv", ["z_um"], [[1.5]], delimiter=";", decimal=",",
                     encoding="utf-8-sig")
    assert path.read_bytes().startswith(b"\xef\xbb\xbfz_um")
    assert read_csv(path, delimiter=";", encoding="utf-8-sig") == (["z_um"], [["1,5"]])


def test_unformattable_cell_writes_nothing(tmp_path):
    path = tmp_path / "t.csv"
    with pytest.raises(TypeError, match="complex"):
        write_csv(path, ["a"], [[1 + 2j]])
    assert not path.exists()
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("kwargs", [
    {"delimiter": ",", "decimal": ","},
    {"delimiter": ";", "decimal": ";"},
    {"delimiter": ";;"},
    {"delimiter": '"'},
    {"delimiter": "\n"},
    {"decimal": "·"},
    {"float_format": ",.2f"},
    {"float_format": "_.2f"},
    {"float_format": ".2n"},
    {"float_format": ".2d"},
    {"float_format": "q"},
])
def test_invalid_options_are_refused(tmp_path, kwargs):
    with pytest.raises((ValueError, TypeError)):
        write_csv(tmp_path / "t.csv", ["a"], [[1.5]], **kwargs)
    assert not (tmp_path / "t.csv").exists()


def test_row_length_must_match_the_header(tmp_path):
    with pytest.raises(ValueError, match="row 1"):
        write_csv(tmp_path / "t.csv", ["a", "b"], [[1, 2], [3]])
    with pytest.raises(ValueError):
        write_csv(tmp_path / "t.csv", [], [])
    with pytest.raises(TypeError):
        write_csv(tmp_path / "t.csv", ["a", 2], [])


def test_read_csv_of_an_empty_file_is_refused(tmp_path):
    path = tmp_path / "empty.csv"
    path.write_text("", encoding="utf-8")
    with pytest.raises(ValueError):
        read_csv(path)
