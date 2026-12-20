"""Publish checked PDFs; never remove user drafts or signed reviews."""
from workspace import guard,digest,read,write
from book import pdf,re,Path
from render import validate
from issues import export_notes
from tempfile import TemporaryDirectory


def clean(w,dry,batches,logs):
    rules=[(w.original,r'\d+\.png'),(w.translated,r'\d+\.png'),
           (w.reports,r'(source-analysis|auto-(text|layout)-\d+-\d+)\.json')]
    if batches:
        rules.extend([(w.batches,r'pages-\d+-\d+\.pdf'),(w.preview,r'(current|index|with-index)\.pdf')])
    if logs:
        rules.append((w.logs,r'run\.log'))
    files=[]
    for directory,pattern in rules:
        guard(directory)
        for p in directory.iterdir():
            guard(p)
            if p.is_file() and re.fullmatch(pattern,p.name) and p.resolve().parent==directory:
                files.append(p)
    print(len(files),'files',sum(p.stat().st_size for p in files),'bytes')
    for p in sorted(files):
        print(p.relative_to(w.root))
        if not dry:
            p.unlink()


def publish(state,src,notes=False,force=False):
    w=state.w
    dest=w.final/('原书疑点与核算说明.pdf' if notes else 'translated.pdf')
    if dest.exists() and not force:
        raise FileExistsError('已有交付文件，确认替换时使用 --force')
    with TemporaryDirectory(dir=w.final) as folder:
        tmp=Path(folder)/dest.name
        if notes:
            export_notes(w,tmp)
            if not tmp.exists():
                return
        else:
            pages=range(1,len(src)+1)
            state.save(pages)
            if state.next():
                raise ValueError(f'仍有未完成页面，如第 {state.next()} 页，请检查 status')
            h=digest(w.current)
            if any(state.pages[str(n)]['render']['sha256']!=h for n in pages):
                raise ValueError('请先重新 render 全书')
            if any(not r['zh'].strip() for r in read(w.outline)):
                raise ValueError('仍有书签未翻译，原样保留请填入原标题')
            validate(src,w.current,pages)
            tmp.write_bytes(w.current.read_bytes())
        with pdf.open(tmp) as doc:
            if any(a.get('file') or a['kind']==pdf.LINK_GOTOR for p in doc for a in p.get_links()):
                raise ValueError('禁止跨文件链接')
        tmp.replace(dest)
        print(dest)
