"""PDF dependencies load only when PDF renderer symbols are requested."""
import subprocess
import sys
import textwrap


def _run_in_subprocess(code):
    result = subprocess.run(
        [sys.executable, "-c", textwrap.dedent(code)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_non_pdf_imports_do_not_load_pdf_dependencies():
    _run_in_subprocess("""
        import sys

        import slidegraph.render
        assert "fitz" not in sys.modules and "pymupdf" not in sys.modules
        assert "slidegraph.render.pdf" not in sys.modules

        from slidegraph.render import render_pptx, render_html, render_svg
        assert "fitz" not in sys.modules and "pymupdf" not in sys.modules
        assert "slidegraph.render.pdf" not in sys.modules
        assert all(callable(fn) for fn in (render_pptx, render_html, render_svg))
    """)


def test_non_pdf_imports_work_with_pdf_dependencies_blocked():
    _run_in_subprocess("""
        import sys

        sys.modules["fitz"] = None
        sys.modules["pymupdf"] = None

        import slidegraph.render
        from slidegraph.render import render_pptx, render_html, render_svg

        assert all(callable(fn) for fn in (render_pptx, render_html, render_svg))
        assert sys.modules["fitz"] is None
        assert sys.modules["pymupdf"] is None
        assert "slidegraph.render.pdf" not in sys.modules
    """)


def test_pdf_symbols_load_on_demand():
    _run_in_subprocess("""
        from slidegraph.render import render_pdf, PdfRenderReport

        assert callable(render_pdf)
        assert isinstance(PdfRenderReport, type)
    """)


def test_unknown_symbol_raises_attribute_error():
    _run_in_subprocess("""
        import slidegraph.render

        try:
            getattr(slidegraph.render, "nonexistent_symbol")
        except AttributeError as error:
            assert str(error) == (
                "module 'slidegraph.render' has no attribute 'nonexistent_symbol'"
            )
        else:
            raise AssertionError("Expected AttributeError for nonexistent_symbol")
    """)
