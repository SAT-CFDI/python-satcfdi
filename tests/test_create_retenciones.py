import base64
from datetime import datetime
from decimal import Decimal

from satcfdi.create.retencion import retenciones20
from satcfdi.create.retencion.intereses10 import Intereses
from satcfdi.create.retencion.retenciones20 import Retenciones
from tests.utils import get_signer


def test_retencion():
    pass


def test_firma_retencion20():
    signer = get_signer('xiqb891116qe4')
    retencion = Retenciones(
        lugar_exp_retenc="56820",
        cve_retenc="16",
        emisor=retenciones20.Emisor(rfc_e=signer.rfc, nom_den_raz_soc_e=signer.legal_name, regimen_fiscal_e="612"),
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
        ),
        fecha_exp=datetime(2022, 3, 1, 12, 0, 0)
    )
    retencion.sign(signer)

    assert retencion["NoCertificado"] == signer.certificate_number
    assert retencion["Certificado"] == signer.certificate_base64()
    assert signer.verify_sha256(
        data=retencion.cadena_original().encode(),
        signature=base64.b64decode(retencion["Sello"])
    )
