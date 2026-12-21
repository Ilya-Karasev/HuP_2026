import pymupdf
import json
import re


# 1. Настройки

PDF_PATH = "data/STO-13-2016_Studencheskie_raboty_oformlenie_versia2.pdf"

START_PAGE = 13
END_PAGE = 16

OUTPUT_JSON = "combined_pages_13_15.json"

HEADER_BOTTOM = 95
FOOTER_TOP = 790

MAX_LINE_GAP = 15
LEFT_MARGIN_TOLERANCE = 12


# 2. Распознавание структурных элементов

NUMBERED_PATTERN = re.compile(
    r"^\s*(\d+(?:\.\d+)*)(?:\.)?\s+(.+)$"
)

LIST_PATTERN = re.compile(
    r"^\s*[–—-]\s+(.+)$"
)


def detect_line_type(text):

    match = NUMBERED_PATTERN.match(text)

    if match:

        number = match.group(1)
        title_or_text = match.group(2)

        depth = len(number.split("."))

        # Номер без точек — раздел
        if depth == 1:
            return "heading", number

        # Два уровня — заголовок подраздела
        if depth == 2:
            return "heading", number

        # Три и более уровня — пункт
        return "numbered_paragraph", number

    if LIST_PATTERN.match(text):
        return "list_item", None

    return "text", None


# 3. Извлечение строк

doc = pymupdf.open(PDF_PATH)

all_lines = []

for page_number in range(START_PAGE, END_PAGE + 1):

    page = doc[page_number - 1]
    data = page.get_text("dict")

    for block_number, block in enumerate(
        data["blocks"], start=1
    ):

        if block.get("type") != 0:
            continue

        for line in block["lines"]:

            text = "".join(
                span["text"] for span in line["spans"]
            ).strip()

            if not text:
                continue

            x0, y0, x1, y1 = line["bbox"]

            if y0 <= HEADER_BOTTOM or y0 >= FOOTER_TOP:
                continue

            line_type, section_number = detect_line_type(text)

            all_lines.append({
                "text": text,
                "line_type": line_type,
                "section_number": section_number,
                "page_number": page_number,
                "source_block": block_number,
                "coordinates": {
                    "x0": round(x0, 2),
                    "y0": round(y0, 2),
                    "x1": round(x1, 2),
                    "y1": round(y1, 2)
                }
            })


all_lines.sort(
    key=lambda item: (
        item["page_number"],
        item["coordinates"]["y0"],
        item["coordinates"]["x0"]
    )
)


# 4. Объединение строк в структурные фрагменты

paragraphs = []
current = []

for line in all_lines:

    if not current:
        current.append(line)
        continue

    previous = current[-1]

    prev_coords = previous["coordinates"]
    curr_coords = line["coordinates"]

    same_page = (
        previous["page_number"] == line["page_number"]
    )

    if same_page:
        vertical_gap = curr_coords["y0"] - prev_coords["y1"]
    else:
        vertical_gap = 0

    # Новый структурный элемент всегда начинает фрагмент
    new_structural_element = (
        line["line_type"] in (
            "heading",
            "numbered_paragraph",
            "list_item"
        )
    )

    new_paragraph = False

    if new_structural_element:
        new_paragraph = True

    elif same_page:

        if vertical_gap > MAX_LINE_GAP:
            new_paragraph = True

        elif (
            curr_coords["x0"] - prev_coords["x0"]
            > LEFT_MARGIN_TOLERANCE
            and vertical_gap > 5
        ):
            new_paragraph = True

    if new_paragraph:
        paragraphs.append(current)
        current = [line]

    else:
        current.append(line)


if current:
    paragraphs.append(current)


# 5. Нормализация текста

def normalize_text(lines):

    result = ""

    for line in lines:

        text = line["text"].strip()

        if not text:
            continue

        if not result:
            result = text
            continue

        if (
            result.endswith("-")
            and re.match(r"^[а-яё]", text, re.IGNORECASE)
        ):
            result = result[:-1] + text

        else:
            result += " " + text

    return result



# 6. Формирование итоговых записей

result_paragraphs = []

# Контекст последнего структурного элемента
current_parent_number = None
current_parent_type = None


def get_hierarchical_parent(number):

    if not number:
        return None

    parts = number.split(".")

    if len(parts) == 1:
        return None

    return ".".join(parts[:-1])


for paragraph_number, paragraph_lines in enumerate(
    paragraphs, start=1
):

    original_text = "\n".join(
        line["text"] for line in paragraph_lines
    )

    normalized_text = normalize_text(paragraph_lines)

    first_line = paragraph_lines[0]

    element_type = first_line["line_type"]
    section_number = first_line["section_number"]

    parent_number = None
    parent_type = None

    if element_type == "heading":

        parent_number = get_hierarchical_parent(
            section_number
        )

        if parent_number:
            parent_type = "heading"

        current_parent_number = section_number
        current_parent_type = "heading"

    elif element_type == "numbered_paragraph":

        parent_number = get_hierarchical_parent(
            section_number
        )

        if parent_number:
            parent_type = "heading"

        current_parent_number = section_number
        current_parent_type = "numbered_paragraph"

    elif element_type in ("text", "list_item"):

        parent_number = current_parent_number
        parent_type = current_parent_type

    page_numbers = list(dict.fromkeys(
        line["page_number"] for line in paragraph_lines
    ))

    result_paragraphs.append({

        "paragraph_number": paragraph_number,

        "element_type": element_type,

        "section_number": section_number,

        "parent_number": parent_number,

        "parent_type": parent_type,

        "page_numbers": page_numbers,

        "original_text": original_text,

        "normalized_text": normalized_text,

        "lines": paragraph_lines
    })

# 7. Вывод результатов

print("ВОССТАНОВЛЕННЫЕ ФРАГМЕНТЫ")

for paragraph in result_paragraphs:

    print("\n" + "=" * 80)

    print("Тип:", paragraph["element_type"])
    print("Номер:", paragraph["section_number"])
    print("Родитель:", paragraph["parent_number"])
    print("Страницы:", paragraph["page_numbers"])

    print("\nИсходный текст:")
    print(paragraph["original_text"])

    print("\nНормализованный текст:")
    print(paragraph["normalized_text"])


# 8. Сохранение JSON

result = {

    "document_id": "STO-13-2016",

    "page_range": [
        START_PAGE,
        END_PAGE
    ],

    "paragraphs": result_paragraphs
}

with open(
    OUTPUT_JSON,
    "w",
    encoding="utf-8"
) as file:

    json.dump(
        result,
        file,
        ensure_ascii=False,
        indent=4
    )


doc.close()

print(f"\nРезультат сохранён: {OUTPUT_JSON}")
print("\nОбработка завершена.")