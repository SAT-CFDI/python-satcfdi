"""
SAT.validate() solo debe dar por buena una factura si la timbró un PAC.

Todo es ficticio y se crea al vuelo: la autoridad, los sellos y las facturas. Los RFC son los de
prueba del SAT. No usa la red: `requests.get` devuelve los certificados inventados.
"""
import types
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest import mock

import pytest
from OpenSSL.crypto import X509
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import Encoding
from cryptography.x509.oid import NameOID

from satcfdi.cfdi import CFDI
from satcfdi.create.cfd import cfdi40, tfd10, tfd11
from satcfdi.create.retencion import retenciones10
from satcfdi.exceptions import CFDIError
from satcfdi.models import CertificateStore, Signer
from satcfdi.pacs.sat import SAT

RFC_EMISOR = "EKU9003173C9"
RFC_PAC = "AAA010101AAA"
RFC_SAT = "SAT970701NN3"
FECHA = datetime(2022, 3, 1, 12, 0, 0)


def _certificado(nombre, numero, rfc=None, sucursal=None, emisor=None, desde=2021, hasta=2025):
    """Crea un certificado con los mismos campos que usa el SAT. Sin `emisor`, se firma a sí mismo."""
    llave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    campos = [(NameOID.COMMON_NAME, nombre), (NameOID.ORGANIZATION_NAME, nombre)]
    if rfc:
        campos.append((NameOID.X500_UNIQUE_IDENTIFIER, rfc))
    if sucursal:
        campos.append((NameOID.ORGANIZATIONAL_UNIT_NAME, sucursal))
    sujeto = x509.Name([x509.NameAttribute(oid, valor) for oid, valor in campos])

    certificado = (
        x509.CertificateBuilder()
        .subject_name(sujeto)
        .issuer_name(emisor.certificate.to_cryptography().subject if emisor else sujeto)
        .public_key(llave.public_key())
        .serial_number(int.from_bytes(numero.encode(), "big"))
        .not_valid_before(datetime(desde, 1, 1, tzinfo=timezone.utc))
        .not_valid_after(datetime(hasta, 1, 1, tzinfo=timezone.utc))
        .sign(emisor.key if emisor else llave, hashes.SHA256())
    )
    return Signer(certificate=X509.from_cryptography(certificado), key=llave)


@pytest.fixture(scope="module")
def ficticios():
    autoridad = _certificado("AUTORIDAD FICTICIA", "00000000000000000001", desde=2015, hasta=2035)
    sucursal_pac = f"PAC{RFC_PAC}00001"
    return types.SimpleNamespace(
        autoridad=autoridad,
        emisor=_certificado("EMISOR FICTICIO", "30001000000500000001", RFC_EMISOR, "Matriz", autoridad),
        # Los certificados de los PAC están a nombre del SAT y el PAC figura en la sucursal
        pac=_certificado("SAT FICTICIO", "30001000000500000002", RFC_SAT, sucursal_pac, autoridad),
        pac_sat=_certificado("SAT FICTICIO", "30001000000500000003", RFC_SAT, "Megapac", autoridad),
        pac_vencido=_certificado("SAT FICTICIO", "30001000000500000004", RFC_SAT, sucursal_pac, autoridad, 2016, 2020),
        # Un emisor que llamó a su sucursal como a un PAC
        emisor_con_sucursal_pac=_certificado("EMISOR FICTICIO", "30001000000500000005", RFC_EMISOR, sucursal_pac, autoridad),
        # Copia los datos de un PAC, pero no lo emitió la autoridad
        pac_falso=_certificado("SAT FICTICIO", "30001000000500000006", RFC_SAT, sucursal_pac),
    )


@pytest.fixture
def validar(ficticios, tmp_path):
    """SAT().validate() con la autoridad ficticia y un repositorio de certificados ficticio."""
    repositorio = {
        s.certificate_number: s.certificate_bytes(Encoding.DER)
        for s in (ficticios.emisor, ficticios.pac, ficticios.pac_sat, ficticios.pac_vencido,
                  ficticios.emisor_con_sucursal_pac, ficticios.pac_falso)
    }

    def descargar(url, **_):
        certificado = repositorio.get(url.rsplit("/", 1)[1].removesuffix(".cer"))
        return types.SimpleNamespace(status_code=200 if certificado else 404, content=certificado)

    autoridades = CertificateStore([ficticios.autoridad.certificate.to_cryptography()])
    with mock.patch("satcfdi.transform.SAT_Certificate_Store", autoridades), \
            mock.patch("satcfdi.pacs.sat.requests.get", descargar), \
            mock.patch("satcfdi.pacs.sat.current_dir", str(tmp_path)):
        yield lambda xml: SAT().validate(CFDI.from_string(xml))


def _factura(emisor, lugar_expedicion="56820", fecha=FECHA):
    """CFDI 4.0: lleva el timbre 1.1."""
    factura = cfdi40.Comprobante(
        emisor=cfdi40.Emisor(rfc=emisor.rfc, nombre=emisor.legal_name, regimen_fiscal="601"),
        lugar_expedicion=lugar_expedicion,
        fecha=fecha,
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
    factura.sign(emisor)
    return factura


def _retencion(emisor):
    """Retención 1.0: lleva el timbre 1.0."""
    retencion = retenciones10.Retenciones(
        cve_retenc="16",
        emisor=retenciones10.Emisor(rfc_emisor=emisor.rfc),
        receptor=retenciones10.Receptor(
            nacionalidad="Nacional",
            nacional=retenciones10.Nacional(rfcrecep="KIJ0906199R1")
        ),
        periodo=retenciones10.Periodo(mes_ini=1, mes_fin=2, ejerc=2022),
        totales=retenciones10.Totales(
            monto_tot_operacion=Decimal("1000.00"),
            monto_tot_grav=Decimal("1000.00"),
            monto_tot_exent=Decimal("0.00"),
            monto_tot_ret=Decimal("0.00")
        ),
        fecha_exp=FECHA.replace(tzinfo=timezone(timedelta(hours=-6)))
    )
    retencion.sign(emisor)
    return retencion


def _timbrar(documento, firmante, rfc_pac=None, numero=None, fecha=FECHA + timedelta(minutes=5)):
    """Timbra con cualquier sello, como puede hacerlo a mano un emisor. Sin `rfc_pac`, timbre 1.0."""
    timbre = CFDI({
        "Version": "1.0" if rfc_pac is None else "1.1",
        "UUID": "00000000-0000-4000-8000-000000000001",
        "FechaTimbrado": fecha,
        "SelloCFD": documento["Sello"],
        "NoCertificadoSAT": numero or firmante.certificate_number,
        "SelloSAT": "",
    })
    if rfc_pac is None:
        timbre.tag, firmar = tfd10.TimbreFiscalDigital.tag, firmante.sign_sha1
    else:
        timbre.tag, firmar = tfd11.TimbreFiscalDigital.tag, firmante.sign_sha256
        timbre["RfcProvCertif"] = rfc_pac
    timbre["SelloSAT"] = firmar(timbre.cadena_original().encode())
    documento["Complemento"] = {"TimbreFiscalDigital": timbre}
    return documento.xml_bytes()


def test_acepta_el_timbre_de_un_pac(ficticios, validar):
    assert validar(_timbrar(_factura(ficticios.emisor), ficticios.pac, RFC_PAC)) is True


def test_acepta_el_timbre_1_0_de_un_pac(ficticios, validar):
    assert validar(_timbrar(_retencion(ficticios.emisor), ficticios.pac)) is True


def test_acepta_el_timbre_del_propio_sat(ficticios, validar):
    """Desde 2024 el certificado con el que timbra el SAT dice solo «Megapac»."""
    assert validar(_timbrar(_factura(ficticios.emisor), ficticios.pac_sat, RFC_SAT)) is True


def test_rechaza_el_timbre_del_propio_emisor(ficticios, validar):
    """El emisor timbra con su propio sello y deja vacío el RFC del PAC."""
    assert validar(_timbrar(_factura(ficticios.emisor), ficticios.emisor, rfc_pac="")) is False


def test_rechaza_el_timbre_1_0_del_propio_emisor(ficticios, validar):
    """El timbre 1.0 no lleva el RFC del PAC, así que ni siquiera hay que vaciarlo."""
    assert validar(_timbrar(_retencion(ficticios.emisor), ficticios.emisor)) is False


def test_rechaza_el_timbre_de_un_emisor_con_nombre_de_pac(ficticios, validar):
    """La sucursal la elige quien pide el sello: que diga «PAC…» no lo convierte en PAC."""
    firmante = ficticios.emisor_con_sucursal_pac
    assert validar(_timbrar(_factura(ficticios.emisor), firmante, RFC_PAC)) is False


def test_rechaza_el_timbre_de_un_pac_con_certificado_vencido(ficticios, validar):
    assert validar(_timbrar(_factura(ficticios.emisor), ficticios.pac_vencido, RFC_PAC)) is False


def test_rechaza_un_pac_que_no_emitio_el_sat(ficticios, validar):
    assert validar(_timbrar(_factura(ficticios.emisor), ficticios.pac_falso, RFC_PAC)) is False


@pytest.mark.parametrize("rfc_declarado", ["", "BBB010101BBB"])
def test_rechaza_un_rfc_de_pac_que_no_coincide(ficticios, validar, rfc_declarado):
    assert validar(_timbrar(_factura(ficticios.emisor), ficticios.pac, rfc_declarado)) is False


def test_rechaza_un_numero_de_certificado_que_es_una_ruta(ficticios, validar, tmp_path):
    """Con `..` en el número se lee cualquier .cer del disco en lugar del repositorio del SAT."""
    (tmp_path / "rdc.sat.gob.mx" / "rccf").mkdir(parents=True)
    (tmp_path / "recibidos").mkdir()
    (tmp_path / "recibidos" / "falso.cer").write_bytes(ficticios.pac_falso.certificate_bytes(Encoding.DER))

    xml = _timbrar(_factura(ficticios.emisor), ficticios.pac_falso, RFC_PAC, numero="../../recibidos/falso")
    assert validar(xml) is False


@pytest.mark.parametrize("numero", ["", "../../recibidos/falso", "3000100000050000000", "300010000005000000022"])
def test_el_numero_de_certificado_son_20_digitos(numero):
    with mock.patch("satcfdi.pacs.sat.requests.get") as descarga, pytest.raises(CFDIError):
        SAT().recover_certificate(numero)
    assert not descarga.called
