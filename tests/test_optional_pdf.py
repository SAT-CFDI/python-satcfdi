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

    for fn in (lambda: render.pdf_bytes(None), lambda: render.pdf_write(None, target=None)):
        try:
            fn()
        except ImportError as ex:
            assert 'pip install "satcfdi[pdf]"' in str(ex), str(ex)
        else:
            raise AssertionError("ImportError not raised")

    print("ok")
""")


def test_import_without_weasyprint():
    result = subprocess.run(
        [sys.executable, "-c", SCRIPT],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "ok"
