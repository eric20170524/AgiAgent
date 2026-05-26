import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import List

from loguru import logger


class OCRProcessor:
    """Extract readable document text and reject encoded PDF garbage."""

    def __init__(self):
        self.tessdata_dir = Path.home() / ".nanobot" / "bencao" / "tessdata"

    def quality_score(self, text: str) -> float:
        if not text:
            return 0.0
        stripped = text.strip()
        if not stripped:
            return 0.0

        length = max(len(stripped), 1)
        cjk_count = len(re.findall(r"[\u4e00-\u9fff]", stripped))
        ascii_word_count = len(re.findall(r"[A-Za-z]{3,}", stripped))
        garbage_count = (
            len(re.findall(r"/G[0-9A-F]{2,}", stripped))
            + len(re.findall(r"\(cid:\d+\)", stripped))
            + stripped.count("\ufffd")
        )
        control_count = sum(1 for ch in stripped if ord(ch) < 32 and ch not in "\n\r\t")

        signal = (cjk_count * 1.5 + ascii_word_count) / length
        garbage = (garbage_count * 8 + control_count * 3) / length
        return max(0.0, min(1.0, signal - garbage))

    def is_readable(self, text: str, min_score: float = 0.08) -> bool:
        return self.quality_score(text) >= min_score

    def extract_text(self, file_path: str) -> str:
        ext = Path(file_path).suffix.lower()
        if ext == ".pdf":
            return self.extract_pdf_text(file_path)
        return self.extract_plain_text(file_path)

    def extract_plain_text(self, file_path: str) -> str:
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()

    def extract_pdf_text(self, file_path: str) -> str:
        candidates = [
            self._extract_pdfium_text(file_path),
            self._extract_pdfplumber_text(file_path),
            self._extract_pypdf_text(file_path),
        ]
        best_text = max(candidates, key=self.quality_score, default="")
        best_score = self.quality_score(best_text)
        if self.is_readable(best_text):
            logger.info(f"PDF text extraction accepted for {file_path} (quality={best_score:.3f})")
            return best_text

        logger.warning(f"PDF text extraction quality too low for {file_path} (quality={best_score:.3f}); trying OCR")
        ocr_text = self._ocr_pdf_with_tesseract(file_path)
        ocr_score = self.quality_score(ocr_text)
        if self.is_readable(ocr_text):
            logger.info(f"OCR extraction accepted for {file_path} (quality={ocr_score:.3f})")
            return ocr_text

        raise RuntimeError(
            "PDF 文本解析结果疑似乱码，且 OCR 未能提取到有效中文。"
            "请确认已安装 tesseract，并提供中文语言包 chi_sim.traineddata。"
        )

    def _extract_pdfium_text(self, file_path: str) -> str:
        try:
            import pypdfium2 as pdfium

            doc = pdfium.PdfDocument(file_path)
            texts: List[str] = []
            for page in doc:
                text_page = page.get_textpage()
                texts.append(text_page.get_text_range() or "")
            return "\n".join(texts)
        except Exception as e:
            logger.debug(f"pypdfium2 text extraction failed for {file_path}: {e}")
            return ""

    def _extract_pdfplumber_text(self, file_path: str) -> str:
        try:
            import pdfplumber

            with pdfplumber.open(file_path) as pdf:
                return "\n".join(page.extract_text() or "" for page in pdf.pages)
        except Exception as e:
            logger.debug(f"pdfplumber text extraction failed for {file_path}: {e}")
            return ""

    def _extract_pypdf_text(self, file_path: str) -> str:
        try:
            from pypdf import PdfReader

            reader = PdfReader(file_path)
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        except Exception as e:
            logger.debug(f"pypdf text extraction failed for {file_path}: {e}")
            return ""

    def _available_tesseract_languages(self) -> set[str]:
        cmd = shutil.which("tesseract")
        if not cmd:
            return set()

        languages: set[str] = set()
        try:
            result = subprocess.run([cmd, "--list-langs"], capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                languages.update(line.strip() for line in result.stdout.splitlines()[1:] if line.strip())
        except Exception:
            pass

        if self.tessdata_dir.exists():
            languages.update(path.stem for path in self.tessdata_dir.glob("*.traineddata"))
        return languages

    def _tesseract_language_args(self) -> list[str]:
        languages = self._available_tesseract_languages()
        if "chi_sim" in languages:
            lang = "chi_sim+eng" if "eng" in languages and (self.tessdata_dir / "eng.traineddata").exists() else "chi_sim"
            args = ["-l", lang]
            if self.tessdata_dir.exists() and (self.tessdata_dir / "chi_sim.traineddata").exists():
                args.extend(["--tessdata-dir", str(self.tessdata_dir)])
            return args
        if "eng" in languages:
            return ["-l", "eng"]
        return []

    def _ocr_pdf_with_tesseract(self, file_path: str, max_pages: int = 80) -> str:
        cmd = shutil.which("tesseract")
        if not cmd:
            raise RuntimeError("tesseract command not found")

        try:
            import pypdfium2 as pdfium
        except Exception as e:
            raise RuntimeError(f"pypdfium2 is required for PDF OCR rendering: {e}") from e

        lang_args = self._tesseract_language_args()
        if not lang_args:
            raise RuntimeError("No tesseract OCR languages are available")

        doc = pdfium.PdfDocument(file_path)
        page_count = min(len(doc), max_pages)
        texts: List[str] = []
        with tempfile.TemporaryDirectory() as tmpdir:
            for page_index in range(page_count):
                page = doc[page_index]
                image = page.render(scale=2.5).to_pil().convert("RGB")
                image_path = os.path.join(tmpdir, f"page_{page_index + 1:04d}.png")
                image.save(image_path)
                result = subprocess.run(
                    [cmd, image_path, "stdout", *lang_args, "--psm", "6"],
                    capture_output=True,
                    text=True,
                    timeout=90,
                )
                if result.returncode != 0:
                    logger.warning(f"tesseract failed on page {page_index + 1}: {result.stderr.strip()[:300]}")
                    continue
                page_text = result.stdout.strip()
                if page_text:
                    texts.append(page_text)
        return "\n\n".join(texts)


ocr_processor = OCRProcessor()
