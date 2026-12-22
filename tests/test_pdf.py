import pytest
from PIL import Image
from pypdf import PdfReader, PdfWriter

from partner.pdf import convert, find_libreoffice


def text_of(path):
    return "".join(page.extract_text() for page in PdfReader(path).pages)


def test_each_file_and_no_overwrite(qt, tmp_path):
    Image.new("RGBA", (400, 200), (255, 0, 0, 128)).save(tmp_path / "圖.png")
    (tmp_path / "舊檔.txt").write_bytes("繁體中文 <b>".encode("cp950"))
    (tmp_path / "筆記.md").write_text("# Title\n\n- item", encoding="utf-8")
    (tmp_path / "圖.pdf").write_text("原本就有的檔案")
    results = convert([tmp_path / n for n in ("圖.png", "舊檔.txt", "筆記.md", "x.zip")], merge=False)
    assert [(p.name, bool(e)) for p, e in results] == [("圖 (2).pdf", False), ("舊檔.pdf", False), ("筆記.pdf", False), ("x.zip", True)]
    assert (tmp_path / "圖.pdf").read_text() == "原本就有的檔案"
    page = PdfReader(tmp_path / "圖 (2).pdf").pages[0].mediabox
    assert page.width > page.height  # 橫圖用橫的紙
    assert "Title" in text_of(tmp_path / "筆記.pdf") and "#" not in text_of(tmp_path / "筆記.pdf")


def test_merge_keeps_order_and_skips_broken(qt, tmp_path):
    writer = PdfWriter()
    writer.add_blank_page(100, 100)
    writer.add_blank_page(100, 100)
    writer.write(tmp_path / "a.pdf")
    (tmp_path / "b.pdf").write_text("這不是 PDF")
    (tmp_path / "c.txt").write_text("last page")
    results = convert([tmp_path / n for n in ("a.pdf", "b.pdf", "c.txt")], merge=True)
    merged, error = results[0]
    assert merged.name == "a_合併.pdf" and not error
    assert len(PdfReader(merged).pages) == 3 and "last" in text_of(merged)
    assert results[1][0].name == "b.pdf" and results[1][1]


@pytest.mark.skipif(not find_libreoffice(), reason="這台電腦沒有 LibreOffice")
def test_office(qt, tmp_path):
    (tmp_path / "文件.rtf").write_text(r"{\rtf1 Hello Office}")
    [(path, error)] = convert([tmp_path / "文件.rtf"], merge=False)
    assert not error and "Hello Office" in text_of(path)
