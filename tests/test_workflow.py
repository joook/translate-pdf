"""Run the CLI in an isolated, temporary project."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
from book import pdf


class Workflow(unittest.TestCase):
    def test_translation(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'books') as folder:
            scratch = Path(folder)
            for name in ('scripts','config'):
                shutil.copytree(ROOT/name,scratch/name)

            def run(*args, script='translate.py', success=True):
                result = subprocess.run([sys.executable,'-B',str(scratch/'scripts'/script),*args],
                    cwd=ROOT,capture_output=True,env={**os.environ,
                    'PYTHONPATH':str(ROOT/'.deps'),'PYTHONUTF8':'1'},encoding='utf8')
                self.assertEqual(result.returncode==0,success,result.stdout+result.stderr)

            run('init','样本')
            root = scratch/'books/样本'
            self.assertEqual({p.name for p in root.iterdir() if p.is_dir()},
                             {'input','drafts','output','quality','config','issues','glossary','logs'})
            with pdf.open() as src:
                for title in ('First chapter','Second chapter'):
                    p = src.new_page(width=504,height=661.5)
                    p.insert_text((50,70),title,fontsize=16)
                    p.insert_text((50,130),'Text to translate.')
                    p.insert_text((50,180),'keep()')
                src[0].insert_link({'kind':pdf.LINK_GOTO,'from':pdf.Rect(50,50,120,72),
                                    'page':1,'to':pdf.Point(0,50)})
                src[1].insert_link({'kind':pdf.LINK_URI,'from':pdf.Rect(50,160,100,182),
                                    'uri':'https://example.org/'})
                src.set_toc([[1,'First chapter',1],[2,'Second chapter',2]])
                src.save(root/'input/test.pdf')
            run('extract','样本')
            for item in ('drafts/outline.json','config/source.json','drafts/progress.json'):
                self.assertTrue((root/item).is_file(),item)
            run('render','样本',success=False)
            for page in (1,2):
                path = root/f'drafts/pages/{page:04}.json'
                rows = json.loads(path.read_text('utf8'))
                for row,zh in zip(rows,[f'第 {page} 章','示例译文。','='],strict=True):
                    row['zh']=zh
                path.write_text(json.dumps(rows),'utf8')
            run('extract','样本')
            run('render','样本','--pages','2')
            run('render','样本')
            run('check','样本')
            output = root/'output/preview/current.pdf'
            with pdf.open(output) as doc:
                self.assertIn('示例译文。',doc[0].get_text())
                self.assertIn('keep()',doc[1].get_text())
                self.assertEqual(doc[0].get_links()[0]['page'],1)
            (root/'drafts/index.tsv').write_text('3\t0\tA\tA\t\n3\t0\tapple\t苹果\t1, 2\n','utf8')
            run('样本','--append',script='render_index.py')
            with pdf.open(root/'output/preview/with-index.pdf') as doc:
                self.assertEqual(len(doc[2].get_links()),2)
            before=output.read_bytes()
            run('finalize','样本',success=False)
            outline=root/'drafts/outline.json'
            headings=json.loads(outline.read_text('utf8'))
            for row in headings:
                row['zh']=row['source']
            outline.write_text(json.dumps(headings),'utf8')
            run('render','样本')
            for stage in ('semantic','visual'):
                args=['review','样本','--pages','1-2','--stage',stage]
                run(*args)
                run(*args,'--decision','passed','--note','test')
            run('finalize','样本')
            run('clean','样本','--dry-run','--batches')
            self.assertTrue(output.exists())
            before=output.read_bytes()
            rows[0]['zh']='长'*200
            path.write_text(json.dumps(rows),'utf8')
            run('render','样本',success=False)
            self.assertEqual(output.read_bytes(),before)
            run('status','样本')
            db=json.loads((root/'drafts/progress.json').read_text('utf8'))
            self.assertFalse(db['pages']['2']['complete'])
            run('clean','样本','--batches')
            self.assertFalse(output.exists())
            self.assertTrue((root/'output/final/translated.pdf').exists())
            self.assertTrue(path.exists())
            run('init','../bad',success=False)


if __name__=='__main__':
    unittest.main()
