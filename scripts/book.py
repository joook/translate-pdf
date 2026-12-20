from pathlib import Path
import sys,json,re
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '.deps'))
import pymupdf as pdf

def blocks(page):
    return page.get_text('dict',flags=pdf.TEXTFLAGS_DICT & ~pdf.TEXT_PRESERVE_IMAGES)['blocks']

def original(b):
    return '\n'.join(''.join(s['text'] for s in l['spans']) for l in b['lines']).strip()

