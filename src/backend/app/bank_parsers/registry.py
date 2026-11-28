import csv
import io
from dataclasses import dataclass

from app.bank_parsers import canonico, guayaquil, pacifico, pichincha, produbanco
from app.bank_parsers.csv_parser import CanonicalMovement
from app.bank_parsers.layout import Layout

PARSERS = (pichincha.PARSER, guayaquil.PARSER, produbanco.PARSER, pacifico.PARSER)


class UnknownStatementFormat(ValueError):
    def __init__(self, columns: list[str]) -> None:
        super().__init__("No se reconoció la cabecera del extracto")
        self.columns = columns


@dataclass(frozen=True)
class ParsedStatement:
    name: str
    version: str
    bank: str
    movements: list[CanonicalMovement]
    invalid: list[dict[str, str | int]]


def detectar(columns: tuple[str, ...], delimiter: str) -> Layout | str | None:
    for parser in PARSERS:
        if parser.columns == columns and parser.delimiter == delimiter:
            return parser
    names = set(columns)
    if (
        delimiter == ","
        and len(names) == len(columns)
        and canonico.REQUIRED <= names <= canonico.REQUIRED | canonico.OPTIONAL
    ):
        return canonico.NAME
    return None


def parse_statement(data: bytes) -> ParsedStatement:
    received: list[str] = []
    try:
        content = data.decode("utf-8-sig")
        for delimiter in (",", ";"):
            columns = tuple(next(csv.reader(io.StringIO(content), delimiter=delimiter), []))
            if len(columns) > len(received):
                received = list(columns)
            parser = detectar(columns, delimiter)
            if isinstance(parser, Layout):
                movements, invalid = parser.parse(content)
                return ParsedStatement(parser.name, parser.version, parser.bank, movements, invalid)
            if parser == canonico.NAME:
                movements, invalid = canonico.parse_csv(data)
                return ParsedStatement(canonico.NAME, canonico.VERSION, "MIXED", movements, invalid)
    except UnicodeDecodeError as exc:
        raise ValueError("CSV debe estar en UTF-8") from exc
    except csv.Error as exc:
        raise ValueError("CSV inválido") from exc
    raise UnknownStatementFormat([column[:100] for column in received[:32]])
