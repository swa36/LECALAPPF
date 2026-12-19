"""Счёт на оплату для покупателя-юрлица: PDF в памяти.

Оформление — как у счетов newVDF и JooToon: шапка с логотипом, образец платёжного
поручения с QR-кодом, карточки поставщика и покупателя, таблица товаров, итог,
подпись с печатью. Сумма счёта — только товары: доставку оплачивают при получении.
Шрифты и логотип по умолчанию лежат в shop/invoice_assets/ — попадают в Docker-образ
и не зависят от шрифтов системы.
"""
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
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .models import SiteOrder


ASSETS_DIR = Path(__file__).with_name("invoice_assets")
FONT = "InvoiceDejaVuSans"
FONT_BOLD = "InvoiceDejaVuSansBold"
UNIT = "шт"

PAGE_MARGIN = 1.5 * cm
CONTENT_WIDTH = A4[0] - 2 * PAGE_MARGIN  # 18 см
FRAME_PADDING = 6  # внутренний отступ рамки reportlab: без поправки таблицы вылезают за поле
QR_SIZE = 3.8 * cm  # вместе с полем тишины; сам код — не меньше 3 см
GAP = 0.4 * cm
# Печать на фото подписи занимает примерно половину ширины: при 8 см она около 4 см, как настоящая.
SIGNATURE_WIDTH = 8 * cm
SIGNATURE_MAX_HEIGHT = 4.6 * cm

# Акцент — синий цвет логотипа и сайта; остальное нейтральное, чтобы счёт читался и в ч/б печати.
ACCENT = colors.HexColor("#365EDC")
ACCENT_SOFT = colors.HexColor("#EAF0FD")
INK = colors.HexColor("#1F2328")
MUTED = colors.HexColor("#6B7280")
RULE = colors.HexColor("#D5D9E0")
SOFT = colors.HexColor("#F4F5F7")
ZEBRA = colors.HexColor("#FAFAFB")
RADIUS = [4, 4, 4, 4]

MONTHS = (
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
)


class InvoiceUnavailable(ValueError):
    pass


def _register_fonts():
    registered = pdfmetrics.getRegisteredFontNames()
    for name, filename in ((FONT, "DejaVuSans.ttf"), (FONT_BOLD, "DejaVuSans-Bold.ttf")):
        if name not in registered:
            pdfmetrics.registerFont(TTFont(name, str(ASSETS_DIR / filename)))
    pdfmetrics.registerFontFamily(FONT, normal=FONT, bold=FONT_BOLD)


def _money(amount):
    return f"{amount:,.2f}".replace(",", " ").replace(".", ",")


def _vat(total, rate):
    return (total * rate / (100 + rate)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _vat_text(total, rate):
    if rate is None:
        return "Без НДС"
    return f"В том числе НДС {rate.normalize():f}%: {_money(_vat(total, rate))} ₽"


def _payment_qr(requisites, total, purpose, size=QR_SIZE):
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


def _image(source, width=None, height=None, max_height=None):
    """Картинка с сохранением пропорций: по ширине или по высоте; файл из админки или путь."""
    if hasattr(source, "open"):
        with source.open("rb") as file:
            source = BytesIO(file.read())
    image_width, image_height = ImageReader(source).getSize()
    if hasattr(source, "seek"):
        source.seek(0)
    if width is None:
        width = height * image_width / image_height
    height = width * image_height / image_width
    if max_height and height > max_height:
        width, height = width * max_height / height, max_height
    return Image(source, width=width, height=height)


def _signer(company_name):
    """«ИП Прокопов Денис Сергеевич» → («Индивидуальный предприниматель», «Прокопов Д. С.»)."""
    words = company_name.split()
    for prefix in (["ИП"], ["Индивидуальный", "предприниматель"]):
        if [word.lower() for word in words[:len(prefix)]] == [word.lower() for word in prefix]:
            surname, *rest = words[len(prefix):] or [""]
            initials = " ".join(f"{name[0]}." for name in rest if name)
            return "Индивидуальный предприниматель", " ".join(filter(None, [surname, initials]))
    return "Руководитель", ""


def _style(name, size=9, bold=False, align=TA_LEFT, color=INK, leading=None):
    return ParagraphStyle(
        name, fontName=FONT_BOLD if bold else FONT, fontSize=size,
        leading=leading or size * 1.3, alignment=align, textColor=color,
    )


def _styles():
    return {
        "company": _style("company", 10, bold=True, align=TA_RIGHT),
        "company_info": _style("company_info", 8, align=TA_RIGHT, color=MUTED),
        "title": _style("title", 17, bold=True, leading=22),
        "subtitle": _style("subtitle", 10, color=MUTED),
        "badge_label": _style("badge_label", 7.5, align=TA_CENTER, color=MUTED),
        "badge_value": _style("badge_value", 11, bold=True, align=TA_CENTER),
        "section": _style("section", 7.5, bold=True, color=MUTED),
        "text": _style("text", 8.5),
        "label": _style("label", 7, color=MUTED),
        "caption": _style("caption", 7, align=TA_CENTER, color=MUTED),
        "card_name": _style("card_name", 9.5, bold=True),
        "card_info": _style("card_info", 8, color=MUTED, leading=10.5),
        "th": _style("th", 7.5, bold=True, align=TA_CENTER, color=MUTED),
        "th_left": _style("th_left", 7.5, bold=True, color=MUTED),
        "td": _style("td", 8.5),
        "td_center": _style("td_center", 8.5, align=TA_CENTER, color=MUTED),
        "td_right": _style("td_right", 8.5, align=TA_RIGHT),
        "total_label": _style("total_label", 9, align=TA_RIGHT, color=MUTED),
        "total_value": _style("total_value", 9, bold=True, align=TA_RIGHT),
        "due_label": _style("due_label", 10, bold=True, align=TA_RIGHT, color=colors.white),
        "due_value": _style("due_value", 12, bold=True, align=TA_RIGHT, color=colors.white),
        "words": _style("words", 9, bold=True),
        "note": _style("note", 7.5, color=MUTED, leading=10),
        "sign": _style("sign", 9),
    }


def _layout(table, valign="TOP", **padding):
    """Таблица-раскладка без отступов: только расставляет содержимое."""
    style = [("VALIGN", (0, 0), (-1, -1), valign)]
    for side in ("LEFT", "RIGHT", "TOP", "BOTTOM"):
        style.append((f"{side}PADDING", (0, 0), (-1, -1), padding.get(side.lower(), 0)))
    table.setStyle(TableStyle(style))
    return table


def _header(requisites, s):
    logo = _image(requisites.logo or str(ASSETS_DIR / "logo.png"), height=1.1 * cm)
    company = [Paragraph(escape(requisites.company_name), s["company"]),
               Paragraph(escape(requisites.address), s["company_info"])]
    table = Table([[logo, company]], colWidths=(6 * cm, CONTENT_WIDTH - 6 * cm))
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("LINEBELOW", (0, 0), (-1, -1), 2, ACCENT),
    ]))
    return table


def _title(number, issued, deadline, s):
    title = [
        Paragraph(f"Счёт на оплату № {escape(number)}", s["title"]),
        Paragraph(f"от {issued.day} {MONTHS[issued.month - 1]} {issued.year} г.", s["subtitle"]),
    ]
    badge = Table(
        [[Paragraph("Действителен до", s["badge_label"])], [Paragraph(f"{deadline:%d.%m.%Y}", s["badge_value"])]],
        colWidths=(4 * cm,),
    )
    badge.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), ACCENT_SOFT),
        ("ROUNDEDCORNERS", RADIUS),
        ("TOPPADDING", (0, 0), (-1, 0), 6),
        ("TOPPADDING", (0, 1), (-1, 1), 0),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 7),
    ]))
    return _layout(Table([[title, badge]], colWidths=(CONTENT_WIDTH - 4 * cm, 4 * cm)), valign="MIDDLE")


def _payment_sample(requisites, purpose, qr, s):
    """Образец платёжного поручения слева, QR-код справа."""
    def key(text):
        return Paragraph(f'<font color="#6B7280">{text}</font>', s["text"])

    def field(value, caption):
        return [Paragraph(escape(value), s["text"]), Spacer(1, 3), Paragraph(caption, s["label"])]

    kpp = f" {escape(requisites.kpp)}" if requisites.kpp else ""
    rows = [
        [field(requisites.bank_name, "Банк получателя"), "", key("БИК"), Paragraph(escape(requisites.bik), s["text"])],
        ["", "", key("Сч.&nbsp;№"), Paragraph(escape(requisites.corr_account), s["text"])],
        [Paragraph(f'<font color="#6B7280">ИНН</font> {escape(requisites.inn)}', s["text"]),
         Paragraph(f'<font color="#6B7280">КПП</font>{kpp}', s["text"]),
         key("Сч.&nbsp;№"), Paragraph(escape(requisites.account), s["text"])],
        [field(requisites.company_name, "Получатель"), "", "", ""],
        [field(purpose, "Назначение платежа"), "", "", ""],
    ]
    sample_width = CONTENT_WIDTH - QR_SIZE - GAP
    sample = Table(rows, colWidths=(4.3 * cm, 3.2 * cm, 1.4 * cm, sample_width - 8.9 * cm))
    sample.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.8, RULE),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, RULE),
        ("ROUNDEDCORNERS", RADIUS),
        ("SPAN", (0, 0), (1, 1)),
        ("SPAN", (0, 3), (1, 3)),
        ("SPAN", (2, 2), (2, 3)),
        ("SPAN", (3, 2), (3, 3)),
        ("SPAN", (0, 4), (-1, 4)),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    qr_block = [qr, Paragraph("Отсканируйте в приложении банка", s["caption"])]
    return _layout(Table([[sample, "", qr_block]], colWidths=(sample_width, GAP, QR_SIZE)))


def _card(label, name, details, s, width, height=None):
    content = [
        Paragraph(label, s["section"]), Spacer(1, 3),
        Paragraph(name, s["card_name"]), Spacer(1, 2),
        Paragraph(details, s["card_info"]),
    ]
    card = Table([[content]], colWidths=[width], rowHeights=[height])
    card.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (-1, -1), SOFT),
        ("ROUNDEDCORNERS", RADIUS),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return card


def _parties(order, requisites, s):
    width = (CONTENT_WIDTH - GAP) / 2
    supplier = "<br/>".join(filter(None, [
        f"ИНН {escape(requisites.inn)}" + (f", КПП {escape(requisites.kpp)}" if requisites.kpp else ""),
        escape(requisites.address),
    ]))
    buyer = "<br/>".join(filter(None, [
        f"ИНН {escape(order.inn)}",
        f"тел.: {escape(order.phone)}" if order.phone else "",
    ]))
    cards = [
        ("ПОСТАВЩИК", escape(requisites.company_name), supplier),
        ("ПОКУПАТЕЛЬ", escape(order.organization), buyer),
    ]
    # Карточки одной высоты: меряем обе и берём большую.
    height = max(_card(*card, s, width).wrap(width, A4[1])[1] for card in cards)
    left, right = (_card(*card, s, width, height) for card in cards)
    return _layout(Table([[left, "", right]], colWidths=(width, GAP, width)))


def _items(items, s):
    head = [("№", "th"), ("Товары (работы, услуги)", "th_left"), ("Кол-во", "th"), ("Ед.", "th"),
            ("Цена, ₽", "th"), ("Сумма, ₽", "th")]
    widths = [0.8 * cm, None, 1.5 * cm, 1.0 * cm, 2.5 * cm, 2.7 * cm]
    widths[1] = CONTENT_WIDTH - sum(width for width in widths if width)
    rows = [[Paragraph(text, s[style]) for text, style in head]]
    for index, item in enumerate(items, start=1):
        rows.append([
            Paragraph(str(index), s["td_center"]),
            Paragraph(escape(item.name), s["td"]),
            Paragraph(str(item.quantity), s["td_right"]),
            Paragraph(UNIT, s["td_center"]),
            Paragraph(_money(item.price), s["td_right"]),
            Paragraph(f"<b>{_money(item.line_total)}</b>", s["td_right"]),
        ])
    table = Table(rows, colWidths=widths, repeatRows=1)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), SOFT),
        ("LINEBELOW", (0, 0), (-1, 0), 1.5, ACCENT),
        ("LINEBELOW", (0, 1), (-1, -1), 0.5, RULE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    for row in range(2, len(rows), 2):
        style.append(("BACKGROUND", (0, row), (-1, row), ZEBRA))
    table.setStyle(TableStyle(style))
    return table


def _totals(items, total, rate, s):
    rows = [
        [Paragraph("Итого:", s["total_label"]), Paragraph(_money(total), s["total_value"])],
        [
            Paragraph(f"В том числе НДС {rate.normalize():f}%:" if rate is not None else "Без НДС", s["total_label"]),
            Paragraph(_money(_vat(total, rate)) if rate is not None else "—", s["total_value"]),
        ],
        [Paragraph("К оплате, ₽:", s["due_label"]), Paragraph(_money(total), s["due_value"])],
    ]
    box_width = 8 * cm
    box = Table(rows, colWidths=(box_width - 3.4 * cm, 3.4 * cm))
    box.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, 1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, 1), 2),
        ("BACKGROUND", (0, 2), (-1, 2), ACCENT),
        ("ROUNDEDCORNERS", RADIUS),
        ("TOPPADDING", (0, 2), (-1, 2), 7),
        ("BOTTOMPADDING", (0, 2), (-1, 2), 8),
    ]))
    summary = [
        Paragraph(f"Всего наименований {len(items)}, на сумму {_money(total)} ₽", s["text"]),
        Spacer(1, 3),
        Paragraph(escape(get_string_by_number(total)), s["words"]),
    ]
    table = Table([[summary, box]], colWidths=(CONTENT_WIDTH - box_width, box_width))
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (0, 0), "BOTTOM"),
        ("VALIGN", (1, 0), (1, 0), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
    ]))
    return table


def _note(order, deadline, s):
    text = (
        f"Счёт действителен до {deadline:%d.%m.%Y}&nbsp;г. Оплата счёта означает согласие с условиями "
        "поставки товара. Товар отпускается по факту поступления денег на расчётный счёт поставщика."
    )
    if order.delivery_method != "pickup":
        text += " Доставка оплачивается при получении, в сумму счёта она не входит."
    table = Table([[Paragraph(text, s["note"])]], colWidths=(CONTENT_WIDTH,))
    table.setStyle(TableStyle([
        ("LINEBEFORE", (0, 0), (0, 0), 2, ACCENT),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 1),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
    ]))
    return table


def _signature(requisites, s):
    """«Индивидуальный предприниматель ___подпись с печатью___ Прокопов Д. С.»"""
    role, name = _signer(requisites.company_name)
    image = _image(requisites.signature, width=SIGNATURE_WIDTH, max_height=SIGNATURE_MAX_HEIGHT) \
        if requisites.signature else Spacer(SIGNATURE_WIDTH, 1.2 * cm)
    role_width = 6.4 * cm
    table = Table(
        [[Paragraph(role, s["sign"]), image, Paragraph(escape(name), s["sign"])]],
        colWidths=(role_width, SIGNATURE_WIDTH, CONTENT_WIDTH - role_width - SIGNATURE_WIDTH),
    )
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("LEFTPADDING", (2, 0), (2, 0), 8),
        # Линия для подписи — под картинкой, на уровне строки с фамилией.
        ("LINEBELOW", (1, 0), (1, 0), 0.6, INK),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    return table


def _footer(number, issued):
    """Номер счёта и страница внизу каждого листа — у многостраничного счёта листы не путаются."""
    text = f"Счёт на оплату № {number} от {issued:%d.%m.%Y}"

    def draw(canvas, doc):
        canvas.saveState()
        canvas.setFont(FONT, 7)
        canvas.setFillColor(MUTED)
        canvas.drawString(PAGE_MARGIN, 0.8 * cm, text)
        canvas.drawRightString(A4[0] - PAGE_MARGIN, 0.8 * cm, f"Стр. {doc.page}")
        canvas.restoreState()

    return draw


def build_invoice_pdf(order, requisites, items=None):
    """items — позиции заказа, если они уже загружены (или заказ ещё не сохранён, как в тестовом письме)."""
    if (
        order.payment_method != SiteOrder.PaymentMethod.INVOICE or order.status == SiteOrder.Status.CANCELED
        or order.goods_total <= 0 or not order.inn or not order.organization
    ):
        raise InvoiceUnavailable
    items = list(order.items.all() if items is None else items)
    total = order.goods_total
    if sum((item.line_total for item in items), Decimal("0.00")) != total:
        raise InvoiceUnavailable

    _register_fonts()
    s = _styles()
    issued = timezone.localdate(order.created_at)
    deadline = issued + timedelta(days=requisites.invoice_valid_days)
    heading = f"Счёт на оплату № {order.number} от {issued:%d.%m.%Y}"
    purpose = f"Оплата по счёту № {order.number} от {issued:%d.%m.%Y}. {_vat_text(total, requisites.vat_rate)}"

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=PAGE_MARGIN - FRAME_PADDING, rightMargin=PAGE_MARGIN - FRAME_PADDING,
        topMargin=1.2 * cm - FRAME_PADDING, bottomMargin=1.4 * cm - FRAME_PADDING,
        title=heading, author=requisites.company_name,
    )
    story = [
        _header(requisites, s),
        Spacer(1, 10),
        _title(order.number, issued, deadline, s),
        Spacer(1, 10),
        Paragraph("РЕКВИЗИТЫ ДЛЯ ОПЛАТЫ", s["section"]),
        Spacer(1, 5),
        _payment_sample(requisites, purpose, _payment_qr(requisites, total, purpose), s),
        Spacer(1, 8),
        _parties(order, requisites, s),
        Spacer(1, 10),
        _items(items, s),
        # Итог, сумма прописью и подпись не отрываются друг от друга при переносе страницы.
        KeepTogether([
            Spacer(1, 6),
            _totals(items, total, requisites.vat_rate, s),
            Spacer(1, 8),
            _note(order, deadline, s),
            Spacer(1, 6),
            _signature(requisites, s),
        ]),
    ]
    footer = _footer(order.number, issued)
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    buffer.seek(0)
    return buffer
