"""Firma sintética de Banco Pichincha; no representa un formato oficial."""

from app.bank_parsers.layout import Layout

PARSER = Layout(
    "pichincha",
    "Banco Pichincha",
    ";",
    ("Fecha contable", "Referencia Pichincha", "Concepto", "Débito", "Crédito", "Ordenante"),
    typed=False,
)
