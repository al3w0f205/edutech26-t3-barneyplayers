"""Firma sintética de Banco del Pacífico; no representa un formato oficial."""

from app.bank_parsers.layout import Layout

PARSER = Layout(
    "pacifico",
    "Banco del Pacifico",
    ",",
    (
        "Fecha de transacción",
        "Referencia Pacífico",
        "Descripción",
        "Débitos USD",
        "Créditos USD",
        "Ordenante",
    ),
    typed=False,
)
