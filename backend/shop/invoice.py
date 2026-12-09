from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from django.utils import timezone
from number_to_string import get_string_by_number
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table

from .models import SiteOrder


ASSETS_DIR = Path(__file__).with_name("invoice_assets")
FONT = "InvoiceDejaVuSans"
FONT_BOLD = "InvoiceDejaVuSansBold"


class InvoiceUnavailable(ValueError):
    pass


def _register_fonts():
    registered = pdfmetrics.getRegisteredFontNames()
    for name, filename in ((FONT, "DejaVuSans.ttf"), (FONT_BOLD, "DejaVuSans-Bold.ttf")):
        if name not in registered:
            pdfmetrics.registerFont(TTFont(name, str(ASSETS_DIR / filename)))


def _money(amount):
    return f"{amount:,.2f}".replace(",", " ").replace(".", ",")


def _vat_text(total, rate):
    if rate is None:
        return "Без НДС"
    vat = (total * rate / (100 + rate)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"В том числе НДС {rate.normalize():f}%: {_money(vat)} ₽"


def _payment_qr(requisites, total, purpose, size=94):
    fields = {
        "Name": requisites.company_name, "PersonalAcc": requisites.account, "BankName": requisites.bank_name,
        "BIC": requisites.bik, "CorrespAcc": requisites.corr_account, "PayeeINN": requisites.inn,
        "KPP": requisites.kpp, "Sum": int(total * 100), "Purpose": purpose,
    }
    # ГОСТ Р 56042-2014: UTF-8, сумма в копейках, «|» разделяет поля.
    parts = ["ST00012"]
    for key, value in fields.items():
        value = " ".join(str(value).replace("|", " ").split())
        if value:
            parts.append(f"{key}={value}")
    widget = QrCodeWidget("|".join(parts), barLevel="M", barBorder=4)
    x1, y1, x2, y2 = widget.getBounds()
    drawing = Drawing(size, size, transform=[size / (x2 - x1), 0, 0, size / (y2 - y1), 0, 0])
    drawing.add(widget)
    return drawing


def _image(field, max_width, max_height):
    with field.open("rb") as source:
        data = BytesIO(source.read())
    width, height = ImageReader(data).getSize()
    scale = min(max_width / width, max_height / height)
    return Image(data, width=width * scale, height=height * scale)


def build_invoice_pdf(order, requisites):
    if (
        order.payment_method != SiteOrder.PaymentMethod.INVOICE or order.status == SiteOrder.Status.CANCELED
        or order.goods_total <= 0 or not order.inn or not order.organization
    ):
        raise InvoiceUnavailable
    items = list(order.items.all())
    total = order.goods_total
    if sum((item.line_total for item in items), Decimal("0.00")) != total:
        raise InvoiceUnavailable

    _register_fonts()
    body = ParagraphStyle("invoice", fontName=FONT, fontSize=9, leading=12)
    bold = ParagraphStyle("invoice-heading", parent=body, fontName=FONT_BOLD)
    title = ParagraphStyle("invoice-title", parent=bold, fontSize=15, leading=19)
    issued = timezone.localdate(order.created_at)
    deadline = issued + timedelta(days=requisites.invoice_valid_days)
    heading = f"Счёт на оплату № {order.number} от {issued:%d.%m.%Y}"
    vat = _vat_text(total, requisites.vat_rate)
    purpose = f"Оплата по счёту № {order.number} от {issued:%d.%m.%Y}. {vat}"
    qr = _payment_qr(requisites, total, purpose)

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=34, rightMargin=34, topMargin=28, bottomMargin=28, title=heading,
    )
    story = []
    if requisites.logo:
        logo = _image(requisites.logo, 130, 48)
        logo.hAlign = "LEFT"
        story.append(logo)
        story.append(Spacer(1, 8))
    story.extend([
        Paragraph(escape(heading), title),
        Paragraph(f"Счёт действителен до {deadline:%d.%m.%Y}." + (
            "" if order.delivery_method == "pickup" else " Доставка оплачивается при получении."
        ), body),
        Spacer(1, 12),
    ])

    bank_rows = [
        ("Получатель", requisites.company_name),
        ("ИНН", requisites.inn),
        ("Адрес", requisites.address),
        ("Банк", requisites.bank_name),
        ("БИК", requisites.bik),
        ("Расчётный счёт", requisites.account),
        ("Корр. счёт", requisites.corr_account),
        ("Назначение", purpose),
    ]
    if requisites.kpp:
        bank_rows[1] = ("ИНН / КПП", f"{requisites.inn} / {requisites.kpp}")
    bank = Table(
        [[Paragraph(label, bold), Paragraph(escape(value), body)] for label, value in bank_rows],
        colWidths=(90, 297),
        style=[("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP")],
    )
    story.extend([
        Table([[bank, qr]], colWidths=(401, 116), style=[("VALIGN", (0, 0), (-1, -1), "TOP")]),
        Spacer(1, 12),
        Paragraph(escape(f"Покупатель: {order.organization}, ИНН {order.inn}"), bold),
        Spacer(1, 8),
    ])

    rows = [[Paragraph(label, bold) for label in ("№", "Товар", "Кол-во", "Цена, ₽", "Сумма, ₽")]]
    for index, item in enumerate(items, start=1):
        rows.append([
            Paragraph(str(index), body), Paragraph(escape(item.name), body),
            Paragraph(str(item.quantity), body), Paragraph(_money(item.price), body),
            Paragraph(_money(item.line_total), body),
        ])
    story.append(Table(
        rows, colWidths=(32, 267, 52, 83, 83), repeatRows=1,
        style=[
            ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
            ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ],
    ))
    summary = [
        Spacer(1, 9), Paragraph(f"Итого к оплате: {_money(total)} ₽", bold), Paragraph(vat, body),
        Paragraph(get_string_by_number(total), body),
    ]
    if requisites.signature:
        signature = _image(requisites.signature, 250, 85)
        signature.hAlign = "LEFT"
        summary.extend([Spacer(1, 8), signature])
    story.append(KeepTogether(summary))
    doc.build(story)
    buffer.seek(0)
    return buffer
