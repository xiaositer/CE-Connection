"""Offline QR matrix to Qt pixels. No serialization, files, clipboard or logging."""
from PySide6.QtGui import QImage
import segno


def qr_image(payload: str) -> QImage:
    if not isinstance(payload, str) or not 1 <= len(payload.encode('utf-8')) <= 1024:
        raise ValueError('Invalid bounded QR payload')
    symbol = segno.make_qr(payload, error='m', encoding='utf-8', boost_error=False)
    rows = list(symbol.matrix_iter(scale=4, border=4))
    width = len(rows[0])
    # RGB888 has an explicit stride; no PNG or serializer is used.
    pixels = b''.join(bytes((0, 0, 0) if dark else (255, 255, 255))
                      for row in rows for dark in row)
    return QImage(pixels, width, len(rows), width * 3, QImage.Format.Format_RGB888).copy()
