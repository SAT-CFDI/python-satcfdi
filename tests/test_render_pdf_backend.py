import builtins
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from satcfdi import render


@pytest.fixture(autouse=True)
def clear_pdf_backend_cache():
    render._pdf_backend.cache_clear()
    yield
    render._pdf_backend.cache_clear()


@pytest.mark.parametrize("function", [
    lambda: render.pdf_bytes(None),
    lambda: render.pdf_write(None, target=None),
])
def test_missing_weasyprint(monkeypatch, function):
    monkeypatch.setitem(sys.modules, "weasyprint", None)

    with pytest.raises(ImportError, match=r'pip install "satcfdi\[pdf\]"') as exc:
        function()

    assert isinstance(exc.value.__cause__, ModuleNotFoundError)


def test_missing_transitive_dependency_is_not_mislabeled(monkeypatch):
    real_import = builtins.__import__

    def missing_dependency(name, *args, **kwargs):
        if name == "weasyprint":
            raise ModuleNotFoundError("missing dependency", name="dependency")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", missing_dependency)
    with pytest.raises(ModuleNotFoundError, match="missing dependency"):
        render.pdf_bytes(None)


def test_system_library_error_preserves_cause(monkeypatch):
    error = OSError("library unavailable")
    backend = SimpleNamespace(CSS=Mock(side_effect=error))
    monkeypatch.setitem(sys.modules, "weasyprint", backend)

    with pytest.raises(ImportError, match="system libraries") as exc:
        render.pdf_bytes(None)

    assert exc.value.__cause__ is error


def test_pdf_backend_is_cached_and_used_by_both_functions(monkeypatch):
    css = object()
    document = SimpleNamespace(write_pdf=Mock(return_value=b"pdf"))
    backend = SimpleNamespace(CSS=Mock(return_value=css), HTML=Mock(return_value=document))
    monkeypatch.setitem(sys.modules, "weasyprint", backend)
    monkeypatch.setattr(render, "html_str", Mock(return_value="<html></html>"))

    assert render.pdf_bytes(None) == b"pdf"
    render.pdf_write(None, target="invoice.pdf")

    backend.CSS.assert_called_once_with(string="@page {margin: 1.0cm 1.27cm 1.1cm 0.85cm;}")
    assert backend.HTML.call_count == 2
    assert document.write_pdf.call_args_list[0].kwargs == {"stylesheets": [css]}
    assert document.write_pdf.call_args_list[1].kwargs == {
        "target": "invoice.pdf", "stylesheets": [css]
    }
