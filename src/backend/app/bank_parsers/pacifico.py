from app.bank_parsers.templates import BankTemplate

PARSER = BankTemplate(
    "pacifico",
    "PACIFICO",
    ("FECHA", "REFERENCIA", "DESCRIPCION", "DEBITO", "CREDITO"),
    ";",
    "%d/%m/%Y",
    "REFERENCIA",
    "FECHA",
    "CREDITO",
    "DEBITO",
    "DESCRIPCION",
)
