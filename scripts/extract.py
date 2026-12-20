from book import blocks, original, re
from workspace import write
from config import config


def rows(page):
    return [dict(id=i,bbox=b['bbox'],source=original(b),zh='') for i,b in enumerate(blocks(page))]


def extract(w,src,pages):
    if not w.outline.exists():
        write(w.outline,[dict(source=t,page=p,zh='') for _,t,p in src.get_toc()])
    new=0
    for n in pages:
        if not w.page(n).exists():
            write(w.page(n),rows(src[n-1]))
            new+=1
    print('新增译稿',new,'已保留',len(pages)-new)


def analyze(w,src):
    limit=config(w,'quality')['complex_blocks']
    data=dict(pages=len(src),bookmarks=len(src.get_toc()),links=0,images=0,
              sizes={},fonts={},text_pages=0,blank_candidates=[],ocr_candidates=[],complex_pages=[])
    for n,p in enumerate(src,1):
        bs=blocks(p)
        images=len(p.get_image_info())
        data['images']+=images
        data['links']+=len(p.get_links())
        size=f'{p.rect.width:.1f} × {p.rect.height:.1f}'
        data['sizes'][size]=data['sizes'].get(size,0)+1
        if not bs:
            key='ocr_candidates' if images or p.get_drawings() else 'blank_candidates'
            data[key].append(n)
        else:
            data['text_pages']+=1
        if len(bs)>=limit or images>=5 or p.rotation:
            data['complex_pages'].append(n)
        for b in bs:
            for line in b['lines']:
                for span in line['spans']:
                    f=span['font']
                    data['fonts'][f]=data['fonts'].get(f,0)+len(span['text'])
    write(w.reports/'source-analysis.json',data)
    print({k:len(v) if isinstance(v,(list,dict)) else v for k,v in data.items()})
