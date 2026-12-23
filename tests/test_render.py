import glob
import os
import time
from html import escape

import pytest

from satcfdi import render
from satcfdi.cfdi import CFDI
from satcfdi.render import BODY_TEMPLATE
from satcfdi.render.environment import CFDIEnvironment, DefaultCFDIEnvironment, BAA_SIN_PARTIR, BAA_TRAMO
from .utils import verify_result

current_dir = os.path.abspath(os.path.dirname(__file__))


def test_single_html_file():
    all_invoices = []
    for f in glob.iglob(os.path.join(current_dir, "invoices", "*.xml")):
        c = CFDI.from_file(f)
        all_invoices.append(c)

    res = render.html_str(all_invoices)
    # assert verify_result(res, "multiple_invoices.html")

    render.html_write(
        xlm=all_invoices,
        target=os.path.join(current_dir, "test_render", "multiple_invoices2.html"),
    )

    with open(os.path.join(current_dir, "test_render", "multiple_invoices2.html"), "r", encoding='utf-8') as f:
        assert f.read() == res

def verify_custom_template(invoice, path):
    template_env = CFDIEnvironment(
        templates_path=os.path.join(current_dir, 'templates')
    )

    assert verify_result(
        data=render.html_str(invoice, template=template_env.get_template("_main.html")),
        filename=f"{path}.html"
    )

def test_custom_template():
    xml_file = "cfdv40-ejemplo.xml"
    cfdi = CFDI.from_file(
        os.path.join(current_dir, 'cfdi_ejemplos/comprobante40', xml_file)
    )

    verify_custom_template(cfdi, xml_file)


def test_body_html():
    xml_file = "cfdv40-ejemplo.xml"
    cfdi = CFDI.from_file(
        os.path.join(current_dir, 'cfdi_ejemplos/comprobante40', xml_file)
    )

    body_html = render.html_str(cfdi, template=BODY_TEMPLATE)

    assert verify_result(
        data=body_html,
        filename=f"{xml_file}.body.html"
    )


def _timbrada(largo=None):
    """La factura timbrada de ejemplo; con `largo`, lleva un sello ficticio de ese tamaño."""
    cfdi = CFDI.from_file(
        os.path.join(current_dir, 'cfdi_ejemplos/comprobante40', 'cfdv40-ejemplo-signed-tfd.xml')
    )
    if largo:
        cfdi["Sello"] = ("0123456789" * largo)[:largo]
        cfdi["Complemento"]["TimbreFiscalDigital"]["SelloCFD"] = cfdi["Sello"]
    return cfdi


@pytest.mark.parametrize(
    "texto",
    ["", "a", "a&b<c", "x" * 344, "y" * BAA_SIN_PARTIR],
    ids=["vacio", "un-caracter", "con-escape", "sello-rsa", "limite"],
)
def test_baa_short_text_is_unchanged(texto):
    # Un posible corte entre cada carácter y nada más: así salen los sellos de hoy
    baa = DefaultCFDIEnvironment.filters["baa"]

    assert str(baa(texto)) == "&#8203;".join(escape(texto))


@pytest.mark.parametrize("largo", [BAA_SIN_PARTIR + 1, 5000])
def test_baa_long_text_is_split(largo):
    baa = DefaultCFDIEnvironment.filters["baa"]
    texto = ("0123456789" * largo)[:largo]
    res = str(baa(texto))

    # El mismo texto, con un posible corte entre cada carácter...
    assert res.replace("<wbr>", "") == "&#8203;".join(texto)
    # ...y partido en tramos de BAA_TRAMO caracteres
    tramos = [t.replace("&#8203;", "") for t in res.split("<wbr>")]
    assert max(map(len, tramos)) == BAA_TRAMO


def test_pdf_long_seal():
    def segundos(cfdi):
        inicio = time.process_time()
        assert render.pdf_bytes(cfdi).startswith(b"%PDF")
        return time.process_time() - inicio

    normal = segundos(_timbrada())
    cfdi = _timbrada(2000)

    # El sello sale completo, en el timbre y en su cadena original
    html = render.html_str(cfdi).replace("&#8203;", "").replace("<wbr>", "")
    assert html.count(cfdi["Sello"]) == 2

    # Sin los tramos, este PDF tarda unas 27 veces lo que el del sello de 344 caracteres
    assert segundos(cfdi) < 5 * normal
