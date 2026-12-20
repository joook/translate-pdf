from workspace import read,write
from book import pdf
from config import config
from render import wrap


def candidates(w,items,total):
    data=read(w.records,[])
    for item in items:
        if not 1<=item['pdf_page']<=total or not all(item.get(k) for k in ('source','description','category')):
            raise ValueError('疑点需要有效物理页码、原文、描述与类别')
        if not any(r['pdf_page']==item['pdf_page'] and r['description']==item['description'] for r in data):
            data.append(dict(item,id=max((r['id'] for r in data),default=0)+1,status='pending',
                             include_in_report=False))
    return data


def export_notes(w,path):
    selected=[r for r in read(w.records,[]) if r.get('include_in_report')]
    if not selected:
        print('没有经确认且选择收录的条目')
        return
    if any(r.get('status')!='verified' or not r.get('analysis') or not r.get('evidence') for r in selected):
        raise ValueError('收录条目需要 verified 状态、分析与依据')
    font=pdf.Font(fontfile=config(w,'settings')['fonts']['body'])
    doc=pdf.open()
    title='原书疑点与核算说明'
    toc=[[1,title,1]]
    p=doc.new_page()
    y=65
    for i,row in enumerate([None]+selected):
        if row:
            heading=f"{i}. {row['category']}　PDF 第 {row['pdf_page']} 页"
            if row.get('printed_page'):
                heading+=f"　印刷页 {row['printed_page']}"
            parts=[(heading,14),(row['description'],11),(row['analysis'],11),('依据　'+row['evidence'],10)]
        else:
            parts=[(title,18),('以下为翻译过程中整理的核对结果，未经原书作者或出版社确认，仅供对照。',11)]
        for j,(text,size) in enumerate(parts):
            lines=wrap(text,font,size,465)
            if not lines or any(not font.has_glyph(ord(c)) for c in text if not c.isspace()):
                raise ValueError('核算说明存在过长单词或字体缺字')
            if not j and y>690:
                p=doc.new_page()
                y=65
            if i and not j:
                toc.append([2,heading,len(doc),y-22])
            writer=pdf.TextWriter(p.rect)
            for line in lines:
                if y>780:
                    writer.write_text(p)
                    p=doc.new_page()
                    writer=pdf.TextWriter(p.rect)
                    y=65
                writer.append((65,y),line,font=font,fontsize=size)
                y+=size*1.55
            writer.write_text(p)
            y+=8
        y+=10
    doc.set_toc(toc)
    doc.subset_fonts()
    doc.save(path,garbage=4,deflate=True)
    doc.close()
