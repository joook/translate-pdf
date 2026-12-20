import logging
import math
import tempfile
from book import Path, pdf, json, re, blocks, original
from check_navigation import verify
from config import config


def wrap(text, font, size, width):
    lines = []
    for para in text.split('\n'):
        row = ''
        for token in re.findall(r'[（《“]?(?:图 \d+(?:\.\d+)+|\d+(?:\.\d+)+ 节|第 \d+ 章|[a-zA-Z0-9]+(?:[./_-][a-zA-Z0-9]+)*|.)[，。！？）》”、：；]*', para):
            if font.text_length(token, fontsize=size) > width:
                return []
            if font.text_length(row+token, fontsize=size) > width:
                lines.append(row.rstrip())
                row = ''
            row = (row + token).lstrip(' ')
        lines.append(row.rstrip())
    return lines


def plan(b, text, cfg, fonts):
    x,y,r,z = b['bbox']
    span = b['lines'][0]['spans'][0]
    name = ('heading' if span['size'] >= cfg['heading_size'] or 'Bold' in span['font']
            else 'caption' if re.match(r'^(图|表)\s*\d', text) else 'body')
    font = fonts[name]
    missing = {c for c in text if not c.isspace() and not font.has_glyph(ord(c))}
    if missing:
        raise ValueError(f'字体缺字 {missing}')
    body = name=='body' and len(b['lines'])>=2
    indent = span['origin'][0]-x if body else 0
    if 8<indent<28:
        text='　　'+text
    scale = cfg.get('body_scale',1) if body else 1
    for k in range(round(span['size']*scale*10), math.ceil(cfg['min_font_size']*10)-1, -1):
        size = k/10
        rows = wrap(text, font, size, r-x)
        step = cfg['line_spacing']*size
        height = (len(rows)-1)*step + size
        if rows and height <= z-y+.01:
            if body and len(rows)>1:
                step=min(size*1.43,(z-y-size)/(len(rows)-1))
                height=step*(len(rows)-1)+size
            top = y + (z-y-height)/2 + size*.87
            if y<40 and re.search(r'\s\d+$',text) and len(rows)==1:
                x=r-font.text_length(rows[0],fontsize=size)
            return [(name, (x, top+i*step), row, size) for i,row in enumerate(rows)]
    raise ValueError('原文本框容纳不下译文，请缩短译文或调整字号设置')


def translate_page(src, dst, path, cfg, fonts):
    rows = json.loads(path.read_text('utf-8-sig'))
    bs = blocks(src)
    if len(rows) != len(bs):
        raise ValueError(f'{path.name} 文本块数不匹配')
    jobs = []
    colors = {}
    for i,(row,b) in enumerate(zip(rows,bs)):
        label = f'{path.name} 块 {i}'
        if row['source'] != original(b) or row['id'] != i:
            raise ValueError(label+' 原文或顺序不匹配')
        text = row['zh'].strip()
        if not text:
            raise ValueError(label+' 尚未翻译，保留原样请填 =')
        if text == '=':
            continue
        lines=b['lines']
        first=original(dict(lines=lines[:1]))
        if first.isdecimal() and text.startswith(first+'\n') and len(lines)>1:
            lines=lines[1:]
            b=dict(b,lines=lines,bbox=(b['bbox'][0],lines[0]['bbox'][1],*b['bbox'][2:]))
            text=text.split('\n',1)[1]
        cap=re.match(r'^(图 \d+(?:\.\d+)+)　',text)
        if cap:
            colors[cap[1]]=pdf.sRGB_to_pdf(b['lines'][0]['spans'][0]['color'])
        try:
            rgb=pdf.sRGB_to_pdf(b['lines'][0]['spans'][0]['color'])
            jobs.extend((*job,rgb if not cap and max(rgb)-min(rgb)>.08 else (0,0,0))
                        for job in plan(b,text,cfg,fonts))
        except ValueError as e:
            raise ValueError(f'{label} {e}') from e
        for line in b['lines']:
            x,y,r,z = line['bbox']
            mid = (y+z)/2
            dst.add_redact_annot((x,mid-.4,r,mid+.4),fill=False)
    if jobs:
        dst.apply_redactions(images=0, graphics=0)
        for name,pos,row,size,color in jobs:
            dst.insert_font(fontname=name,fontfile=cfg['fonts'][name])
            prefix=row.split('　')[0]
            if prefix in colors:
                dst.insert_text(pos,prefix,fontname=name,fontsize=size,color=colors[prefix])
                pos=(pos[0]+fonts[name].text_length(prefix,fontsize=size),pos[1])
                row=row[len(prefix):]
            if row:
                dst.insert_text(pos,row,fontname=name,fontsize=size,color=color)
    return [row['source'] if row['zh'].strip()=='=' else row['zh'] for row in rows]


def navigation(src, out, pages, drafts):
    offset = pages.start-1
    labels = json.loads((drafts/'outline.json').read_text('utf-8-sig'))
    toc, parents = [], {}
    for (lvl,title,page,info),label in zip(src.get_toc(False),labels,strict=True):
        if (title,page) != (label['source'],label['page']):
            raise ValueError('书签与原书不符')
        parents = {k:v for k,v in parents.items() if k<lvl}
        parents[lvl] = page in pages
        if page in pages:
            point = info.get('to')
            y = point.y if isinstance(point,pdf.Point) and math.isfinite(point.y) else 0
            translated=label['zh'].strip()
            if translated:
                hits=out[page-pages.start].search_for(translated)
                if hits:
                    y=max(0,hits[0].y0-12)
            toc.append([sum(parents.values()),translated or title,page-offset,y])
    out.set_toc(toc)
    if len(pages)==len(src):
        out.set_page_labels(src.get_page_labels())
    for n in pages:
        dst = out[n-pages.start]
        used = {}
        source=src[n-1]
        raw=source.get_links()
        tp=source.get_textpage()
        refs=[source.get_textbox(a['from']+(0,1,0,-1),textpage=tp).strip(' .,;:') for a in raw]
        for idx,a in enumerate(raw):
            if a.get('uri'):
                action = dict(kind=pdf.LINK_URI, uri=a['uri'])
            elif not a.get('file') and a.get('page',-1)+1 in pages:
                pt = a.get('to')
                y = pt.y if isinstance(pt,pdf.Point) else 0
                if a.get('nameddest') and y:
                    y = src[a['page']].rect.height-y
                action = dict(kind=pdf.LINK_GOTO, page=a['page']-offset,
                              to=pdf.Point(0,max(0,y)))
            else:
                continue
            box=a['from']
            ref=refs[idx]
            if idx+1<len(raw) and ref.endswith(('-', '‐')) and a.get('page')==raw[idx+1].get('page'):
                joined=ref[:-1]+refs[idx+1]
                if re.fullmatch(r'(Figure|Section|Chapter) (\d+(?:\.\d+)*)',joined):
                    refs[idx+1]=joined
                    continue
            match=re.fullmatch(r'(Figure|Section|Chapter) (\d+(?:\.\d+)*)',ref)
            if match:
                unit,number=match.groups()
                label={'Figure':f'图 {number}','Section':f'{number} 节','Chapter':f'第 {number} 章'}[unit]
                if action['kind']==pdf.LINK_GOTO:
                    dest=out[action['page']]
                    for b in blocks(dest):
                        t=original(b)
                        if ((unit=='Figure' and t.startswith(label+'　')) or
                                (unit=='Section' and t.startswith(number+' '))):
                            action['to']=pdf.Point(0,max(0,b['bbox'][1]-12))
                            break
                hits=dst.search_for(label)
                index=used.get(label,0)
                if index<len(hits):
                    box=hits[index]
                    used[label]=index+1
            dst.insert_link({'from':box, **action})


def validate(src, path, pages, expected=None, previews=None):
    norm = lambda s: re.sub(r'\s','',s)
    with pdf.open(path) as out:
        if len(out)!=len(pages):
            raise ValueError('页数不符')
        verify(src,out,pages.start)
        for n,p in zip(pages,out):
            before = src[n-1]
            if before.rect != p.rect:
                raise ValueError(f'第 {n} 页尺寸变化')
            for a,b in zip(before.get_image_info(hashes=True),p.get_image_info(hashes=True),strict=True):
                if a['digest']!=b['digest'] or any(abs(x-y)>.01 for x,y in zip(a['bbox'],b['bbox'])):
                    raise ValueError(f'第 {n} 页插图变化')
            text = norm(p.get_text())
            if expected and any(norm(t) not in text for t in expected[n]):
                raise ValueError(f'第 {n} 页译文缺失或原样保留块受影响')
            if previews:
                p.get_pixmap().save(str(previews/f'{n:04}.png'))


def render(w,src,pages,path):
    cfg=config(w,'settings')
    fonts = {k:pdf.Font(fontfile=v) for k,v in cfg['fonts'].items()}
    expected = {}
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        candidate = Path(folder)/'candidate.pdf'
        with pdf.open() as out:
            out.insert_pdf(src,from_page=pages.start-1,to_page=pages.stop-2,links=False)
            for n,p in zip(pages,out):
                expected[n] = translate_page(src[n-1],p,w.page(n),cfg,fonts)
            navigation(src,out,pages,w.drafts)
            out.subset_fonts()
            out.save(candidate,garbage=4,deflate=True)
        validate(src,candidate,pages,expected,w.translated if cfg['preview'] else None)
        candidate.replace(path)
    logging.info('已生成 %s',path)


