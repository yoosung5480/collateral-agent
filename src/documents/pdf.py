"""공통 PDF 첨부, 이미지 렌더링, 페이지 분할 함수."""

import base64
from io import BytesIO
from pathlib import Path
from typing import Any

import pymupdf
from langchain_core.messages import HumanMessage
from PIL import Image, ImageDraw
from pypdf import PdfReader, PdfWriter

from src import config

from .json_model import PathInput


def encode_pdf(path: PathInput) -> str:
    return base64.b64encode(Path(path).read_bytes()).decode("utf-8")


def build_pdf_message(path: PathInput, instruction: str, *, detail: str = "high") -> HumanMessage:
    path = Path(path)
    return HumanMessage(
        content=[
            {"type": "text", "text": instruction},
            {
                "type": "file",
                "base64": encode_pdf(path),
                "filename": path.name,
                "mime_type": "application/pdf",
                "detail": detail,
            },
        ]
    )


def render_pdf_page_images(path: PathInput, *, zoom: float = config.PDF_PAGE_ZOOM) -> list[str]:
    with pymupdf.open(str(path)) as document:
        images: list[str] = []
        matrix = pymupdf.Matrix(zoom, zoom)
        for page in document:
            pixmap = page.get_pixmap(matrix=matrix, alpha=False)
            images.append(base64.b64encode(pixmap.tobytes("png")).decode("utf-8"))
    return images


def build_pdf_with_page_images_message(path: PathInput, instruction: str) -> HumanMessage:
    path = Path(path)
    content: list[dict[str, Any]] = [
        {"type": "text", "text": instruction},
        {
            "type": "file",
            "base64": encode_pdf(path),
            "filename": path.name,
            "mime_type": "application/pdf",
            "detail": "high",
        },
    ]
    for index, image_base64 in enumerate(render_pdf_page_images(path), start=1):
        content.append({"type": "text", "text": f"{path.name} page {index}"})
        content.append(
            {
                "type": "image_url",
                "image_url": {
                    "url": f"data:image/png;base64,{image_base64}",
                    "detail": "high",
                },
            }
        )
    return HumanMessage(content=content)


def render_numbered_contact_sheets(
    path: PathInput,
    *,
    start_page: int = 1,
    end_page: int | None = None,
    pages_per_sheet: int = config.CONTACT_SHEET_PAGES,
    zoom: float = config.CONTACT_SHEET_ZOOM,
) -> list[str]:
    with pymupdf.open(str(path)) as document:
        last_page = min(end_page or len(document), len(document))
        rendered: list[tuple[int, Image.Image]] = []
        matrix = pymupdf.Matrix(zoom, zoom)
        for page_no in range(start_page, last_page + 1):
            page = document[page_no - 1]
            pixmap = page.get_pixmap(matrix=matrix, alpha=False)
            image = Image.frombytes("RGB", [pixmap.width, pixmap.height], pixmap.samples)
            rendered.append((page_no, image))

    sheets: list[str] = []
    for offset in range(0, len(rendered), pages_per_sheet):
        chunk = rendered[offset : offset + pages_per_sheet]
        max_width = max(image.width for _, image in chunk)
        max_height = max(image.height for _, image in chunk)
        label_height = 36
        sheet = Image.new("RGB", (max_width * 2, (max_height + label_height) * 2), "white")
        draw = ImageDraw.Draw(sheet)
        for index, (page_no, image) in enumerate(chunk):
            x = (index % 2) * max_width
            y = (index // 2) * (max_height + label_height)
            draw.text((x + 10, y + 8), f"PDF PAGE {page_no}", fill=(220, 0, 0))
            sheet.paste(image, (x, y + label_height))

        buffer = BytesIO()
        sheet.save(buffer, format="PNG")
        sheets.append(base64.b64encode(buffer.getvalue()).decode("utf-8"))
    return sheets


def build_contact_sheet_message(
    path: PathInput,
    instruction: str,
    sheet_instruction: str,
    *,
    end_page: int | None = None,
) -> HumanMessage:
    path = Path(path)
    content: list[dict[str, Any]] = [
        {"type": "text", "text": instruction},
        {
            "type": "file",
            "base64": encode_pdf(path),
            "filename": path.name,
            "mime_type": "application/pdf",
            "detail": "high",
        },
        {"type": "text", "text": sheet_instruction},
    ]
    for sheet_index, image_base64 in enumerate(
        render_numbered_contact_sheets(path, end_page=end_page), start=1
    ):
        content.append({"type": "text", "text": f"contact sheet {sheet_index}"})
        content.append(
            {
                "type": "image_url",
                "image_url": {
                    "url": f"data:image/png;base64,{image_base64}",
                    "detail": "high",
                },
            }
        )
    return HumanMessage(content=content)


def write_page_range(reader: PdfReader, start_page: int, end_page: int, output_path: PathInput) -> Path:
    writer = PdfWriter()
    for page in range(start_page, end_page + 1):
        writer.add_page(reader.pages[page - 1])

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("wb") as file:
        writer.write(file)
    return output_path
