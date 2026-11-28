"""Firma sintética de Banco Guayaquil; no representa un formato oficial."""

from app.bank_parsers.layout import Layout

PARSER = Layout(
    "guayaquil",
    "Banco Guayaquil",
    ",",
    (
        "Fecha de movimiento",
        "Documento Guayaquil",
        "Descripción",
        "Tipo de movimiento",
        "Importe",
        "Ordenante",
    ),
    typed=True,
)
