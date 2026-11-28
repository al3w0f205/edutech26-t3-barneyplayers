from app.bank_parsers.templates import BankTemplate

PARSER = BankTemplate(
    "guayaquil",
    "GUAYAQUIL",
    ("Referencia", "Fecha transaccion", "Descripcion", "Debito", "Credito"),
    ",",
    "%Y-%m-%d",
    "Referencia",
    "Fecha transaccion",
    "Credito",
    "Debito",
    "Descripcion",
)
