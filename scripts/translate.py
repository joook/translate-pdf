"""Local PDF translation workflow. No remote inference or upload."""
import argparse
import logging
from book import pdf, re, Path
from workspace import Workspace,read,write
from extract import analyze,extract
from render import render,validate
from progress import State
from tasks import batch,prepare,submit,decide
from quality import scan,layout_report,preview
from export import clean,publish


def interval(value,size):
    if not value:
        return range(1,size+1)
    match=re.fullmatch(r'(\d+)(?:-(\d+))?',value)
    if not match:
        raise ValueError('页码示例：1 或 2-5')
    first,last=int(match[1]),int(match[2] or match[1])
    if not 1<=first<=last<=size:
        raise ValueError(f'页码超出范围 1–{size}')
    return range(first,last+1)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices='init migrate analyze extract status prepare import review render check preview finalize issues clean'.split())
    parser.add_argument('name')
    parser.add_argument('--pages',help='PDF 物理页码，如 2-6')
    parser.add_argument('--file',type=Path,help='模型返回的 JSON 文件')
    parser.add_argument('--stage',choices=['semantic','visual'],default='semantic')
    parser.add_argument('--decision',choices=['passed','revise','uncertain'])
    parser.add_argument('--note',default='')
    for opt in ('dry-run','batches','logs','force'):
        parser.add_argument('--'+opt,action='store_true')
    a=parser.parse_args()
    cmd=a.action
    w=Workspace(a.name)
    if cmd=='migrate':
        return w.migrate()
    if (w.drafts/'source.sha256').exists():
        raise ValueError('先运行 migrate 迁移旧工作区')
    if cmd!='init' and not w.root.is_dir():
        raise ValueError('书籍不存在，请先 init')
    if cmd=='clean':
        return clean(w,a.dry_run,a.batches,a.logs)
    w.init()
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(message)s',
        handlers=[logging.StreamHandler(),logging.FileHandler(w.logs/'run.log',encoding='utf8')])
    logging.info('%s %s',cmd,a.pages or '')
    if cmd=='init':
        print(w.input)
        return
    with pdf.open(w.pdf_path()) as src:
        meta=w.bind(src,cmd in ('analyze','extract'))
        pages=interval(a.pages,len(src))
        if cmd=='analyze':
            return analyze(w,src)
        if cmd=='extract':
            extract(w,src,pages)
        state=State(w,meta)
        if cmd=='extract':
            state.save(pages)
        elif cmd=='status':
            state.status()
        elif cmd=='prepare':
            prepare(state,src,pages if a.pages else batch(state))
        elif cmd=='import':
            if not a.file or not a.pages:
                parser.error('import 需要 --file 和 --pages')
            submit(state,src,pages,read(a.file))
        elif cmd=='review':
            if not a.pages:
                parser.error('review 需要 --pages')
            if a.decision:
                decide(state,src,pages,a.stage,a.decision,a.note)
            else:
                prepare(state,src,pages,a.stage)
        elif cmd=='preview':
            preview(state,src,pages)
        elif cmd in ('render','check'):
            path=w.output(pages,len(src))
            if cmd=='render':
                if state.settings['preview']:
                    for n in pages:
                        src[n-1].get_pixmap().save(str(w.original/f'{n:04}.png'))
                render(w,src,pages,path)
            else:
                expected={n:[r['source'] if r['zh'].strip()=='=' else r['zh']
                             for r in read(w.page(n))] for n in pages}
                if any(not s.strip() for rows in expected.values() for s in rows):
                    raise ValueError('尚有空白译稿')
                validate(src,path,pages,expected)
            print('译文提示',len(scan(state,pages)),'版式提示',len(layout_report(state,path,pages)))
            if cmd=='render':
                state.mark_render(pages,path)
            else:
                state.save(pages)
        elif cmd in ('finalize','issues'):
            publish(state,src,cmd=='issues',a.force)


if __name__=='__main__':
    try:
        main()
    except Exception as e:
        logging.error('%s',e)
        raise SystemExit(1)
