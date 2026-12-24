"""
Si el certificado o un sello no se puede leer o verificar, SAT.validate() devuelve False, no una excepción.

Los certificados se llaman como uno emitido por la autoridad ficticia de `test_validate_timbre.py`.
Todo es ficticio y no usa la red.
"""
import base64
from unittest import mock

import pytest
from cryptography import x509
from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, x25519
from cryptography.hazmat.primitives.serialization import Encoding

from satcfdi.models import Certificate
from tests.test_validate_timbre import RFC_PAC, _factura, _timbrar, ficticios, validar  # noqa: F401

# Identificadores del mismo largo: se puede cambiar uno por otro sin rehacer el certificado
RSA = bytes.fromhex("2a864886f70d010101")
RSA_CON_SHA256 = bytes.fromhex("2a864886f70d01010b")
RSA_CON_MD2 = bytes.fromhex("2a864886f70d010102")
DESCONOCIDO = bytes.fromhex("2a864886f70d010163")

VERSION_3 = bytes.fromhex("a003020102")
VERSION_8 = bytes.fromhex("a003020107")  # no existe

# Cada uno recibe el certificado bueno
ILEGIBLES = [
    pytest.param(lambda bueno: b"", id="vacio"),
    pytest.param(lambda bueno: bueno[:-1], id="cortado"),
    pytest.param(lambda bueno: b"hola", id="no-es-un-certificado"),
    # Estos dos los lee OpenSSL, pero cryptography no
    pytest.param(lambda bueno: bueno.replace(VERSION_3, VERSION_8), id="version-8"),
    pytest.param(lambda bueno: bueno.replace(b"210101000000Z", b"211301000000Z"), id="mes-13"),
]

LLAVES = [
    pytest.param(lambda: ec.generate_private_key(ec.SECP256R1()), id="ecdsa-p256"),
    pytest.param(ed25519.Ed25519PrivateKey.generate, id="ed25519"),
    pytest.param(x25519.X25519PrivateKey.generate, id="x25519"),  # ni siquiera sirve para firmar
]


def _con_otra_llave(emisor, llave, firmante, digestion):
    """El certificado de `emisor` con la llave pública de `llave`, firmado por `firmante`."""
    original = emisor.certificate.to_cryptography()
    return (
        x509.CertificateBuilder()
        .subject_name(original.subject)
        .issuer_name(original.issuer)
        .public_key(llave.public_key())
        .serial_number(original.serial_number)
        .not_valid_before(original.not_valid_before_utc)
        .not_valid_after(original.not_valid_after_utc)
        .sign(firmante, digestion)
        .public_bytes(Encoding.DER)
    )


def _base64(certificado):
    return base64.b64encode(certificado).decode()


@pytest.fixture
def validar_con(ficticios, validar):
    """Valida una factura timbrada por un PAC, con otro `Certificado`, `Sello` o `SelloSAT`."""

    def validar_con(atributo, valor):
        factura = _factura(ficticios.emisor)
        if atributo != "SelloSAT":
            factura[atributo] = valor
        _timbrar(factura, ficticios.pac, RFC_PAC)
        if atributo == "SelloSAT":
            factura["Complemento"]["TimbreFiscalDigital"][atributo] = valor
        return validar(factura.xml_bytes())

    return validar_con


def test_acepta_el_certificado_sin_alterar(ficticios, validar_con):
    assert validar_con("Certificado", _base64(ficticios.emisor.certificate_bytes(Encoding.DER))) is True


@pytest.mark.parametrize("alterar", ILEGIBLES)
def test_rechaza_un_certificado_ilegible(ficticios, validar_con, alterar):
    bueno = ficticios.emisor.certificate_bytes(Encoding.DER)
    assert validar_con("Certificado", _base64(alterar(bueno))) is False


@pytest.mark.parametrize("valor", [pytest.param("A", id="un-caracter"), pytest.param("ñ", id="no-es-ascii")])
@pytest.mark.parametrize("atributo", ["Certificado", "Sello", "SelloSAT"])
def test_rechaza_un_base64_mal_formado(validar_con, atributo, valor):
    assert validar_con(atributo, valor) is False


def test_rechaza_un_certificado_firmado_con_ed25519(ficticios, validar_con):
    """La autoridad no lo firmó, solo lleva su nombre: no hace falta una firma válida para llegar aquí."""
    llave = ed25519.Ed25519PrivateKey.generate()
    certificado = _con_otra_llave(ficticios.emisor, llave, llave, None)
    assert validar_con("Certificado", _base64(certificado)) is False


@pytest.mark.parametrize("algoritmo", [
    pytest.param(RSA_CON_MD2, id="rsa-con-md2"),
    pytest.param(DESCONOCIDO, id="desconocido"),
])
def test_rechaza_un_certificado_firmado_con_un_algoritmo_desconocido(ficticios, validar_con, algoritmo):
    certificado = ficticios.emisor.certificate_bytes(Encoding.DER)
    assert validar_con("Certificado", _base64(certificado.replace(RSA_CON_SHA256, algoritmo))) is False


@pytest.mark.parametrize("generar", LLAVES)
def test_rechaza_un_sello_si_la_llave_no_es_rsa(ficticios, validar_con, generar):
    """Aquí la autoridad sí firmó el certificado: es la única forma de llegar a revisar el sello."""
    certificado = _con_otra_llave(ficticios.emisor, generar(), ficticios.autoridad.key, hashes.SHA256())
    assert validar_con("Certificado", _base64(certificado)) is False


def test_no_verifica_con_una_llave_desconocida(ficticios):
    certificado = ficticios.emisor.certificate_bytes(Encoding.DER)
    certificado = Certificate.load_certificate(certificado.replace(RSA, DESCONOCIDO))
    assert certificado.verify_sha256(b"datos", b"sello") is False
    assert certificado.verify_sha1(b"datos", b"sello") is False


def test_no_verifica_con_una_llave_que_cryptography_no_conoce(ficticios):
    """OpenSSL puede conocer un algoritmo que cryptography todavía no: hoy, SLH-DSA."""
    with mock.patch.object(Certificate, "public_key", side_effect=UnsupportedAlgorithm("SLH-DSA")):
        assert ficticios.emisor.verify_sha256(b"datos", b"sello") is False
