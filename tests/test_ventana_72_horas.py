"""
Entre la fecha del comprobante y la del timbre no puede haber más de 72 horas.

Se prueba con los códigos postales y las fechas de `test_husos_horarios.py`: `Fecha` va en la hora
del lugar de expedición y `FechaTimbrado`, en la del centro, y las 72 horas son horas reales.
Todo es ficticio y no usa la red.
"""
from datetime import datetime, timedelta
from unittest import mock

import pytest

from tests.test_husos_horarios import CENTRO, HUSOS, INSTANTES
from tests.test_validate_timbre import RFC_PAC, _factura, _timbrar, ficticios, validar  # noqa: F401

DENTRO = [timedelta(minutes=5), timedelta(hours=71, minutes=59), timedelta(hours=72)]
FUERA = [timedelta(hours=72, minutes=1), timedelta(days=10)]

# En el centro, el horario de verano de 2022 empezó el 3 de abril y terminó el 30 de octubre:
# aquí la hora cambia entre la fecha y el timbre
CAMBIOS_DE_HORA = [
    pytest.param(datetime(2022, 4, 1, 18), -6, -5, id="empieza-el-horario-de-verano"),
    pytest.param(datetime(2022, 10, 28, 17), -5, -6, id="termina-el-horario-de-verano"),
]


@pytest.fixture
def validar_a(ficticios, validar):
    """Valida una factura expedida en `instante`, que va en UTC, y timbrada `despues`."""

    def validar_a(codigo_postal, instante, desfase, despues, centro):
        fecha = instante + timedelta(hours=desfase)
        timbrado = instante + despues + timedelta(hours=centro)
        factura = _factura(ficticios.emisor, codigo_postal, fecha)
        return validar(_timbrar(factura, ficticios.pac, RFC_PAC, fecha=timbrado))

    # Los certificados ficticios no cubren todas las fechas, y aquí solo se prueban las 72 horas
    with mock.patch("satcfdi.pacs.sat.verify_certificate", lambda certificado, at: True):
        yield validar_a


@pytest.mark.parametrize("codigo_postal, desfases", HUSOS)
def test_acepta_un_timbre_dentro_de_las_72_horas(validar_a, codigo_postal, desfases):
    for instante, desfase, centro in zip(INSTANTES, desfases, CENTRO):
        for despues in DENTRO:
            assert validar_a(codigo_postal, instante, desfase, despues, centro) is True, (instante, despues)


@pytest.mark.parametrize("codigo_postal, desfases", HUSOS)
def test_rechaza_un_timbre_posterior_a_las_72_horas(validar_a, codigo_postal, desfases):
    for instante, desfase, centro in zip(INSTANTES, desfases, CENTRO):
        for despues in FUERA:
            assert validar_a(codigo_postal, instante, desfase, despues, centro) is False, (instante, despues)


@pytest.mark.parametrize("instante, desfase, centro", CAMBIOS_DE_HORA)
def test_las_72_horas_no_cambian_con_el_horario_de_verano(validar_a, instante, desfase, centro):
    assert validar_a("06000", instante, desfase, timedelta(hours=71, minutes=59), centro) is True
    assert validar_a("06000", instante, desfase, timedelta(hours=72, minutes=1), centro) is False
