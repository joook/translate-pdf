import csv
import io
from workspace import ROOT, write, guard
from config import config
from book import Path, re


def tables(w):
    for name in config(w,'translation')['public_glossaries']:
        if not name or Path(name).name!=name or not name.endswith('.csv'):
            raise ValueError('术语库须为 resources/glossaries 下的文件名')
        file=ROOT/'resources/glossaries'/name
        guard(file)
        with file.open(encoding='utf-8-sig') as f:
            for row in csv.reader(f):
                if len(row)>=2 and row[0] not in ('source','英文'):
                    yield dict(source=row[0],target=row[1])
    for file in (w.terms,w.abbreviations):
        with file.open(encoding='utf-8-sig') as f:
            yield from csv.DictReader(f)


class Glossary:
    def __init__(self,w):
        self.rules=w.conventions.read_text('utf-8-sig') if w.conventions.exists() else ''
        self.entries={}
        for row in tables(w):
            key=row['source'].strip().casefold()
            if key:
                self.entries[key]=row
        self.pattern=re.compile(r'(?<!\w)(?=('+'|'.join(re.escape(k) for k in
            sorted(self.entries,key=len,reverse=True))+r')(?:es|s)?(?!\w))') if self.entries else None

    def match(self,text):
        if not self.pattern:
            return []
        text=' '.join(text.replace('-\n','').split()).casefold()
        return [self.entries[k] for k in dict.fromkeys(self.pattern.findall(text))]


def merge_terms(w,terms,commit=True):
    if not terms:
        return
    for path in (w.terms,w.abbreviations):
        with path.open(encoding='utf-8-sig') as f:
            reader=csv.DictReader(f)
            fields=reader.fieldnames
            existing=list(reader)
        for row in terms:
            if bool(row.get('full_name'))!=(path==w.abbreviations):
                continue
            key=row['source'].strip().casefold()
            if not key or not row['target'].strip() or set(row)-set(fields):
                raise ValueError('术语字段无效')
            matches=[x for x in existing if x['source'].strip().casefold()==key]
            if any(x['target']!=row['target'] for x in matches):
                raise ValueError('术语冲突：'+row['source'])
            if not matches:
                existing.append(row)
        if commit:
            buf=io.StringIO()
            writer=csv.DictWriter(buf,fields,lineterminator='\n')
            writer.writeheader()
            writer.writerows(existing)
            write(path,buf.getvalue())
