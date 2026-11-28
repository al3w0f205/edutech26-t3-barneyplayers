from app.bank_parsers.templates import BankTemplate

PARSER = BankTemplate(
    "canonico",
    "MIXED",
    ("banco", "referencia", "fecha", "monto"),
    ",",
    "%Y-%m-%d",
    "referencia",
    "fecha",
    "monto",
)
