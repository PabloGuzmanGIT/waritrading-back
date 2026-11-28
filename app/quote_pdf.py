"""PDF de una cotización para el cliente (fpdf2, A4).

Solo muestra lo que ve el cliente: descripción, cantidad, precio unitario y
total. Nunca costos, márgenes ni notas internas. Montos en la moneda de la
cotización (USD = S/ ÷ tipo de cambio). Idioma: es | en.
"""
import datetime
from pathlib import Path

from fpdf import FPDF

from app.company import COMPANY
from app.quoting import default_description

LOGO = Path(__file__).parent / "assets" / "logo.png"

NAVY = (11, 34, 60)
GREEN = (85, 158, 50)
GREY = (100, 116, 139)
LIGHT = (241, 247, 236)
BORDER = (226, 232, 240)

L = {
    "es": {
        "title": "COTIZACIÓN", "number": "N.°", "date": "Fecha", "valid": "Válida hasta",
        "client": "Cliente", "company": "Empresa", "doc": "RUC / Doc.", "country": "País", "email": "Correo",
        "desc": "Descripción", "qty": "Cantidad", "unit": "P. unitario", "total": "Total",
        "grand": "TOTAL", "terms": "Condiciones", "fx": "Tipo de cambio referencial: S/ {fx:.3f} por US$.",
        "toll": "Maquila: el cliente entrega la materia prima.",
        "footer": "Precios sujetos a disponibilidad de materia prima y vigentes hasta la fecha indicada.",
        "page": "Página {n} de {t}", "units": "u", "per_u": "/u", "per_kg": "/kg",
    },
    "en": {
        "title": "QUOTATION", "number": "No.", "date": "Date", "valid": "Valid until",
        "client": "Client", "company": "Company", "doc": "Tax ID", "country": "Country", "email": "Email",
        "desc": "Description", "qty": "Quantity", "unit": "Unit price", "total": "Total",
        "grand": "TOTAL", "terms": "Terms", "fx": "Reference exchange rate: S/ {fx:.3f} per US$.",
        "toll": "Toll processing: raw material supplied by the client.",
        "footer": "Prices subject to raw material availability and valid until the date shown.",
        "page": "Page {n} of {t}", "units": "units", "per_u": "/unit", "per_kg": "/kg",
    },
}

_REPLACE = {
    "→": "->", "←": "<-", "’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-",
    "…": "...", "•": "-", "≈": "~", "×": "x", " ": " ",
}


def _t(text) -> str:
    """Texto seguro para las fuentes base del PDF (latin-1)."""
    s = "" if text is None else str(text)
    for a, b in _REPLACE.items():
        s = s.replace(a, b)
    return s.encode("latin-1", "replace").decode("latin-1")


def _num(v: float, lang: str) -> str:
    # Perú usa coma de miles y punto decimal (igual que el portal): 1,234.56
    return f"{v:,.2f}"


def _money(v: float, moneda: str, lang: str) -> str:
    return f"{'US$' if moneda == 'USD' else 'S/'} {_num(v, lang)}"


def _fmt_date(d: datetime.date, lang: str) -> str:
    return d.strftime("%d/%m/%Y") if lang == "es" else d.strftime("%b %d, %Y")


def _qty(item: dict, lang: str) -> str:
    u, kg = item.get("unidades"), item.get("kg")
    units = L[lang]["units"]
    if u and kg:
        return f"{int(u):,} {units}\n({_num(kg, lang).rstrip('0').rstrip('.,')} kg)"
    if u:
        return f"{int(u):,} {units}"
    if kg:
        return f"{_num(kg, lang).rstrip('0').rstrip('.,')} kg"
    return "1"


def _unit_price(item: dict, conv, moneda: str, lang: str) -> str:
    total = conv(float(item["precio_total"]))
    if item.get("unidades"):
        return _money(total / item["unidades"], moneda, lang) + L[lang]["per_u"]
    if item.get("kg"):
        return _money(total / item["kg"], moneda, lang) + L[lang]["per_kg"]
    return _money(total, moneda, lang)


class _QuotePDF(FPDF):
    def __init__(self, lang: str):
        super().__init__(format="A4", unit="mm")
        self.lang = lang
        self.set_auto_page_break(auto=True, margin=22)
        self.set_margins(16, 14, 16)
        self.alias_nb_pages()

    def footer(self):
        self.set_y(-18)
        self.set_draw_color(*BORDER)
        self.line(16, self.get_y(), 194, self.get_y())
        c = COMPANY
        self.set_font("Helvetica", "", 7.5)
        self.set_text_color(*GREY)
        self.set_y(-16)
        self.cell(0, 4, _t(f"{c['legal_name']} · RUC {c['ruc']} · {c['phone']} · {c['web']}"), align="L")
        self.set_y(-12)
        self.cell(130, 4, _t(c["address"]), align="L")
        self.cell(0, 4, _t(L[self.lang]["page"].format(n=self.page_no(), t="{nb}")), align="R")


def build_quote_pdf(q, lang: str = "es") -> bytes:
    """`q` es un models.Cotizacion. Devuelve el PDF en bytes."""
    lang = lang if lang in L else "es"
    t = L[lang]
    moneda = q.moneda
    fx = q.tipo_cambio or 0
    conv = (lambda v: v / fx) if moneda == "USD" and fx else (lambda v: v)

    pdf = _QuotePDF(lang)
    pdf.add_page()
    c = COMPANY

    # --- Encabezado: marca a la izquierda, datos de la cotización a la derecha
    top = pdf.get_y()
    if LOGO.exists():
        pdf.image(str(LOGO), x=16, y=top, w=16)
    pdf.set_xy(35, top + 1)
    pdf.set_font("Helvetica", "B", 15)
    pdf.set_text_color(*NAVY)
    pdf.cell(80, 7, _t(c["name"]))
    pdf.set_xy(35, top + 8)
    pdf.set_font("Helvetica", "", 8)
    pdf.set_text_color(*GREY)
    pdf.multi_cell(85, 3.8, _t(f"{c['legal_name']} · RUC {c['ruc']}\n{c['address']}\n{c['phone']} · {c['email'][lang]}"))

    pdf.set_xy(120, top)
    pdf.set_font("Helvetica", "B", 17)
    pdf.set_text_color(*GREEN)
    pdf.cell(74, 8, _t(t["title"]), align="R")
    vence = q.fecha + datetime.timedelta(days=q.validez_dias)
    rows = [(t["number"], q.numero), (t["date"], _fmt_date(q.fecha, lang)), (t["valid"], _fmt_date(vence, lang))]
    y = top + 9
    for label, value in rows:
        pdf.set_xy(120, y)
        pdf.set_font("Helvetica", "", 8.5)
        pdf.set_text_color(*GREY)
        pdf.cell(40, 5, _t(label), align="R")
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_text_color(*NAVY)
        pdf.cell(34, 5, _t(value), align="R")
        y += 5

    pdf.set_y(max(pdf.get_y(), top + 26) + 4)
    pdf.set_draw_color(*GREEN)
    pdf.set_line_width(0.6)
    pdf.line(16, pdf.get_y(), 194, pdf.get_y())
    pdf.set_line_width(0.2)
    pdf.ln(5)

    # --- Cliente
    pdf.set_fill_color(*LIGHT)
    box_top = pdf.get_y()
    fields = [
        (t["client"], q.cliente_nombre), (t["company"], q.cliente_empresa), (t["doc"], q.cliente_doc),
        (t["country"], q.cliente_pais), (t["email"], q.cliente_email),
    ]
    fields = [(a, b) for a, b in fields if b]
    lines = (len(fields) + 1) // 2
    pdf.rect(16, box_top, 178, 6 + lines * 6, style="F")
    pdf.set_y(box_top + 3)
    for i in range(0, len(fields), 2):
        pdf.set_x(20)
        for label, value in fields[i:i + 2]:
            pdf.set_font("Helvetica", "", 8)
            pdf.set_text_color(*GREY)
            pdf.cell(22, 6, _t(label))
            pdf.set_font("Helvetica", "B", 9)
            pdf.set_text_color(*NAVY)
            pdf.cell(65, 6, _t(value)[:48])
        pdf.ln(6)
    pdf.set_y(box_top + 6 + lines * 6 + 6)

    # --- Tabla de ítems
    widths = (8, 92, 26, 26, 26)
    heads = ("#", t["desc"], t["qty"], t["unit"], t["total"])
    pdf.set_fill_color(*NAVY)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 8.5)
    for w, h, a in zip(widths, heads, ("C", "L", "R", "R", "R")):
        pdf.cell(w, 8, _t(h), fill=True, align=a)
    pdf.ln(8)

    total_moneda = 0.0
    pdf.set_draw_color(*BORDER)
    for i, item in enumerate(q.items, 1):
        desc = item.get("descripcion") or ""
        # Si la descripción es la automática en español, se usa la del idioma del PDF.
        if lang != "es" and desc == default_description(item, "es"):
            desc = default_description(item, lang)
        if item.get("modalidad") == "maquila" and not any(w in desc.lower() for w in ("maquila", "toll")):
            desc += f"\n{t['toll']}"
        line_total = conv(float(item["precio_total"]))
        total_moneda += line_total
        cells = (str(i), desc, _qty(item, lang), _unit_price(item, conv, moneda, lang), _money(line_total, moneda, lang))
        # Altura de la fila según el texto más largo (descripción o cantidad).
        pdf.set_font("Helvetica", "", 9)
        n_lines = max(len(pdf.multi_cell(widths[1] - 2, 5, _t(desc), dry_run=True, output="LINES")),
                      len(cells[2].split("\n")), 1)
        h = n_lines * 5 + 4
        if pdf.get_y() + h > pdf.h - 30:
            pdf.add_page()
        y0 = pdf.get_y()
        x = 16
        for j, (w, txt) in enumerate(zip(widths, cells)):
            pdf.set_xy(x, y0 + 2)
            pdf.set_text_color(*(NAVY if j in (1, 4) else (51, 65, 85)))
            pdf.set_font("Helvetica", "B" if j == 4 else "", 9)
            pdf.multi_cell(w - (2 if j == 1 else 0), 5, _t(txt), align="L" if j == 1 else ("C" if j == 0 else "R"))
            x += w
        pdf.set_y(y0 + h)
        pdf.line(16, pdf.get_y(), 194, pdf.get_y())

    # --- Total
    pdf.ln(3)
    pdf.set_x(16 + sum(widths[:3]))
    pdf.set_fill_color(*LIGHT)
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_text_color(*NAVY)
    pdf.cell(widths[3], 10, _t(t["grand"]), fill=True, align="R")
    pdf.set_text_color(*GREEN)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(widths[4], 10, _t(_money(round(total_moneda, 2), moneda, lang)), fill=True, align="R")
    pdf.ln(12)

    pdf.set_font("Helvetica", "", 8)
    pdf.set_text_color(*GREY)
    if moneda == "USD" and fx:
        pdf.cell(0, 4.5, _t(t["fx"].format(fx=fx)))
        pdf.ln(4.5)

    # --- Condiciones
    if q.condiciones:
        pdf.ln(3)
        pdf.set_font("Helvetica", "B", 9.5)
        pdf.set_text_color(*NAVY)
        pdf.cell(0, 6, _t(t["terms"]))
        pdf.ln(6)
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(51, 65, 85)
        pdf.multi_cell(0, 4.8, _t(q.condiciones))

    pdf.ln(4)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(*GREY)
    pdf.multi_cell(0, 4.2, _t(t["footer"]))

    return bytes(pdf.output())
