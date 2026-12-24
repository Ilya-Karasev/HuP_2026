import pymupdf
import json
import re

# 1. Настройки

PDF_PATH = "data/STO-13-2016_Studencheskie_raboty_oformlenie_versia2.pdf"

START_PAGE = 16  # укажи фактическую страницу PDF
END_PAGE = 16

OUTPUT_JSON = "sto_5.2.2.json"

HEADER_BOTTOM = 95
FOOTER_TOP = 790

MAX_LINE_GAP = 15
LEFT_MARGIN_TOLERANCE = 12

# 2. Распознавание структурных элементов

# Заголовок раздела: 5
# Заголовок подраздела: 5.2
# Нумерованный пункт: 5.2.1, 5.2.1.1
NUMBERED_PATTERN = re.compile(
    r"^\s*(\d{1,2}(?:\.\d+)+|\d)\.?\s+(.+)$"
)

# Номер пункта, вынесенный на отдельную строку
NUMBER_ONLY_PATTERN = re.compile(
    r"^\s*(\d{1,2}(?:\.\d+)+)\.?\s*$"
)

DASH_LIST_PATTERN = re.compile(
    r"^\s*([–—-])\s+(.+)$"
)

LETTER_LIST_PATTERN = re.compile(
    r"^\s*([а-яё])\)\s*(.*)$",
    re.IGNORECASE
)

NUMBER_LIST_PATTERN = re.compile(
    r"^\s*(\d{1,2})\)\s*(.*)$"
)

def detect_line_type(text):

    match = NUMBERED_PATTERN.match(text)

    if match:

        number = match.group(1)
        depth = len(number.split("."))

        if depth == 1:
            return "heading", number, None

        if depth == 2:
            return "heading", number, None

        return "numbered_paragraph", number, None

    match = NUMBER_ONLY_PATTERN.match(text)

    if match:
        return "number_only", match.group(1), None

    match = DASH_LIST_PATTERN.match(text)

    if match:
        return "list_candidate", None, {
            "marker": match.group(1),
            "marker_type": "dash"
        }

    match = LETTER_LIST_PATTERN.match(text)

    if match:
        return "list_candidate", None, {
            "marker": match.group(1) + ")",
            "marker_type": "letter"
        }

    match = NUMBER_LIST_PATTERN.match(text)

    if match:
        return "list_candidate", None, {
            "marker": match.group(1) + ")",
            "marker_type": "number"
        }

    return "text", None, None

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

            line_type, section_number, list_marker = (
                detect_line_type(text)
            )

            all_lines.append({
                "text": text,
                "line_type": line_type,
                "section_number": section_number,
                "list_marker": list_marker,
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

    # Новый структурный элемент начинает отдельный фрагмент
    new_structural_element = (
        line["line_type"] in (
            "heading",
            "numbered_paragraph",
            "number_only",
            "list_candidate"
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


# Объединение отдельно извлечённого номера пункта
# с текстом, расположенным на следующей строке

merged_paragraphs = []

i = 0

while i < len(paragraphs):

    current_paragraph = paragraphs[i]
    first_line = current_paragraph[0]

    if (
        first_line["line_type"] == "number_only"
        and i + 1 < len(paragraphs)
    ):

        next_paragraph = paragraphs[i + 1]

        next_first_line = next_paragraph[0]

        # Объединяем номер с последующим текстом,
        # только если следующий фрагмент не является
        # другим структурным элементом или маркером списка.
        if next_first_line["line_type"] == "text":

            merged_lines = (
                current_paragraph + next_paragraph
            )

            for line in merged_lines:
                pass

            merged_lines[0]["line_type"] = (
                "numbered_paragraph"
            )

            merged_lines[0]["section_number"] = (
                first_line["section_number"]
            )

            merged_paragraphs.append(merged_lines)

            i += 2
            continue

    merged_paragraphs.append(current_paragraph)

    i += 1

paragraphs = merged_paragraphs

# 5. Нормализация текста

def normalize_text(lines):
    result = ""

    for line in lines:
        text = line["text"].strip()

        if not text:
            continue

        # Проверяем наличие мягкого переноса в конце строки
        soft_hyphen_break = text.endswith("\u00ad")

        # Удаляем мягкие переносы из текста
        text = text.replace("\u00ad", "")

        if not result:
            result = text
            continue

        if soft_hyphen_break:
            # Части слова соединяются без пробела
            result += text

        elif (
            result.endswith("-")
            and re.match(r"^[а-яё]", text, re.IGNORECASE)
        ):
            # Обработка обычного переноса через дефис
            result = result[:-1] + text

        else:
            result += " " + text

    return result

# 6. Формирование промежуточных записей

result_paragraphs = []

current_parent_number = None
current_parent_type = None


def get_hierarchical_parent(number):

    if not number:
        return None

    parts = number.split(".")

    if len(parts) == 1:
        return None

    return ".".join(parts[:-1])

section_types = {}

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

    # Если номер пункта и его текст уже находятся
    # в одном фрагменте, определяем его как numbered_paragraph
    if element_type == "number_only":

        if (
                len(paragraph_lines) > 1
                and paragraph_lines[1]["line_type"] == "text"
        ):
            element_type = "numbered_paragraph"

    parent_number = None
    parent_type = None

    if element_type in ("heading", "numbered_paragraph"):

        parent_number = get_hierarchical_parent(
            section_number
        )

        if parent_number:
            parent_type = section_types.get(
                parent_number,
                "unknown"
            )

        current_parent_number = section_number
        current_parent_type = element_type

        section_types[section_number] = element_type

    elif element_type in ("text", "list_candidate"):

        parent_number = current_parent_number
        parent_type = current_parent_type

    result_paragraphs.append({

        "paragraph_number": paragraph_number,

        "element_type": element_type,

        "section_number": section_number,

        "parent_number": parent_number,

        "parent_type": parent_type,

        "list_marker": first_line["list_marker"],

        "list_level": None,

        "list_group_id": None,

        "list_parent_paragraph_number": None,

        "page_numbers": list(dict.fromkeys(
            line["page_number"] for line in paragraph_lines
        )),

        "original_text": original_text,

        "normalized_text": normalized_text,

        "lines": paragraph_lines,
        "content_role": "unknown",
    })



# 7. Определение перечислений и вложенности

NESTED_INDENT_TOLERANCE = 8

list_group_counter = 0

i = 0

while i < len(result_paragraphs):

    paragraph = result_paragraphs[i]

    if paragraph["element_type"] != "list_candidate":
        i += 1
        continue

    run_start = i
    run_end = i

    # Поиск последовательности потенциальных элементов списка
    while (
        run_end + 1 < len(result_paragraphs)
        and result_paragraphs[run_end + 1]["element_type"]
        == "list_candidate"
    ):
        run_end += 1

    run = result_paragraphs[run_start:run_end + 1]

    # Определяем количество маркеров каждого типа
    marker_counts = {}

    for item in run:

        marker_type = (
            item["list_marker"]["marker_type"]
        )

        marker_counts[marker_type] = (
            marker_counts.get(marker_type, 0) + 1
        )

    valid_types = {
        marker_type
        for marker_type, count in marker_counts.items()
        if count >= 2
    }

    if not valid_types:

        for item in run:
            item["element_type"] = "text"
            item["list_marker"] = None

        i = run_end + 1
        continue

    list_group_counter += 1

    group_id = f"LIST-{list_group_counter}"

    # Определяем контекст родительского положения
    parent_number = run[0]["parent_number"]

    parent_paragraph = next(
        (
            item for item in result_paragraphs
            if item["section_number"] == parent_number
            and item["element_type"] in (
                "heading",
                "numbered_paragraph"
            )
        ),
        None
    )

    parent_text = ""

    if parent_paragraph:
        parent_text = (
            parent_paragraph["normalized_text"].lower()
        )

    # Проверяем, не является ли последовательность
    # иллюстративным примером или шаблоном
    is_example_context = (
        "например" in parent_text
        or "образец" in parent_text
        or "пример оформления" in parent_text
    )

    has_template_markers = any(
        "_" in item["normalized_text"]
        for item in run
    )

    content_role = (
        "example"
        if is_example_context or has_template_markers
        else "normative_text"
    )

    # Предыдущая буквенная позиция,
    # которая может быть родителем цифровой
    previous_letter_item = None

    for item in run:

        marker_type = (
            item["list_marker"]["marker_type"]
        )

        if marker_type not in valid_types:

            item["element_type"] = "text"
            item["list_marker"] = None

            continue

        item["element_type"] = "list_item"

        item["list_group_id"] = group_id

        item["content_role"] = content_role

        item["list_level"] = 1

        item["list_parent_paragraph_number"] = None

        # Координаты начала позиции
        item_x0 = (
            item["lines"][0]["coordinates"]["x0"]
        )

        if marker_type == "letter":

            previous_letter_item = item

            item["list_level"] = 1

        elif marker_type == "number":

            # Вложенность определяется по дополнительному
            # горизонтальному отступу относительно буквы
            if previous_letter_item is not None:

                letter_x0 = (
                    previous_letter_item["lines"][0]
                    ["coordinates"]["x0"]
                )

                indentation = item_x0 - letter_x0

                if indentation > NESTED_INDENT_TOLERANCE:

                    item["list_level"] = 2

                    item["list_parent_paragraph_number"] = (
                        previous_letter_item[
                            "paragraph_number"
                        ]
                    )

                else:

                    item["list_level"] = 1

                    previous_letter_item = None

            else:

                item["list_level"] = 1

        elif marker_type == "dash":

            item["list_level"] = 1

            previous_letter_item = None

    i = run_end + 1

# 8. Вывод результатов

print("ВОССТАНОВЛЕННЫЕ ФРАГМЕНТЫ")

for paragraph in result_paragraphs:

    print("\n" + "=" * 80)

    print("Тип:", paragraph["element_type"])
    print("Номер:", paragraph["section_number"])
    print("Родитель:", paragraph["parent_number"])

    print("Маркер:", paragraph["list_marker"])
    print("Уровень:", paragraph["list_level"])
    print("Группа:", paragraph["list_group_id"])

    print(
        "Родитель элемента перечисления:",
        paragraph["list_parent_paragraph_number"]
    )

    print("Страницы:", paragraph["page_numbers"])

    print("\nИсходный текст:")
    print(paragraph["original_text"])

    print("\nНормализованный текст:")
    print(paragraph["normalized_text"])

    print("Роль содержимого:", paragraph["content_role"])


# 9. Сохранение JSON

result = {

    "document_id": "STO-13-2016",

    "page_range": [
        START_PAGE,
        END_PAGE
    ],

    "paragraphs": result_paragraphs
}

for paragraph in result_paragraphs:

    if paragraph["element_type"] == "list_item":

        x0 = paragraph["lines"][0]["coordinates"]["x0"]

        print(
            paragraph["list_marker"]["marker"],
            "x0 =", x0,
            "level =", paragraph["list_level"],
            "parent =", paragraph["list_parent_paragraph_number"]
        )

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