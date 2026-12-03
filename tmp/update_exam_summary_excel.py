from pathlib import Path

path = Path('ColorAdminApp/modules/music_exams.py')
source = path.read_text(encoding='utf-8')
start = source.index('    headers=["REGIÃO",', source.index('def export_excel'))
end = source.index('    detail=wb.create_sheet', start)
source = source[:start] + '    from .exam_exports import summary_worksheet\n    summary_worksheet(ws, groups, totals)\n' + source[end:]
source = source.replace("sheet.print_title_rows = '1:6'", "sheet.print_title_rows = '1:7' if sheet == ws else '1:6'")
path.write_text(source, encoding='utf-8')
