from app.bank_parsers.csv_parser import parse_csv

REQUIRED = {"banco", "referencia", "fecha", "monto"}
OPTIONAL = {"ordenante", "descripcion", "codigo_sugerido"}
NAME = "canonico"
VERSION = "1"

__all__ = ["NAME", "OPTIONAL", "REQUIRED", "VERSION", "parse_csv"]
