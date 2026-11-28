"""Detección estricta por firma. Los perfiles por banco son supuestos sintéticos."""

import csv
from dataclasses import dataclass
from datetime import datetime

from app.bank_parsers import canonico, guayaquil, pacifico, pichincha, produbanco
from app.bank_parsers.csv_parser import CanonicalMovement, parse_amount, parse_csv
from app.bank_parsers.templates import BankTemplate

PARSERS = (
    pichincha.PARSER,
    guayaquil.PARSER,
    produbanco.PARSER,
    pacifico.PARSER,
    canonico.PARSER,
)


@dataclass(frozen=True)
class UnknownFormat(ValueError):
    columns: tuple[str, ...]


def detectar(cabecera: str, primeras_filas: list[str]) -> BankTemplate:
    matches = []
    for parser in PARSERS:
        columns = tuple(next(csv.reader([cabecera], delimiter=parser.separator)))
        if parser.name == "canonico":
            if set(parser.columns).issubset(columns):
                matches.append(parser)
        elif columns == parser.columns and _sample_matches(parser, cabecera, primeras_filas):
            matches.append(parser)
    if len(matches) == 1:
        return matches[0]
    separator = ";" if cabecera.count(";") > cabecera.count(",") else ","
    detected = tuple(next(csv.reader([cabecera], delimiter=separator)))
    raise UnknownFormat(detected)


def _sample_matches(parser: BankTemplate, header: str, lines: list[str]) -> bool:
    sample = csv.DictReader([header, *lines], delimiter=parser.separator)
    for row in sample:
        if not any((value or "").strip() for value in row.values()):
            continue
        if parser.debit and (row.get(parser.debit) or "").strip():
            continue
        credit = (row.get(parser.credit) or "").strip()
        if not credit:
            continue
        try:
            datetime.strptime((row.get(parser.date) or "").strip(), parser.date_format)
            parse_amount(credit)
        except ValueError:
            return False
        return True
    return True


def parse_statement(
    data: bytes,
) -> tuple[BankTemplate, list[CanonicalMovement], list[dict[str, str | int]]]:
    try:
        content = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("CSV debe estar en UTF-8") from exc
    lines = content.splitlines()
    if not lines:
        raise UnknownFormat(())
    parser = detectar(lines[0], lines[1:6])
    if parser.name == "canonico":
        movements, invalid = parse_csv(data)
    else:
        movements, invalid = parser.parse(content)
    return parser, movements, invalid
