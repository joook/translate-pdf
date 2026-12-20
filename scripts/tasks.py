from datetime import datetime,timezone
from book import ROOT, json
from workspace import write,read
from extract import rows
from quality import scan,preview
from glossary import merge_terms
from progress import key


def batch(state, start=None):
    if not start:
        state.save(range(1,state.total+1))
        start=state.next('translated')
    if not start:
        raise ValueError('所有页面已填写，请执行 status 查看待审任务')
    end=start
    chars=0
    for n in range(start,min(state.total+1,start+state.rules['batch_pages'])):
        data=read(state.w.page(n))
        if data is None:
            raise ValueError(f'请先 extract 第 {n} 页')
        length=sum(len(r['source']) for r in data)
        if n>start and (state.bookmarks[n] or chars+length>state.rules['batch_chars']
                        or all(r['zh'].strip() for r in data)):
            break
        end=n
        chars+=length
    return range(start,end+1)


def packet(state,src,pages,stage):
    w=state.w
    if stage=='visual':
        preview(state,src,pages)
    blocks=[]
    signs=[]
    for n in pages:
        rec=state.refresh(n)
        if not rec['extracted'] or (stage!='translate' and not (rec['translated'] or rec['no_text'])):
            raise ValueError(f'第 {n} 页未提取或未译完')
        signs.append([rec['semantic_key'],[rec['layout_key'],rec['render']['pixel']] if stage=='visual' else None])
        for row in read(w.page(n)):
            blocks.append(dict(id=f"{n:04}-{row['id']}",text=row['source'],zh=row['zh']))
    radius=state.rules['context_pages']
    context={}
    for n in range(max(1,pages.start-radius),min(state.total+1,pages.stop+radius)):
        if n not in pages:
            data=read(w.page(n))
            context[n]=[r['zh'] if r['zh'].strip() not in ('','=') else r['source']
                        for r in (rows(src[n-1]) if data is None else data)]
    raw='\n'.join(r['text'] for r in blocks)
    prompt=ROOT/'resources/prompts'/dict(translate='translate.md',semantic='review.md',visual='proofread.md')[stage]
    task=dict(stage=stage,book=w.name,pages=list(pages),
              prompt=prompt.read_text('utf8') if prompt.exists() else '',rules=state.rules,
              context=context,conventions=state.terms.rules,terms=state.terms.match(raw),
              bookmarks=[b for b in read(w.outline,[]) if b['page'] in pages],
              chapter=next((t for lvl,t,p in reversed(src.get_toc()) if lvl==1 and 0<p<=pages.start),''),
              warnings=scan(state,pages),blocks=blocks)
    task['signature']=key(w.name,stage,list(pages),signs,context,task['prompt'])
    return task


def prepare(state,src,pages,stage='translate'):
    data=packet(state,src,pages,stage)
    path=state.w.tasks/f'{stage}-{pages.start}-{pages.stop-1}.json'
    write(path,data)
    print(path,'warnings:',len(data['warnings']))
    state.save(pages)


def submit(state,src,pages,result):
    w=state.w
    task=packet(state,src,pages,'translate')
    if task['signature']!=result['signature']:
        raise ValueError('任务已过期或书籍不符，请重新 prepare')
    ans=result['translations']
    by_id={item['id']:item['zh'] for item in ans}
    if len(by_id)!=len(ans) or set(by_id)!={r['id'] for r in task['blocks']}:
        raise ValueError('译稿 ID 重复、缺失或多余')
    docs={}
    for n in pages:
        path=w.page(n)
        data=read(path)
        for r in data:
            value=by_id[f"{n:04}-{r['id']}"]
            if not isinstance(value,str) or not value.strip():
                raise ValueError('译文不能为空')
            if r['zh'] and value!=r['zh']:
                raise ValueError('已有译稿受保护，修订请直接编辑 zh')
            r['zh']=value
        docs[path]=data
    outline=read(w.outline)
    for item in result.get('bookmarks',[]):
        if not isinstance(item.get('zh'),str) or not item['zh'].strip():
            raise ValueError('书签译文不能为空')
        match,=[r for r in outline if r['page'] in pages and
                (r['page'],r['source'])==(item['page'],item['source'])]
        if match['zh'] and match['zh']!=item['zh']:
            raise ValueError('已有书签译文冲突')
        match['zh']=item['zh']
    docs[w.outline]=outline
    terms=result.get('new_terms',[])
    merge_terms(w,terms,False)
    from issues import candidates
    pending=candidates(w,result.get('potential_issues',[]),state.total)
    for path,data in docs.items():
        write(path,data)
    merge_terms(w,terms)
    write(w.records,pending)
    state.db['cursor']=min(state.db['cursor'],pages.start)
    write(w.progress,state.db)
    from progress import State
    fresh=State(w,state.meta)
    fresh.save(range(1,state.total+1))
    print('已导入',len(by_id),'块，待复核提示',len(scan(fresh,pages)))


def decide(state,src,pages,stage,decision,note):
    if not note.strip():
        raise ValueError('请提供实际核查结论')
    w=state.w
    task=read(w.tasks/f'{stage}-{pages.start}-{pages.stop-1}.json')
    if not task or packet(state,src,pages,stage)['signature']!=task['signature']:
        raise ValueError('请先生成并检查当前版本的审校任务')
    timestamp=datetime.now(timezone.utc)
    report=dict(signature=task['signature'],pages=list(pages),stage=stage,decision=decision,
                note=note,time=timestamp.isoformat())
    write(w.reports/f"{stage}-{pages.start}-{pages.stop-1}-{timestamp.strftime('%Y%m%d%H%M%S%f')}.json",report)
    for n in pages:
        state.pages[str(n)][stage]=report
    state.save(pages)
