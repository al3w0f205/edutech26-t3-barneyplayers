"""Firma sintética de Produbanco; no representa un formato oficial."""

from app.bank_parsers.layout import Layout

PARSER = Layout(
    "produbanco",
    "Produbanco",
    ";",
    ("Fecha valor", "Comprobante Produbanco", "Detalle", "Cargos", "Abonos", "Ordenante"),
    typed=False,
)
