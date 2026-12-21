from pathlib import Path
import json

import fitz
import pdfplumber
from pypdf import PdfReader


DOCUMENTS = {
    "gost": {
        "path": "data/ГОСТ 7.32-2017.pdf",
        "pages": [13, 15, 17, 19, 20]
    },
    "sto": {
        "path": "data/STO-13-2016_Studencheskie_raboty_oformlenie_versia2.pdf",
        "pages": [13, 17, 20, 21, 22, 23, 24]
    }
}

OUTPUT_DIR = Path("extraction_results")
OUTPUT_DIR.mkdir(exist_ok=True)


def print_and_save(file_path, content):
    """Сохраняет содержимое в файл и выводит его в консоль."""

    file_path.parent.mkdir(parents=True, exist_ok=True)

    file_path.write_text(content, encoding="utf-8")

    print("\n" + "=" * 90)
    print(f"ФАЙЛ: {file_path}")
    print("=" * 90)
    print(content)
    print("=" * 90)


def extract_pymupdf(path, pages):
    results = {}

    with fitz.open(path) as doc:
        for page_number in pages:
            page = doc[page_number - 1]

            results[page_number] = {
                "text": page.get_text("text"),
                "blocks": page.get_text("blocks"),
                "images_count": len(page.get_images(full=True))
            }

    return results


def extract_pdfplumber(path, pages):
    results = {}

    with pdfplumber.open(path) as pdf:
        for page_number in pages:
            page = pdf.pages[page_number - 1]

            results[page_number] = {
                "text": page.extract_text(
                    layout=False,
                    x_tolerance=3,
                    y_tolerance=3
                ),
                "tables": page.extract_tables(),
                "chars_count": len(page.chars)
            }

    return results


def extract_pypdf(path, pages):
    results = {}

    reader = PdfReader(path)

    for page_number in pages:
        page = reader.pages[page_number - 1]

        results[page_number] = {
            "text": page.extract_text()
        }

    return results


for document_name, config in DOCUMENTS.items():

    path = Path(config["path"])
    pages = config["pages"]

    if not path.exists():
        print(f"\nФайл не найден: {path.resolve()}")
        continue

    print("\n" + "#" * 90)
    print(f"ДОКУМЕНТ: {path.name}")
    print("#" * 90)

    extracted = {
        "PyMuPDF": extract_pymupdf(path, pages),
        "pdfplumber": extract_pdfplumber(path, pages),
        "pypdf": extract_pypdf(path, pages)
    }

    for tool_name, page_results in extracted.items():

        tool_dir = OUTPUT_DIR / document_name / tool_name

        for page_number, data in page_results.items():

            # 1. Основной извлечённый текст
            text = data.get("text") or "[Текст не извлечён]"

            text_file = tool_dir / f"page_{page_number}.txt"
            print_and_save(text_file, text)

            # 2. Таблицы pdfplumber
            if tool_name == "pdfplumber":

                tables_content = json.dumps(
                    data["tables"],
                    ensure_ascii=False,
                    indent=2
                )

                tables_file = tool_dir / f"page_{page_number}_tables.json"
                print_and_save(tables_file, tables_content)

                print(f"\nКоличество символов: {data['chars_count']}")

            # 3. Блоки PyMuPDF
            if tool_name == "PyMuPDF":

                blocks_content = json.dumps(
                    data["blocks"],
                    ensure_ascii=False,
                    indent=2
                )

                blocks_file = tool_dir / f"page_{page_number}_blocks.json"
                print_and_save(blocks_file, blocks_content)

                print(f"\nКоличество изображений: {data['images_count']}")

print("\n" + "#" * 90)
print("ОБРАБОТКА ВСЕХ ДОКУМЕНТОВ ЗАВЕРШЕНА")
print(f"Результаты сохранены в: {OUTPUT_DIR.resolve()}")
print("#" * 90)