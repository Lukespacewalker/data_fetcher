from dataclasses import dataclass
from http.client import HTTPException
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import monotonic
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zipfile import BadZipFile, ZipFile
from zlib import error as CompressionError

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from modules.version import VERSION


TEMPLATE_NAME = "HealthInsight.xlsx"
TEMPLATE_URL = "https://checkup.doctortons.com/api/Excel/import-template"
MAX_TEMPLATE_BYTES = 2 * 1024 * 1024

_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_SHEETS = ("Data", "Data Dictionary")
_DICTIONARY_HEADER = ("Column Name", "Description", "Unit", "Data Type", "Example")
_MAX_EXPANDED_BYTES = 16 * 1024 * 1024
_MAX_COLUMNS = 1024
_MAX_ROWS = _MAX_COLUMNS + 1
_NETWORK_TIMEOUT = 12


class TemplateError(ValueError):
    """A workbook or download is not a valid blank HealthInsight template."""


@dataclass(frozen=True, slots=True)
class TemplateSchema:
    headers: tuple[str, ...]
    dictionary: tuple[tuple[object, ...], ...]


def _rows(sheet):
    # Inspect actual cells even when the stored UsedRange is smaller than the sheet.
    sheet.reset_dimensions()
    for index, cells in enumerate(sheet.iter_rows(), start=1):
        if index > _MAX_ROWS or len(cells) > _MAX_COLUMNS:
            raise TemplateError("The template sheet is larger than supported")
        if any(cell.data_type in ("f", "e") for cell in cells):
            raise TemplateError("The template contains a formula or an Excel error")
        values = [cell.value for cell in cells]
        while values and values[-1] is None:
            values.pop()
        yield tuple(values)


def _read_schema(content: bytes) -> TemplateSchema:
    with ZipFile(BytesIO(content)) as archive:
        if sum(item.file_size for item in archive.infolist()) > _MAX_EXPANDED_BYTES:
            raise TemplateError("The uncompressed workbook is larger than supported")
    workbook = load_workbook(BytesIO(content), read_only=True, data_only=False, keep_links=False)
    try:
        if tuple(workbook.sheetnames) != _SHEETS:
            raise TemplateError("The workbook must contain Data and Data Dictionary sheets")
        data = _rows(workbook["Data"])
        headers = next(data, ())
        if (
            not headers
            or any(not isinstance(name, str) or not name or name.strip() != name for name in headers)
            or len(set(headers)) != len(headers)
        ):
            raise TemplateError("The Data header is empty or invalid")
        if any(data):
            raise TemplateError("The Data sheet must be blank below its header")

        dictionary = _rows(workbook["Data Dictionary"])
        if next(dictionary, ()) != _DICTIONARY_HEADER:
            raise TemplateError("The Data Dictionary header does not match HealthInsight")
        definitions = []
        width = len(_DICTIONARY_HEADER)
        for header in headers:
            row = next(dictionary, ())
            if not row or len(row) > width or row[0] != header:
                raise TemplateError("The Data Dictionary rows do not match the Data columns")
            entry = row + (None,) * (width - len(row))
            if not all(isinstance(entry[index], str) and entry[index].strip() for index in (1, 3)):
                raise TemplateError("The Data Dictionary is missing a description or data type")
            definitions.append(entry)
        if any(dictionary):
            raise TemplateError("The Data Dictionary contains unexpected rows")
        return TemplateSchema(headers, tuple(definitions))
    finally:
        workbook.close()


def read_template(source: Path | bytes) -> TemplateSchema:
    """Compare logical import data independently of Excel metadata and styling."""
    if isinstance(source, Path):
        with source.open("rb") as file:
            content = file.read(MAX_TEMPLATE_BYTES + 1)
    else:
        content = source
    if not content or len(content) > MAX_TEMPLATE_BYTES:
        raise TemplateError("The workbook is empty or larger than supported")
    try:
        return _read_schema(content)
    except TemplateError:
        raise
    except (
        BadZipFile, CompressionError, EOFError, InvalidFileException, KeyError, TypeError,
        ValueError, SyntaxError, RuntimeError,
    ) as error:
        raise TemplateError("The file is not a readable .xlsx workbook") from error


class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, file, code, message, headers, new_url):
        return None


def download_template() -> tuple[bytes, TemplateSchema]:
    """Fetch the anonymous, blank workbook from the official HealthInsight route."""
    request = Request(TEMPLATE_URL, headers={
        "Accept": _CONTENT_TYPE,
        "User-Agent": f"Data-Fetcher/{VERSION} (Windows; HealthInsight template check)",
    })
    deadline = monotonic() + _NETWORK_TIMEOUT
    try:
        with build_opener(_RejectRedirects).open(request, timeout=_NETWORK_TIMEOUT) as response:
            if response.status != 200 or response.geturl() != TEMPLATE_URL:
                raise OSError("Unexpected response from HealthInsight")
            if response.headers.get_content_type() not in (_CONTENT_TYPE, "application/octet-stream"):
                raise TemplateError("HealthInsight did not return an Excel workbook")
            content = bytearray()
            while len(content) <= MAX_TEMPLATE_BYTES:
                if monotonic() >= deadline:
                    raise TimeoutError("Timed out reading the HealthInsight template")
                chunk = response.read1(min(64 * 1024, MAX_TEMPLATE_BYTES + 1 - len(content)))
                if not chunk:
                    break
                content.extend(chunk)
    except HTTPException as error:
        raise OSError("HealthInsight returned an incomplete HTTP response") from error
    workbook = bytes(content)
    return workbook, read_template(workbook)


def install_template(path: Path, content: bytes) -> None:
    """Validate before replacing the previous copy in a single filesystem operation."""
    read_template(content)
    path.parent.mkdir(parents=True, exist_ok=True)
    file = NamedTemporaryFile(dir=path.parent, delete=False)
    temporary = Path(file.name)
    try:
        with file:
            file.write(content)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
