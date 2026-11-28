from app.bank_parsers.templates import BankTemplate

PARSER = BankTemplate(
    "pichincha",
    "PICHINCHA",
    ("Fecha", "Referencia", "Detalle", "Debito", "Credito"),
    ";",
    "%d/%m/%Y",
    "Referencia",
    "Fecha",
    "Credito",
    "Debito",
    "Detalle",
)
