from collections import Counter
from book import re,pdf,original,blocks
from workspace import read,write


def compare(s,t,terms,n):
    tests={
        'numbers':r'\d+(?:[.,]\d+)*%?',
        'units':r'(?<![/A-Za-z’\x27])(?:[kKMGTmunµ]?(?:[bB](?:ps|/s)|Hz|s))(?![A-Za-z])',
        'urls':r'https?://[A-Za-z0-9._/?=#%-]+',
        'references':r'(?:Figure|Table|Chapter|Section|图|表|第)\s*(\d+(?:\.\d+)*)|(\d+(?:\.\d+)+)\s*节'}
    for name,pattern in tests.items():
        def values(text):
            return Counter(((m[1] or m[2]) if name=='references' else m[0].replace(',','').rstrip('.'))
                           for m in re.finditer(pattern,text))
        a,b=values(re.sub(r'(?<=[a-z])[-‐]\s+(?=[a-z])','',s)),values(t)
        if a!=b:
            yield name,dict(missing=list((a-b).elements()),added=list((b-a).elements()))
    if s.strip()==t.strip() and len(t)>15:
        yield 'unchanged',t[:60]
    for term in terms.match(s):
        word=term['source']
        if term['target'] not in t and word not in t:
            yield 'terms',f"{word} → {term['target']}"


def scan(state,pages):
    warnings=[]
    for n in pages:
        rows=read(state.w.page(n),[])
        translated=' '.join(row['zh'] for row in rows).casefold()
        for term in state.terms.entries.values():
            if str(term.get('first_page'))==str(n) and term['source'].casefold() not in translated:
                warnings.append(dict(page=n,check='terms',detail='检查首次英文标注 '+term['source']))
        for row in rows:
            zh=row['zh'].strip()
            if zh and zh!='=':
                for name,detail in compare(row['source'],zh,state.terms,n):
                    if name in state.quality['checks']:
                        warnings.append(dict(page=n,block=row['id'],check=name,detail=detail))
    write(state.w.reports/f'auto-text-{pages.start}-{pages.stop-1}.json',warnings)
    return warnings


def layout_report(state,path,pages):
    warnings=[]
    with pdf.open(path) as doc:
        previous=None
        for n,p in zip(pages,doc,strict=True):
            sizes=Counter()
            for b in blocks(p):
                for line in b['lines']:
                    for span in line['spans']:
                        sizes[round(span['size'],1)]+=len(span['text'])
                        x,y,r,z=span['bbox']
                        if x < -1 or y < -1 or r>p.rect.width+1 or z>p.rect.height+1:
                            warnings.append(dict(page=n,check='bounds',text=span['text'][:36]))
            if sizes:
                common=sizes.most_common(1)[0][0]
                if previous and abs(common-previous)>state.quality['font_delta'] and 'font_size' in state.quality['checks']:
                    warnings.append(dict(page=n,check='font_size',sizes=[previous,common]))
                previous=common
    write(state.w.reports/f'auto-layout-{pages.start}-{pages.stop-1}.json',warnings)
    return warnings


def preview(state,src,pages):
    for n in pages:
        rec=state.refresh(n)
        if not rec['rendered']:
            raise ValueError(f'第 {n} 页需先排版')
        info=rec['render']
        src[n-1].get_pixmap().save(str(state.w.original/f'{n:04}.png'))
        with pdf.open(state.w.root/info['path']) as doc:
            doc[info['index']].get_pixmap().save(str(state.w.translated/f'{n:04}.png'))
