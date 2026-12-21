import fitz
import re
import json

PDF_PATH = "data/STO-13-2016_Studencheskie_raboty_oformlenie_versia2.pdf"
PAGE_NUMBER = 13

doc = fitz.open(PDF_PATH)
page = doc[PAGE_NUMBER - 1]

data = page.get_text("dict")
lines = []

for block in data["blocks"]:
    if block.get("type") != 0:
        continue

    for line in block["lines"]:
        text = "".join(span["text"] for span in line["spans"]).strip()

        if not text:
            continue

        x0, y0, x1, y1 = line["bbox"]

        lines.append({
            "text": text,
            "x0": round(x0, 2),
            "y0": round(y0, 2),
            "x1": round(x1, 2),
            "y1": round(y1, 2),
            "font_size": round(
                sum(span["size"] for span in line["spans"]) / len(line["spans"]),
                2
            )
        })

lines.sort(key=lambda item: (item["y0"], item["x0"]))

# Исключение верхнего и нижнего колонтитулов
HEADER_BOTTOM = 95
FOOTER_TOP = 790

lines = [
    line for line in lines
    if HEADER_BOTTOM < line["y0"] < FOOTER_TOP
]


def join_lines(paragraph_lines):
    result = ""

    for line in paragraph_lines:
        text = line["text"].strip()

        if not result:
            result = text
        elif result.endswith("-"):
            result = result[:-1] + text
        else:
            result += " " + text

    return result




paragraphs = []

for line in lines:
    if not paragraphs:
        paragraphs.append([line])
        continue

    previous = paragraphs[-1][-1]

    previous_height = previous["y1"] - previous["y0"]
    current_gap = line["y0"] - previous["y1"]

    starts_new_item = bool(
        re.match(r"^\s*\d+(?:\.\d+)+\s+", line["text"])
    )

    same_paragraph = (
        current_gap <= max(previous_height * 1.5, 6)
        and not starts_new_item
    )

    if same_paragraph:
        paragraphs[-1].append(line)
    else:
        paragraphs.append([line])


result = []

for number, paragraph_lines in enumerate(paragraphs, start=1):
    result.append({
        "paragraph_number": number,
        "original_text": join_lines(paragraph_lines),
        "coordinates": {
            "x0": min(line["x0"] for line in paragraph_lines),
            "y0": min(line["y0"] for line in paragraph_lines),
            "x1": max(line["x1"] for line in paragraph_lines),
            "y1": max(line["y1"] for line in paragraph_lines)
        }
    })


print("СФОРМИРОВАННЫЕ АБЗАЦЫ")

for paragraph in result:
    print(f"\nАбзац {paragraph['paragraph_number']}:")
    print(paragraph["original_text"])


with open("paragraphs_page_13.json", "w", encoding="utf-8") as file:
    json.dump(result, file, ensure_ascii=False, indent=4)

doc.close()