"""Read one Excel worksheet as a bounded, typed input table."""
from contextlib import contextmanager
from zipfile import BadZipFile, ZipFile

from .core import Error

MAX_EXPANDED_BYTES = 128 * 1024 * 1024
MAX_CELLS = 2_000_000


@contextmanager
def open_excel(path):
    from openpyxl import load_workbook
    from openpyxl.utils.exceptions import InvalidFileException

    with path.open('rb') as file:
        try:
            with ZipFile(file) as package:
                if sum(entry.file_size for entry in package.infolist()) > MAX_EXPANDED_BYTES:
                    raise Error('Excel 解压后超过本地查询上限，请缩小工作簿。')
            file.seek(0)
            book = load_workbook(file, read_only=True, data_only=True, keep_links=False)
        except (BadZipFile, InvalidFileException, KeyError, ValueError) as ex:
            raise Error('Excel 工作簿无法读取，请检查 .xlsx 文件。') from ex
        try:
            yield book
        finally:
            book.close()


def excel_sheets(path):
    with open_excel(path) as book:
        return [sheet.title for sheet in book.worksheets if sheet.sheet_state == 'visible']


def select_excel_sheet(names, requested):
    if requested in names:
        return requested
    if not requested and len(names) == 1:
        return names[0]
    if not names:
        raise Error('该 Excel 没有可查询的可见工作表。')
    raise Error('请选择这个 Excel 的工作表：' + '、'.join(names[:20]))


def read_excel(path, requested):
    import pyarrow as pa

    with open_excel(path) as book:
        selected = select_excel_sheet([sheet.title for sheet in book.worksheets if sheet.sheet_state == 'visible'], requested)
        sheet = book[selected]
        if sheet.max_row and sheet.max_column and sheet.max_row * sheet.max_column > MAX_CELLS:
            raise Error('Excel 工作表超过本地查询范围，请拆分为较小的工作表。')
        rows = sheet.iter_rows(values_only=True)
        header = next((row for row in rows if any(value is not None for value in row)), None)
        if not header:
            raise Error('Excel 工作表为空。')
        names = []
        used = set()
        for index, cell in enumerate(header, 1):
            base = (str(cell).strip() if cell is not None else '') or f'column_{index}'
            name = base
            suffix = 2
            while name.casefold() in used:
                name = f'{base}_{suffix}'
                suffix += 1
            names.append(name)
            used.add(name.casefold())
        values = [[] for name in names]
        cells = len(names)
        for row in rows:
            cells += max(len(row), len(names))
            if cells > MAX_CELLS:
                raise Error('Excel 工作表超过本地查询范围，请拆分为较小的工作表。')
            if any(value is not None for value in row[len(names):]):
                raise Error('Excel 数据包含表头之外的列，请核对所选工作表的列标题。')
            if any(value is not None for value in row):
                for index, column in enumerate(values):
                    column.append(row[index] if index < len(row) else None)
    arrays = []
    for column in values:
        try:
            arrays.append(pa.array(column))
        except (pa.ArrowInvalid, pa.ArrowTypeError, OverflowError):
            arrays.append(pa.array([str(value) if value is not None else None for value in column],type=pa.string()))
    return pa.Table.from_arrays(arrays,names=names), selected
