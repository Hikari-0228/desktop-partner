"""把各種檔案轉成 PDF。

圖片用 Pillow、文字用 Qt 排版、Word/Excel/PowerPoint 請電腦上的 Office 幫忙轉。
"""

import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageOps
from pypdf import PdfReader, PdfWriter
from PySide6.QtCore import QMarginsF
from PySide6.QtGui import QFont, QPageLayout, QPageSize, QPdfWriter, QTextDocument

IMAGES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
TEXTS = {".txt", ".md", ".csv", ".log"}
WORD = {".doc", ".docx", ".rtf", ".odt"}
EXCEL = {".xls", ".xlsx", ".ods"}
SLIDES = {".ppt", ".pptx", ".odp"}
SUPPORTED = IMAGES | TEXTS | WORD | EXCEL | SLIDES | {".pdf"}


class ConvertFailed(Exception):
    """轉檔失敗；訊息會直接顯示給使用者看。"""


def image_to_pdf(source: Path, target: Path) -> None:
    """把圖片置中放在 A4 頁面上。"""
    with Image.open(source) as opened:
        image = ImageOps.exif_transpose(opened).convert("RGBA")  # 手機照片靠 EXIF 記錄方向，先轉正
    dpi = 200
    page_size = (int(8.27 * dpi), int(11.69 * dpi))
    if image.width > image.height:
        page_size = page_size[::-1]  # 橫的圖片用橫的紙
    page = Image.new("RGB", page_size, "white")
    margin = dpi // 3
    image.thumbnail((page.width - margin * 2, page.height - margin * 2))  # 只會縮小，不會放大
    corner = ((page.width - image.width) // 2, (page.height - image.height) // 2)
    page.paste(image, corner, mask=image)  # mask 讓透明的地方露出白底
    page.save(target, "PDF", resolution=dpi, quality=92)


def read_text(source: Path) -> str:
    """依序嘗試常見的編碼；舊的繁體中文檔案多半是 cp950（Big5）。"""
    data = source.read_bytes()
    encodings = ["utf-16"] if data[:2] in (b"\xff\xfe", b"\xfe\xff") else ["utf-8-sig", "cp950"]
    for encoding in encodings:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ConvertFailed("看不懂這個檔案的文字編碼")


def text_to_pdf(source: Path, target: Path) -> None:
    document = QTextDocument()
    document.setDefaultFont(QFont("Microsoft JhengHei", 11))
    if source.suffix.lower() == ".md":
        document.setMarkdown(read_text(source))
    else:
        document.setPlainText(read_text(source))
    writer = QPdfWriter(str(target))
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageMargins(QMarginsF(18, 18, 18, 18), QPageLayout.Unit.Millimeter)
    document.print_(writer)


def office_to_pdf(source: Path, target: Path) -> None:
    """優先用 Microsoft Office，沒有的話改用 LibreOffice。"""
    if sys.platform == "win32":
        try:
            return microsoft_office(source, target)
        except Exception as error:  # Office 的錯誤種類很多，統一改試下一個方法
            print(f"Microsoft Office 轉檔失敗：{error}", file=sys.stderr)
    program = find_libreoffice()
    if not program:
        raise ConvertFailed("無法用 Microsoft Office 轉檔，也找不到 LibreOffice")
    with tempfile.TemporaryDirectory() as folder:
        command = [program, "--headless", "--convert-to", "pdf", "--outdir", folder, str(source)]
        try:
            subprocess.run(command, capture_output=True, timeout=120, check=True)
        except subprocess.SubprocessError as error:
            raise ConvertFailed("LibreOffice 轉檔失敗") from error
        result = Path(folder) / f"{source.stem}.pdf"
        if not result.exists():
            raise ConvertFailed("LibreOffice 無法開啟這個檔案")
        target.write_bytes(result.read_bytes())


def microsoft_office(source: Path, target: Path) -> None:
    """透過 COM（Windows 程式互相溝通的方式）遙控 Office。"""
    import pythoncom
    from win32com.client import DispatchEx

    pythoncom.CoInitialize()  # 每個執行緒用 COM 前都要先初始化
    kind = source.suffix.lower()
    app = None
    try:
        if kind in WORD:
            app = DispatchEx("Word.Application")
            app.AutomationSecurity = 3  # 不執行檔案裡的巨集
            app.DisplayAlerts = 0
            file = app.Documents.Open(str(source), ReadOnly=True, AddToRecentFiles=False)
            file.ExportAsFixedFormat(str(target), 17)
            file.Close(False)
        elif kind in EXCEL:
            app = DispatchEx("Excel.Application")
            app.AutomationSecurity = 3
            app.DisplayAlerts = False
            file = app.Workbooks.Open(str(source), UpdateLinks=0, ReadOnly=True)
            file.ExportAsFixedFormat(0, str(target))
            file.Close(False)
        else:
            app = DispatchEx("PowerPoint.Application")
            app.AutomationSecurity = 3
            file = app.Presentations.Open(str(source), ReadOnly=True, WithWindow=False)
            file.SaveAs(str(target), 32)
            file.Close()
            if app.Presentations.Count:
                app = None  # PowerPoint 只會有一個：使用者自己開著簡報時不能關掉它
    finally:
        if app is not None:
            app.Quit()
        pythoncom.CoUninitialize()


def find_libreoffice() -> str | None:
    places = [
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
        "/usr/bin/soffice",
    ]
    return next((p for p in places if Path(p).exists()), None)


def free_name(folder: Path, stem: str) -> Path:
    """找一個還沒被用掉的檔名，避免蓋掉既有檔案。"""
    path = folder / f"{stem}.pdf"
    number = 2
    while path.exists():
        path = folder / f"{stem} ({number}).pdf"
        number += 1
    return path


def convert_one(source: Path, target: Path) -> None:
    kind = source.suffix.lower()
    if kind in IMAGES:
        image_to_pdf(source, target)
    elif kind in TEXTS:
        text_to_pdf(source, target)
    elif kind in WORD | EXCEL | SLIDES:
        office_to_pdf(source, target)
    elif kind == ".pdf":
        target.write_bytes(source.read_bytes())
    else:
        raise ConvertFailed(f"不支援 {kind or '這種'} 檔案")


def convert(files: list[Path], merge: bool, on_progress=lambda done: None) -> list[tuple[Path, str]]:
    """轉換一批檔案，結果存在原檔旁邊。

    回傳 (檔案, 錯誤訊息) 的清單；成功時檔案是新的 PDF，錯誤訊息是空字串。
    """
    results = []
    parts = []  # 合併模式下，先收集每一份轉好的 PDF
    with tempfile.TemporaryDirectory() as folder:
        for number, source in enumerate(files):
            on_progress(number)  # 告訴外面已經處理完幾個
            temp = Path(folder) / f"{number}.pdf"
            try:
                if source.suffix.lower() == ".pdf" and not merge:
                    raise ConvertFailed("已經是 PDF 了；想合併請勾選「合併成一份」")
                convert_one(source, temp)
                if merge:
                    parts.append((source, PdfReader(temp).pages[:]))
                else:
                    target = free_name(source.parent, source.stem)
                    target.write_bytes(temp.read_bytes())
                    results.append((target, ""))
            except ConvertFailed as error:
                results.append((source, str(error)))
            except Exception as error:  # 一個檔案壞掉，不該讓整批都失敗
                results.append((source, f"轉換失敗：{error}"))
        if parts:
            writer = PdfWriter()
            for _, pages in parts:
                for page in pages:
                    writer.add_page(page)
            first = parts[0][0]
            target = free_name(first.parent, f"{first.stem}_合併")
            writer.write(target)
            results.insert(0, (target, ""))
    return results
