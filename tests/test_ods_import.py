from odf.opendocument import OpenDocumentSpreadsheet
from odf.table import Table, TableRow, TableCell
from odf.text import P
from odf.namespaces import OFFICENS

from app.ods_import_dialog import MONTHS, normalize_employee_name, parse_ods_journal


def _cell(value):
    cell = TableCell()
    if value is None:
        return cell
    if isinstance(value, (int, float)):
        cell.setAttrNS(OFFICENS, "value-type", "float")
        cell.setAttrNS(OFFICENS, "value", str(value))
    else:
        cell.setAttrNS(OFFICENS, "value-type", "string")
        cell.addElement(P(text=str(value)))
    return cell


def _row(table, values):
    row = TableRow()
    for value in values:
        row.addElement(_cell(value))
    table.addElement(row)


def test_name_normalization_and_month_mapping():
    assert normalize_employee_name("  Riadh   Terrouche ") == "RIADH TERROUCHE"
    assert MONTHS["JANVIER"] == 1
    assert MONTHS["NOVEMBRE"] == 11


def test_parse_main_and_transport_rows(tmp_path):
    doc = OpenDocumentSpreadsheet()
    sheet = Table(name="JANVIER")
    doc.spreadsheet.addElement(sheet)
    _row(sheet, ["JOURNAL DE PAIE", "JANVIER 2026"])
    _row(sheet, ["N°", "NOM", "SALAIRE", "ABSENCE", "PRESENCE",
                 "DA / JOUR", "SALAIRE DÛ", "AVANCE", "EXTRA",
                 "RESTE", "NET A PAYER"])
    _row(sheet, [1, "ALI KHATAT", 55000, 1, 29, 1833.33,
                 53166.67, 1000, 200, 52366.67, 52400])
    _row(sheet, ["TRANSPORT"])
    _row(sheet, [13, "KHALED BARA", 55000, 0, 30, 1833.33,
                 55000, 5000, 0, 50000, 50000])
    path = tmp_path / "journal.ods"
    doc.save(str(path))

    records = parse_ods_journal(path)
    assert len(records) == 2
    main, transport = records
    assert (main["year"], main["month"], main["section"]) == (2026, 1, "MAIN")
    assert main["source_name"] == "ALI KHATAT"
    assert main["salary"] == 55000
    assert main["absence"] == 1
    assert main["advance"] == 1000
    assert main["extra"] == 200
    assert main["net_override"] == 52400
    assert transport["section"] == "TRANSPORT"
    assert transport["source_name"] == "KHALED BARA"
    assert transport["advance"] == 5000
