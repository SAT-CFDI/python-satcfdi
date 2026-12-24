"""
El complemento de impuestos locales con varias retenciones y varios traslados.

Al sellar se escribe el XML y luego se vuelve a leer; si se pierde un nodo, el sello deja de ser válido.
"""
from decimal import Decimal

from satcfdi.cfdi import CFDI
from satcfdi.create.cfd import implocal10

RETENCIONES = [
    implocal10.RetencionesLocales("5 al millar", Decimal("0.50"), Decimal("50.00")),
    implocal10.RetencionesLocales("Supervisión de obra", Decimal("2.00"), Decimal("200.00")),
]
TRASLADOS = [
    implocal10.TrasladosLocales("ISH", Decimal("4.00"), Decimal("400.00")),
    implocal10.TrasladosLocales("Impuesto adicional", Decimal("0.24"), Decimal("24.00")),
]


def _complemento(retenciones, traslados):
    return implocal10.ImpuestosLocales(
        total_de_retenciones=Decimal("250.00"),
        total_de_traslados=Decimal("424.00"),
        retenciones_locales=retenciones,
        traslados_locales=traslados,
    )


def test_varios_impuestos_locales():
    complemento = _complemento(RETENCIONES, TRASLADOS)
    xml = complemento.to_xml(validate=True)
    assert [n.get("ImpLocRetenido") or n.get("ImpLocTrasladado") for n in xml] == [
        "5 al millar", "Supervisión de obra", "ISH", "Impuesto adicional"
    ]

    leido = CFDI.from_xml(xml)
    assert leido["RetencionesLocales"] == RETENCIONES
    assert leido["TrasladosLocales"] == TRASLADOS
    assert leido.xml_bytes() == complemento.xml_bytes()


def test_un_impuesto_local():
    # Se puede dar uno solo, sin lista
    complemento = _complemento(RETENCIONES[0], TRASLADOS[0])
    leido = complemento.process(validate=True)
    assert leido["RetencionesLocales"] == RETENCIONES[:1]
    assert leido["TrasladosLocales"] == TRASLADOS[:1]


def test_sin_impuestos_locales():
    leido = _complemento(None, None).process(validate=True)
    assert "RetencionesLocales" not in leido
    assert "TrasladosLocales" not in leido
