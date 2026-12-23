"""
La hora local de cada huso horario del catálogo de códigos postales.

Cada huso se prueba en verano y en invierno, antes y después de que México quitara el horario de
verano (30 de octubre de 2022). Todo es ficticio y no usa la red.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest import mock

import pytest

from satcfdi.create.cfd import cfdi40
from satcfdi.create.retencion import retenciones20
from satcfdi.transform import get_timezone
from tests.test_validate_timbre import RFC_PAC, _factura, _timbrar, ficticios, validar  # noqa: F401

# Mediodía UTC de un día de julio de 2021, de enero de 2022, de enero de 2026 y de julio de 2026
INSTANTES = [datetime(2021, 7, 15, 12), datetime(2022, 1, 15, 12), datetime(2026, 1, 15, 12), datetime(2026, 7, 15, 12)]

# Las horas de diferencia con UTC que había en cada uno de esos instantes
CENTRO = (-5, -6, -6, -6)
HUSOS = [
    pytest.param("06000", CENTRO, id="centro"),  # Ciudad de México
    pytest.param("88000", (-5, -6, -6, -5), id="centro-en-frontera"),  # Nuevo Laredo
    pytest.param("22000", (-7, -8, -8, -7), id="noroeste"),  # Tijuana
    pytest.param("83000", (-7, -7, -7, -7), id="pacifico"),  # Hermosillo
    pytest.param("77500", (-5, -5, -5, -5), id="sureste"),  # Cancún
    # Chihuahua está en la zona centro desde el 30 de octubre de 2022
    pytest.param("31000", (-6, -7, -6, -6), id="chihuahua"),
    # Juárez viene como «Tiempo del Centro en Frontera» y sigue la hora de El Paso
    pytest.param("32000", (-6, -7, -7, -6), id="juarez"),
]


class _Reloj(datetime):
    """Un `datetime` con el reloj detenido en `instante`, que va en UTC."""
    instante = None

    @classmethod
    def now(cls, tz=None):
        return cls.instante.replace(tzinfo=timezone.utc).astimezone(tz)


@pytest.fixture
def reloj():
    with mock.patch("satcfdi.create.cfd.cfdi40.datetime", _Reloj), \
            mock.patch("satcfdi.create.retencion.retenciones20.datetime", _Reloj):
        yield _Reloj


@pytest.mark.parametrize("codigo_postal, desfases", HUSOS)
def test_hora_local_de_cada_huso(codigo_postal, desfases):
    huso = get_timezone(codigo_postal)
    for instante, desfase in zip(INSTANTES, desfases):
        local = huso.localize(instante + timedelta(hours=desfase))
        assert local.utcoffset() == timedelta(hours=desfase), instante


@pytest.mark.parametrize("codigo_postal, desfases", HUSOS)
def test_fecha_por_defecto_de_un_cfdi40(reloj, codigo_postal, desfases):
    for instante, desfase in zip(INSTANTES, desfases):
        reloj.instante = instante
        factura = cfdi40.Comprobante(
            emisor=cfdi40.Emisor(rfc="EKU9003173C9", nombre="EMISOR FICTICIO", regimen_fiscal="601"),
            lugar_expedicion=codigo_postal,
            receptor=cfdi40.Receptor(
                rfc="KIJ0906199R1",
                nombre="RECEPTOR FICTICIO",
                uso_cfdi="G03",
                domicilio_fiscal_receptor="59820",
                regimen_fiscal_receptor="601"
            ),
            conceptos=[cfdi40.Concepto(
                clave_prod_serv="10101702",
                cantidad=Decimal("1.00"),
                clave_unidad="E48",
                descripcion="SERVICIO FICTICIO",
                valor_unitario=Decimal("1000.00")
            )]
        )
        assert factura["Fecha"] == instante + timedelta(hours=desfase), instante


@pytest.mark.parametrize("codigo_postal, desfases", HUSOS)
def test_fecha_por_defecto_de_una_retencion20(reloj, codigo_postal, desfases):
    for instante, desfase in zip(INSTANTES, desfases):
        reloj.instante = instante
        retencion = retenciones20.Retenciones(
            lugar_exp_retenc=codigo_postal,
            cve_retenc="16",
            emisor=retenciones20.Emisor(rfc_e="EKU9003173C9", nom_den_raz_soc_e="EMISOR FICTICIO", regimen_fiscal_e="601"),
            receptor=retenciones20.Receptor(
                nacionalidad_r="Nacional",
                nacional=retenciones20.Nacional(
                    rfc_r="KIJ0906199R1",
                    nom_den_raz_soc_r="RECEPTOR FICTICIO",
                    domicilio_fiscal_r="59820"
                )
            ),
            periodo=retenciones20.Periodo(mes_ini="01", mes_fin="02", ejercicio="2022"),
            totales=retenciones20.Totales(
                monto_tot_operacion=Decimal("1000.00"),
                monto_tot_grav=Decimal("1000.00"),
                monto_tot_exent=Decimal("0.00"),
                monto_tot_ret=Decimal("0.00")
            )
        )
        assert retencion["FechaExp"] == instante + timedelta(hours=desfase), instante


@pytest.mark.parametrize("codigo_postal, desfases", HUSOS)
def test_validate_lee_cada_fecha_en_su_hora_local(ficticios, validar, codigo_postal, desfases):
    """`Fecha` va en la hora del lugar de expedición y `FechaTimbrado`, en la del centro."""
    for instante, desfase, centro in zip(INSTANTES, desfases, CENTRO):
        fecha = instante + timedelta(hours=desfase)
        timbrado = instante + timedelta(hours=centro, minutes=5)
        vistas = []

        def vigente(certificado, at):
            vistas.append(at.astimezone(timezone.utc).replace(tzinfo=None))
            return True

        factura = _timbrar(_factura(ficticios.emisor, codigo_postal, fecha), ficticios.pac, RFC_PAC, fecha=timbrado)
        with mock.patch("satcfdi.pacs.sat.verify_certificate", vigente):
            assert validar(factura) is True
        assert vistas == [instante, instante + timedelta(minutes=5)]
