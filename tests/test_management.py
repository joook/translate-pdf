import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
from book import pdf
from workspace import Workspace, digest, read, write
from extract import extract
from tasks import packet, submit, prepare, decide
from progress import State
from issues import candidates, export_notes
from glossary import merge_terms


class Management(unittest.TestCase):
    def setUp(self):
        (ROOT/'books').mkdir(exist_ok=True)
        folder = tempfile.TemporaryDirectory(dir=ROOT/'books')
        self.addCleanup(folder.cleanup)
        self.w = w = Workspace(Path(folder.name).name)
        w.init()
        with pdf.open() as doc:
            for line in ['Example', 'Another', '']:
                doc.new_page().insert_text((50, 80), line)
            doc.save(w.input/'test.pdf')

    def test_migration(self):
        w = self.w
        write(w.drafts/'source.sha256', digest(w.pdf_path()))
        old = w.drafts/'0001.json'
        write(old, ['keep'])
        write(w.page(1), ['other'])
        with self.assertRaises(FileExistsError):
            w.migrate()
        self.assertEqual(read(old), ['keep'])
        w.page(1).unlink()
        w.migrate()
        w.migrate()
        self.assertEqual(read(w.page(1)), ['keep'])
        self.assertTrue((w.logs/'migration-v1.zip').exists())
        self.assertEqual(read(w.source)['source_sha256'], digest(w.pdf_path()))

    def test_import_and_reviews(self):
        w = self.w
        pages = range(1, 2)
        with pdf.open(w.pdf_path()) as src:
            meta = w.bind(src, True)
            extract(w, src, range(1, 4))
            state = State(w, meta)
            task = packet(state, src, pages, 'translate')
            result = dict(signature=task['signature'], translations=[])
            with self.assertRaises(ValueError):
                submit(state, src, pages, result)
            result['translations'] = [dict(id='0001-0', zh='示例')]
            neighbor = read(w.page(2))
            neighbor[0]['zh'] = '另一个'
            write(w.page(2), neighbor)
            with self.assertRaises(ValueError):
                submit(state, src, pages, result)
            result['signature'] = packet(state, src, pages, 'translate')['signature']
            result['new_terms'] = [dict(source='Example', target='示例', first_page=1)]
            submit(state, src, pages, result)
            self.assertEqual(read(w.page(1))[0]['zh'], '示例')
            with self.assertRaises(ValueError):
                merge_terms(w, [dict(source='example', target='例子')])
            state = State(w, meta)
            self.assertTrue(state.refresh(3)['no_text'])
            self.assertIsNone(state.next('translated'))
            prepare(state, src, pages, 'semantic')
            decide(state, src, pages, 'semantic', 'passed', 'test')
            write(w.config/'settings.json', dict(body_scale=1.2))
            self.assertEqual(State(w, meta).refresh(1)['semantic_review'], 'passed')
            write(w.conventions, '修改译法')
            state = State(w, meta)
            self.assertEqual(state.refresh(1)['semantic_review'], 'pending')
            with self.assertRaises(ValueError):
                decide(state, src, pages, 'semantic', 'passed', 'test')

    def test_independent_notes(self):
        w = self.w
        notes = w.final/'notes.pdf'
        item = dict(pdf_page=1, source='Example', category='数字', description='待核算')
        rows = candidates(w, [item, item], 3)
        self.assertEqual(len(rows), 1)
        write(w.records, rows)
        export_notes(w, notes)
        self.assertFalse(notes.exists())
        rows[0].update(include_in_report=True)
        write(w.records, rows)
        with self.assertRaises(ValueError):
            export_notes(w, notes)
        rows[0].update(status='verified', analysis='核算结果', evidence='原书第一章')
        write(w.records, rows)
        export_notes(w, notes)
        with pdf.open(notes) as doc:
            self.assertIn('核算结果', doc[0].get_text())
            self.assertFalse(doc[0].get_links())
