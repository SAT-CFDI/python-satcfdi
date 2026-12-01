import os
import subprocess
import sys
import textwrap

# Runs in a separate interpreter so that hiding weasyprint does not affect other tests.
# Setting sys.modules['weasyprint'] = None makes "import weasyprint" raise ImportError,
# the same as when the package is not installed.
SCRIPT = textwrap.dedent("""
    import sys
    sys.modules['weasyprint'] = None

    import satcfdi
    import satcfdi.pacs.sat
    import satcfdi.cfdi
    import satcfdi.render as render
    import satcfdi.cli.main
    import satcfdi.accounting.contabilidad

    assert render.weasyprint is None

    # HTML of a stamped CFDI includes the TimbreFiscalDigital QR code, which needs Pillow
    from satcfdi.cfdi import CFDI
    invoice = CFDI.from_file(sys.argv[1])
    assert "data:image/png;base64" in render.html_str(invoice)

    for fn in (lambda: render.pdf_bytes(None), lambda: render.pdf_write(None, target=None)):
        try:
            fn()
        except ImportError as ex:
            assert 'pip install "satcfdi[pdf]"' in str(ex), str(ex)
        else:
            raise AssertionError("ImportError not raised")

    print("ok")
""")


current_dir = os.path.dirname(__file__)


def test_import_without_weasyprint():
    xml_file = os.path.join(current_dir, "cfdi_ejemplos", "comprobante40", "cfdv40-ejemplo-signed-tfd.xml")
    result = subprocess.run(
        [sys.executable, "-c", SCRIPT, xml_file],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "ok"
