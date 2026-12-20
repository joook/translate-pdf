"""Typeset bilingual index from print-page, indent, English, Chinese, references."""
from workspace import Workspace
from config import config
from book import pdf, re
import argparse
import csv
from functools import lru_cache
from collections import defaultdict


en=pdf.Font('tiro')
letter=pdf.Font('tibo')
@lru_cache(None)
def width(font,s):
    return font.text_length(s,fontsize=1)

def layout(items,size):
    lines=[]
    starts=[]
    for h,t,v,refs in items:
        if not lines or lines[-1][0][1]!=letter:starts.append(len(lines))
        if len(t)==1 and t==v:
            lines.append([(0,letter,t,0,1.45)])
            continue
        x=h*8
        line=[]
        parts=[(cn,v+'  ')] if v!='=' else []
        parts.append((en,t))
        for font,s in parts:
            tokens=re.findall(r'[（(]?(?:[a-zA-Z0-9.-]+[),:]*|.)[，。、：）]?',s)
            for j,token in enumerate(tokens):
                w=width(font,token)*size
                extra=0
                if font==en and j==len(tokens)-1 and refs:
                    extra=(.48+width(en,refs.split(', ')[0]))*size
                if x+w+extra>173 and line:
                    lines.append(line)
                    line=[]
                    x=h*8+6
                if not line and token.isspace():continue
                if line and line[-1][1]==font:
                    a,f,b,_,_=line.pop()
                    line.append((a,f,b+token,0,1))
                else:line.append((x,font,token,0,1))
                x+=w
        for k,ref in enumerate(refs.split(', ') if refs else []):
            x+=size*.48
            if x+width(en,ref)*size>173:
                lines.append(line)
                line=[]
                x=h*8+6
            elif k:
                line.append((x-size*.45,en,',',0,1))
            for s in re.split('(-)',ref):
                line.append((x,en,s,int(s) if s.isdigit() else 0,1))
                x+=width(en,s)*size
        lines.append(line)
    return lines,starts

def render(wk):
    global cn,bold
    fonts=config(wk,'settings')['fonts']
    cn=pdf.Font(fontfile=fonts['body'])
    bold=pdf.Font(fontfile=fonts['heading'])
    data=defaultdict(list)
    for n,h,t,v,r in csv.reader(wk.index.read_text('utf-8-sig').splitlines(),delimiter='\t'):
        data[int(n)].append((int(h),t,v,r))
    if not data or sorted(data)!=list(range(min(data), max(data)+1)):
        raise ValueError('请使用连续的索引页码')
    out=pdf.open()
    links=[]
    previous=None
    for n,items in sorted(data.items()):
        top=208 if n==min(data) else 52
        height=597-top
        # Keep the short final page at the preceding page's type size and leading.
        match=previous if n==max(data) else None
        for s in range(match[0] if match else 88,49,-1):
            size=s/10
            lines,starts=layout(items,size)
            mid=min(starts,key=lambda k:abs(k-len(lines)/2))
            cols=[lines[:mid],lines[mid:]]
            step=min(match[1] if match else 11.2,height/max(sum(l[0][4] for l in c) for c in cols))
            if step>=1.19*size:break
        previous=(s,step)
        print(n,size,round(step,2),len(lines))
        p=out.new_page(width=504,height=661.5)
        w=pdf.TextWriter(p.rect)
        if n==min(data):
            p.draw_line((72,72),(432,72),width=.65)
            w.append((392,96),'索引',font=bold,fontsize=20)
        for i,col in enumerate(cols):
            y=top
            for line in col:
                y+=step*line[0][4]
                for x,font,word,page,scale in line:
                    xx=72+i*187+x
                    assert xx+width(font,word)*size*scale<433,(word,xx)
                    w.append((xx,y),word,font=font,fontsize=size*scale)
                    if page:links.append((n,pdf.Rect(xx,y-size*.87,xx+width(font,word)*size,y+size*.2),page))
        p.draw_line((72,607.375),(432,607.375),width=.7)
        label=str(n) if n==min(data) else f'索引  |  {n}' if n%2 else f'{n}  |  索引'
        w.append((432-width(bold,label)*7 if n%2 else 72,619),label,font=bold,fontsize=7)
        w.write_text(p)
    out.subset_fonts()
    out.save(wk.preview/'index.pdf',garbage=4,deflate=True)
    return min(data),links

if __name__=='__main__':
    parser=argparse.ArgumentParser(description='双栏中英索引，固定 504 × 661.5 pt 版式')
    parser.add_argument('name')
    parser.add_argument('--append',action='store_true')
    parser.add_argument('--offset',type=int,default=0,help='正文之前的物理页数')
    args=parser.parse_args()
    wk=Workspace(args.name)
    first,links=render(wk)
    if args.append:
        doc=pdf.open(wk.current)
        if len(doc)!=first-1+args.offset:
            raise ValueError('索引起始页无法接在正文后，请核对页码和偏移量')
        toc=doc.get_toc(False)
        doc.insert_pdf(pdf.open(wk.preview/'index.pdf'))
        doc.set_toc(toc+[[1,'索引',first+args.offset]])
        for n,r,target in links:
            if not 1<=target+args.offset<=len(doc):
                raise ValueError(f'非法目标页 {target}')
            doc[n-1+args.offset].insert_link({'kind':pdf.LINK_GOTO,'page':target-1+args.offset,
                                            'to':pdf.Point(0,0),'from':r})
        doc.save(wk.preview/'with-index.pdf',garbage=3,deflate=True)
