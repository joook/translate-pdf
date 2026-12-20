"""Workspace layout, atomic writes and one-way v1 migration."""
import hashlib
import os
import tempfile
import zipfile
from book import Path, ROOT, json, re, pdf


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read(path, default=None):
    return json.loads(path.read_text('utf-8-sig')) if path.exists() else default


def write(path, data):
    text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, indent=2)+'\n'
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode='w', encoding='utf8') as f:
        tmp = Path(f.name)
        f.write(text)
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def guard(path):
    if path.is_symlink() or os.path.isjunction(path):
        raise ValueError(f'工作区不接受链接或联接点：{path}')


class Workspace:
    dirs = dict(config='config', input='input', drafts='drafts', pages='drafts/pages',
                glossary='glossary', issues='issues', evidence='issues/evidence',
                reports='quality/reports', tasks='quality/tasks', logs='logs',
                original='quality/previews/source', translated='quality/previews/translated',
                batches='output/batches', preview='output/preview', final='output/final')

    def __init__(self, name):
        if not re.fullmatch(r'[\w-][\w .-]*', name) or name.endswith((' ','.')) or os.path.isreserved(name):
            raise ValueError('无效书名标识')
        self.name = name
        self.root = ROOT/'books'/name
        guard(ROOT/'books')
        guard(self.root)
        if self.root.exists():
            for folder, dirs, files in os.walk(self.root):
                for part in dirs+files:
                    guard(Path(folder)/part)
        for key,rel in self.dirs.items():
            setattr(self,key,self.root/rel)
        self.source = self.config/'source.json'
        self.progress = self.drafts/'progress.json'
        self.outline = self.drafts/'outline.json'
        self.index = self.drafts/'index.tsv'
        self.records = self.issues/'issues.json'
        self.current = self.preview/'current.pdf'
        self.terms = self.glossary/'terms.csv'
        self.abbreviations = self.glossary/'abbreviations.csv'
        self.conventions = self.glossary/'conventions.md'

    def init(self):
        for rel in self.dirs.values():
            (self.root/rel).mkdir(parents=True,exist_ok=True)
        for file,default in [(self.records,[]),(self.config/'translation.json',{}),
                             (self.config/'settings.json',{}),(self.terms,'source,target,first_page,context\n'),
                             (self.abbreviations,'source,full_name,target,first_page\n')]:
            if not file.exists():
                write(file,default)

    def page(self,n):
        return self.pages/f'{n:04}.json'

    def output(self,pages,total):
        return self.current if len(pages)==total else self.batches/f'pages-{pages.start:04}-{pages.stop-1:04}.pdf'

    def pdf_path(self):
        paths=list(self.input.glob('*.pdf'))
        if len(paths)!=1:
            raise ValueError('input 中应有一份 PDF')
        return paths[0]

    def bind(self,src,create=False):
        fingerprint=digest(Path(src.name))
        meta=read(self.source)
        if src.needs_pass:
            raise ValueError('请提供可直接读取的 PDF')
        if not self.source.exists() and create:
            labels=src.get_page_labels()
            meta=dict(title=src.metadata.get('title') or Path(src.name).stem,
                      total_pages=len(src), source_sha256=fingerprint,
                      page_offset=next((v['startpage'] for v in labels if v.get('style')=='D'),0))
            write(self.source,meta)
        if not meta or meta.get('source_sha256')!=fingerprint:
            raise ValueError('未绑定原书或文件已变化，请先 extract，不同版本请新建工作区')
        return meta

    def migrate(self):
        old=self.drafts/'source.sha256'
        if not old.exists():
            if self.source.exists():
                return
            raise ValueError('缺少旧指纹，无法安全迁移')
        source=self.pdf_path()
        if old.read_text('utf-8-sig').strip()!=digest(source):
            raise ValueError('旧指纹与原书不符')
        moves={p:self.pages/p.name for p in self.drafts.glob('[0-9]*.json')}
        settings=self.root/'settings.json'
        if settings.exists():
            moves[settings]=self.config/settings.name
        for p in (self.root/'output').glob('*.pdf'):
            m=re.fullmatch(r'pages-(\d+)-(\d+).pdf',p.name)
            moves[p]=(self.batches/f'pages-{int(m[1]):04}-{int(m[2]):04}.pdf' if m else
                      self.current if p.name=='translated.pdf' else self.preview/p.name)
        for p in (self.root/'tmp').glob('*.png'):
            moves[p]=(self.original if p.name.startswith('src') else self.translated)/p.name
        for p in (self.root/'page_stats').glob('*.csv'):
            moves[p]=self.reports/('legacy-'+p.name)
        if any(p.exists() for p in moves.values()) or len(set(moves.values()))!=len(moves):
            raise FileExistsError('迁移目标冲突，原文件未改动')
        self.logs.mkdir(parents=True,exist_ok=True)
        archive=self.logs/'migration-v1.zip'
        paths=[old,*moves]
        if self.outline.exists():
            paths.append(self.outline)
        hashes={p.relative_to(self.root).as_posix():digest(p) for p in paths}
        if not archive.exists():
            with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
                for name in hashes:
                    z.write(self.root/name,name)
        with zipfile.ZipFile(archive) as z:
            for name,h in hashes.items():
                if hashlib.sha256(z.read(name)).hexdigest()!=h:
                    raise ValueError('迁移备份不匹配')
        write(self.logs/'migration-v1.json',hashes)
        done=[]
        try:
            for p,dest in moves.items():
                dest.parent.mkdir(exist_ok=True,parents=True)
                p.rename(dest)
                done.append((p,dest))
                if digest(dest)!=hashes[p.relative_to(self.root).as_posix()]:
                    raise ValueError('迁移内容变化')
            with pdf.open(source) as src:
                self.bind(src,True)
            self.init()
            old.unlink()
        except Exception:
            for p,dest in reversed(done):
                dest.rename(p)
            raise
        for name in ('tmp','page_stats'):
            folder=self.root/name
            if folder.is_dir() and not any(folder.iterdir()):
                folder.rmdir()
        print(f'已迁移并核对 {len(done)} 个文件，备份 {archive}')
