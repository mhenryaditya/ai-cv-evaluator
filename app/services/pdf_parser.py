from PyPDF2 import PdfReader
import easyocr
from pdf2image import convert_from_path

def extract_text_from_pdf(path: str) -> str:
    try:
        reader = PdfReader(path)
        text = []
        for page in reader.pages:
            page_text = page.extract_text() or ''
            text.append(page_text)
        combined = '\n'.join(text).strip()
        if combined:
            return combined
        return ocr_pdf(path)
    except Exception:
        return ocr_pdf(path)
    
def ocr_pdf(path: str) -> str:
    try:
        reader = easyocr.Reader(['en', 'id'], gpu=False)
        pages = convert_from_path(path)
        text = []
        
        for page in pages:
            results = reader.readtext(page)
            page_text = ' '.join([result[1] for result in results])
            text.append(page_text)
            
        return '\n'.join(text)
    except Exception:
        return ''