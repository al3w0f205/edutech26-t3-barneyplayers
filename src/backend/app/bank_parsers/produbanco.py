from app.bank_parsers.templates import BankTemplate

PARSER = BankTemplate(
    "produbanco",
    "PRODUBANCO",
    ("Fecha", "No. documento", "Concepto", "Valor debito", "Valor credito"),
    ";",
    "%Y-%m-%d",
    "No. documento",
    "Fecha",
    "Valor credito",
    "Valor debito",
    "Concepto",
)
