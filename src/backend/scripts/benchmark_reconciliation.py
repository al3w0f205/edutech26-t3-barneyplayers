"""Prepare and score the synthetic reconciliation time trial."""

import argparse
import csv
import math
from pathlib import Path

from PIL import Image, ImageDraw

CASES = (
    "MATCHED",
    "MATCHED",
    "NEEDS_REVIEW",
    "PENDING_STATEMENT",
    "MATCHED",
    "DUPLICATE",
    "NEEDS_REVIEW",
    "MATCHED",
    "PENDING_STATEMENT",
    "NEEDS_REVIEW",
)


def write_csv(path: Path, header: list[str], rows: list[list[object]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(header)
        writer.writerows(rows)


def prepare(root: Path) -> None:
    root.mkdir()
    key: list[list[object]] = []
    for batch, base in (("A", 700), ("B", 800)):
        folder = root / batch
        folder.mkdir()
        bank: list[list[object]] = []
        charges: list[list[object]] = []
        ocr: list[list[object]] = []
        date = "2026-01-27" if batch == "A" else "2026-01-28"
        name = "Banco Pichincha"
        for index, state in enumerate(CASES, start=1):
            case = f"{batch}{index:02d}"
            n = base + (1 if state == "DUPLICATE" else index)
            student, guardian, reference = f"EST-{n}", f"REP-{n}", f"TRX-{20260000 + n}"
            due = 140 + n % 100 + (10 if batch == "B" else 0)
            shown = due + 2 if index in (3, 7) else due - 40 if index == 10 else due
            filename = f"{case}.png"
            image = Image.new("RGB", (600, 260), "white")
            draw = ImageDraw.Draw(image)
            draw.multiline_text(
                (24, 24),
                f"COMPROBANTE SINTETICO {case}\n\nBanco: {name}\n"
                f"Referencia: {reference}\nFecha: {date}\nMonto: USD {shown}.00\n"
                f"Ordenante: {guardian}\nEstudiante: {student}",
                fill="black",
                spacing=9,
                font_size=19,
            )
            image.save(folder / filename)
            if state != "DUPLICATE":
                charges.append([student, guardian, f"{due}.00", "2026-01-10"])
                if state != "PENDING_STATEMENT":
                    bank_amount = shown if index == 10 else due
                    bank.append([name, reference, date, f"{bank_amount}.00", guardian])
            ocr.append([case, filename, student, guardian, name, reference, date, f"{shown}.00"])
            key.append([case, "NEEDS_REVIEW" if state == "DUPLICATE" else state])
        write_csv(
            folder / "extracto.csv", ["banco", "referencia", "fecha", "monto", "ordenante"], bank
        )
        write_csv(
            folder / "cargos.csv", ["estudiante", "representante", "pendiente", "vence"], charges
        )
        write_csv(
            folder / "decisiones.csv",
            ["caso", "decision", "automatico"],
            [[f"{batch}{i:02d}", "", ""] for i in range(1, 11)],
        )
        write_csv(
            root / f"OCR_{batch}.csv",
            [
                "caso",
                "archivo",
                "estudiante",
                "representante",
                "banco",
                "referencia",
                "fecha",
                "monto",
            ],
            ocr,
        )
    write_csv(root / "clave.csv", ["caso", "decision"], key)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def evaluate(path: Path, key: dict[str, str], assisted: bool) -> tuple[str, int, int, int, int]:
    rows = read_csv(path)
    case_ids = [row["caso"] for row in rows]
    batch = case_ids[0][:1] if case_ids else ""
    if len(case_ids) != 10 or set(case_ids) != {f"{batch}{i:02d}" for i in range(1, 11)}:
        raise ValueError("Cada registro debe contener los diez casos del mismo lote")
    hits = false_matches = automatic = reviews = 0
    for row in rows:
        actual, expected = row["decision"].strip(), key[row["caso"]]
        auto = row["automatico"].strip()
        if actual not in {"MATCHED", "NEEDS_REVIEW", "PENDING_STATEMENT"}:
            raise ValueError(f"Decisión inválida para {row['caso']}")
        if (
            auto not in {"", "SI", "NO"}
            or (auto == "SI" and (not assisted or actual != "MATCHED"))
            or (assisted and not auto)
        ):
            raise ValueError(f"Campo automatico inválido para {row['caso']}")
        hits += actual == expected
        false_matches += actual == "MATCHED" and expected != "MATCHED"
        automatic += auto == "SI"
        reviews += actual == "NEEDS_REVIEW"
    return batch, hits, false_matches, automatic, reviews


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("prepare")
    build.add_argument("output", type=Path)
    report = commands.add_parser("report")
    report.add_argument("key", type=Path)
    report.add_argument("manual_csv", type=Path)
    report.add_argument("assisted_csv", type=Path)
    report.add_argument("--manual-seconds", type=float, required=True)
    report.add_argument("--assisted-seconds", type=float, required=True)
    report.add_argument("--wait-seconds", type=float, required=True)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.output)
        return
    times = (args.manual_seconds, args.assisted_seconds, args.wait_seconds)
    if not all(math.isfinite(t) and t >= 0 for t in times) or min(times[:2]) <= 0:
        parser.error("Usa tiempos activos positivos y un tiempo de espera mayor o igual a cero")
    key = {row["caso"]: row["decision"] for row in read_csv(args.key)}
    manual = evaluate(args.manual_csv, key, assisted=False)
    assisted = evaluate(args.assisted_csv, key, assisted=True)
    if manual[0] == assisted[0]:
        parser.error("Cada método debe usar un lote distinto")
    saved = times[0] - times[1]
    for label, result in (("Manual", manual), ("EduMatch", assisted)):
        _, hits, errors, automatic, reviews = result
        print(
            f"{label}: {hits}/10 correctos, {errors} conciliaciones incorrectas, "
            f"{automatic} automáticas y {reviews} en revisión."
        )
    print(f"Tiempo activo: {times[0] / 60:.2f} min manual, {times[1] / 60:.2f} min EduMatch")
    print(
        f"Ahorro: {saved / 60:.2f} min ({saved / times[0]:.1%}). "
        f"Espera automática: {times[2]:.1f} s"
    )


if __name__ == "__main__":
    main()
