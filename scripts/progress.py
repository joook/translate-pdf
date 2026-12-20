"""State recomputed from inputs. Only signed review decisions survive unchanged inputs."""
from collections import defaultdict,Counter
from book import Path,json
from config import config
from glossary import Glossary
from workspace import digest,read,write
import hashlib


def key(*data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


class State:
    def __init__(self,w,meta):
        self.w=w
        self.meta=meta
        self.total=meta['total_pages']
        self.bookmarks=defaultdict(list)
        for item in read(w.outline,[]):
            self.bookmarks[item['page']].append(item)
        self.terms=Glossary(w)
        self.rules=config(w,'translation')
        self.quality=config(w,'quality')
        self.settings=config(w,'settings')
        self.layout=key(self.settings,{f:digest(Path(f)) for f in self.settings['fonts'].values()})
        self.db=read(w.progress,dict(schema_version=1,pages={},cursor=1))
        self.pages=self.db['pages']
        self.outputs={}
        self.base=key(meta['source_sha256'],self.rules,self.terms.rules,self.quality)

    def signatures(self,n,rows):
        text='\n'.join(r['source'] for r in rows)
        semantic=key(self.base,rows,self.bookmarks[n],self.terms.match(text))
        return semantic,key(semantic,self.layout)

    def refresh(self,n):
        rec=self.pages.setdefault(str(n),{})
        path=self.w.page(n)
        rows=read(path)
        ready=rows is not None and all(r['zh'].strip() for r in rows)
        sem,layout=self.signatures(n,rows or [])
        if sem!=rec.get('semantic_key') or not ready:
            rec.pop('semantic',None)
        if layout!=rec.get('layout_key') or not ready:
            for k in ('render','visual'):
                rec.pop(k,None)
        rec.update(extracted=rows is not None,no_text=rows==[],translated=ready and bool(rows),semantic_key=sem,layout_key=layout)
        info=rec.get('render')
        valid=False
        if info:
            file=self.w.root/info['path']
            if file.resolve().parent not in (self.w.batches,self.w.preview):
                raise ValueError('非法排版记录路径')
            if file not in self.outputs:
                self.outputs[file]=digest(file) if file.is_file() else None
            valid=self.outputs[file]==info['sha256']
        rec['rendered']=valid
        rec['auto_check']=valid
        rec['semantic_review']=rec.get('semantic',{}).get('decision','pending')
        rec['visual_review']=rec.get('visual',{}).get('decision','pending') if valid else 'pending'
        rec['complete']=bool(ready and valid and all(not self.quality['require_'+k] or
            rec[k+'_review']=='passed' for k in ('semantic','visual')))
        return rec

    def save(self,pages):
        for n in pages:
            self.refresh(n)
        counts=Counter()
        for row in self.pages.values():
            for k in ('extracted','no_text','translated','rendered','auto_check','complete'):
                counts[k]+=int(row.get(k,False))
            for k in ('semantic_review','visual_review'):
                counts[k]+=int(row.get(k)=='passed')
        self.db.update(summary=dict(counts),total_pages=self.total)
        write(self.w.progress,self.db)

    def next(self,field='complete'):
        cursor=self.db['cursor']
        for n in [*range(cursor,self.total+1),*range(1,cursor)]:
            if field=='translated' and self.pages.get(str(n),{}).get('no_text'):
                continue
            if not self.pages.get(str(n),{}).get(field):
                return n

    def mark_render(self,pages,path):
        h=digest(path)
        self.outputs[path]=h
        from book import pdf
        with pdf.open(path) as doc:
            pixels=[p.get_pixmap().digest.hex() for p in doc]
        for n in pages:
            rec=self.refresh(n)
            pixel=pixels[n-pages.start]
            if rec.get('render',{}).get('pixel')!=pixel:
                rec.pop('visual',None)
            rec['render']=dict(pixel=pixel,path=path.relative_to(self.w.root).as_posix(),sha256=h,
                               index=n-pages.start)
        self.save(pages)

    def status(self):
        self.save(range(1,self.total+1))
        n=self.next()
        rec=self.pages.get(str(n),{})
        stage=next((k for k in ('extracted','translated','semantic_review','rendered','visual_review')
                    if not (k=='translated' and rec.get('no_text'))
                    and not (k.endswith('_review') and not self.quality['require_'+k.split('_')[0]])
                    and rec.get(k) not in (True,'passed')),None) if n else None
        print(json.dumps(dict(total=self.total,**self.db['summary'],next_incomplete=n,
                   pending_stage=stage,next_translation=self.next('translated'),
                   pending_issues=sum(i['status']=='pending' for i in read(self.w.records,[]))),
                   ensure_ascii=False,indent=2))
