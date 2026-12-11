import io

import qrcode


def generate_qr_png_bytes(payload: str) -> bytes:
    """Generate a compact PNG QR code image for a reservation or table ordering URL."""
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#173D32", back_color="#FAF9F6")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf.getvalue()
