import io
from datetime import date
from decimal import Decimal
from uuid import uuid4

from PIL import Image, ImageDraw, ImageFilter

from app.adapters.image_quality import sharpness
from app.domain.reconciliation import Candidate, Extraction, decide_match


def receipt_png(blur: float = 0.0, gray: bool = False) -> bytes:
    """Imagen parecida a un comprobante: bloques de "texto" finos sobre fondo claro."""
    img = Image.new("RGB", (640, 420), "white")
    draw = ImageDraw.Draw(img)
    ink = (150, 150, 160) if gray else (10, 20, 60)
    for row in range(8):
        y = 40 + row * 42
        for col in range(18):
            x = 40 + col * 30
            draw.rectangle((x, y, x + 3 + (row * col) % 15, y + 14), fill=ink)
            draw.line((x, y + 18, x + 20, y + 18), fill=ink, width=1)
    if blur:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


def test_sharp_and_low_contrast_images_pass() -> None:
    sharp = sharpness(receipt_png())
    gray = sharpness(receipt_png(gray=True))
    assert sharp is not None and sharp >= 0.25
    assert gray is not None and gray >= 0.25  # una captura gris pero nítida no es "borrosa"


def test_blurred_image_scores_low() -> None:
    blurred = sharpness(receipt_png(blur=2.2))
    assert blurred is not None and blurred < 0.12


def test_not_an_image_or_flat_image_is_unknown() -> None:
    assert sharpness(b"%PDF-1.7 no es imagen") is None
    flat = io.BytesIO()
    Image.new("L", (100, 100), 255).save(flat, "PNG")
    assert sharpness(flat.getvalue()) is None


def test_blurry_photo_goes_to_review_even_with_exact_bank_match() -> None:
    extraction = Extraction(
        "Banco Pichincha", "TRX-1", date(2026, 1, 27), Decimal("185.00"), "REP-001", Decimal("1.00")
    )
    candidate = Candidate(
        uuid4(), "Banco Pichincha", "TRX-1", date(2026, 1, 27), Decimal("185.00"), None, False
    )
    args = dict(
        confidence_threshold=Decimal("0.85"),
        tolerance_cents=0,
        date_tolerance_days=3,
        open_charge_balance=Decimal("185.00"),
        student_count=1,
    )
    assert decide_match(extraction, [candidate], **args).state == "MATCHED_AUTO"
    blurry = decide_match(extraction, [candidate], blurry_image=True, **args)
    assert (blurry.state, blurry.reasons) == ("NEEDS_REVIEW", ("BLURRY_IMAGE",))
