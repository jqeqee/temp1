"""브랜드별 전년/당년 리오더·SPOT 현황 리포트 생성."""
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

BRANDS = [
    {
        "name": "브랜드 A",
        "data": {
            "리오더": {"전년_수량": 12000, "전년_금액": 360000000,
                      "당년_수량": 14500, "당년_금액": 450000000},
            "SPOT":  {"전년_수량": 3200,  "전년_금액": 96000000,
                      "당년_수량": 4100,  "당년_금액": 128000000},
        },
    },
    {
        "name": "브랜드 B",
        "data": {
            "리오더": {"전년_수량": 8500,  "전년_금액": 255000000,
                      "당년_수량": 9100,  "당년_금액": 282000000},
            "SPOT":  {"전년_수량": 2100,  "전년_금액": 63000000,
                      "당년_수량": 1800,  "당년_금액": 54000000},
        },
    },
    {
        "name": "브랜드 C",
        "data": {
            "리오더": {"전년_수량": 15000, "전년_금액": 450000000,
                      "당년_수량": 17200, "당년_금액": 530000000},
            "SPOT":  {"전년_수량": 4500,  "전년_금액": 135000000,
                      "당년_수량": 5300,  "당년_금액": 168000000},
        },
    },
]

HEADERS = ["구분", "전년 수량", "전년 금액", "당년 수량", "당년 금액",
           "증감 수량", "증감 금액", "증감률(금액)"]

thin = Side(border_style="thin", color="BFBFBF")
medium = Side(border_style="medium", color="404040")
border_thin = Border(left=thin, right=thin, top=thin, bottom=thin)
border_bottom = Border(top=medium, bottom=medium, left=thin, right=thin)

brand_fill = PatternFill("solid", fgColor="1F4E78")
header_fill = PatternFill("solid", fgColor="D9E1F2")
total_fill = PatternFill("solid", fgColor="FFF2CC")

center = Alignment(horizontal="center", vertical="center")
right = Alignment(horizontal="right", vertical="center")
left = Alignment(horizontal="left", vertical="center", indent=1)


def write_brand_block(ws, start_row, brand):
    name = brand["name"]
    data = brand["data"]

    ws.merge_cells(start_row=start_row, start_column=1,
                   end_row=start_row, end_column=len(HEADERS))
    c = ws.cell(row=start_row, column=1, value=f"■ {name}")
    c.font = Font(name="맑은 고딕", size=12, bold=True, color="FFFFFF")
    c.fill = brand_fill
    c.alignment = left

    header_row = start_row + 1
    for col, title in enumerate(HEADERS, start=1):
        h = ws.cell(row=header_row, column=col, value=title)
        h.font = Font(name="맑은 고딕", bold=True)
        h.fill = header_fill
        h.alignment = center
        h.border = border_bottom

    totals = {"전년_수량": 0, "전년_금액": 0, "당년_수량": 0, "당년_금액": 0}
    categories = ["리오더", "SPOT"]
    for i, cat in enumerate(categories):
        r = header_row + 1 + i
        vals = data[cat]
        delta_qty = vals["당년_수량"] - vals["전년_수량"]
        delta_amt = vals["당년_금액"] - vals["전년_금액"]
        rate = (delta_amt / vals["전년_금액"]) if vals["전년_금액"] else 0
        row_values = [cat, vals["전년_수량"], vals["전년_금액"],
                      vals["당년_수량"], vals["당년_금액"],
                      delta_qty, delta_amt, rate]
        for col, v in enumerate(row_values, start=1):
            cell = ws.cell(row=r, column=col, value=v)
            cell.border = border_thin
            cell.font = Font(name="맑은 고딕")
            if col == 1:
                cell.alignment = center
            elif col == 8:
                cell.number_format = "0.0%"
                cell.alignment = right
            elif col in (2, 4, 6):
                cell.number_format = "#,##0"
                cell.alignment = right
            else:
                cell.number_format = "#,##0"
                cell.alignment = right
        for k in totals:
            totals[k] += vals[k]

    total_row = header_row + 1 + len(categories)
    d_qty = totals["당년_수량"] - totals["전년_수량"]
    d_amt = totals["당년_금액"] - totals["전년_금액"]
    rate = (d_amt / totals["전년_금액"]) if totals["전년_금액"] else 0
    row_values = ["합계", totals["전년_수량"], totals["전년_금액"],
                  totals["당년_수량"], totals["당년_금액"],
                  d_qty, d_amt, rate]
    for col, v in enumerate(row_values, start=1):
        cell = ws.cell(row=total_row, column=col, value=v)
        cell.font = Font(name="맑은 고딕", bold=True)
        cell.fill = total_fill
        cell.border = border_thin
        if col == 1:
            cell.alignment = center
        elif col == 8:
            cell.number_format = "0.0%"
            cell.alignment = right
        else:
            cell.number_format = "#,##0"
            cell.alignment = right

    return total_row + 2


def main():
    wb = Workbook()
    ws = wb.active
    ws.title = "브랜드별 현황"

    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(HEADERS))
    title = ws.cell(row=1, column=1, value="브랜드별 리오더 · SPOT 전년/당년 현황")
    title.font = Font(name="맑은 고딕", size=14, bold=True)
    title.alignment = center

    widths = [14, 12, 16, 12, 16, 12, 16, 14]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w

    row = 3
    for brand in BRANDS:
        row = write_brand_block(ws, row, brand)

    ws.sheet_view.showGridLines = False
    wb.save("/home/user/temp1/brand_report.xlsx")
    print("saved: /home/user/temp1/brand_report.xlsx")


if __name__ == "__main__":
    main()
