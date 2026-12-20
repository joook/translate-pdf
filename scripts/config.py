from workspace import ROOT, read


def config(w, name):
    cfg=read(ROOT/'config'/f'{name}.json')
    for key,value in read(w.config/f'{name}.json',{}).items():
        if isinstance(cfg.get(key),dict):
            cfg[key].update(value)
        else:
            cfg[key]=value
    if name=='translation':
        if cfg['external_api'] or cfg['cross_file_links']:
            raise ValueError('仅支持本地文件协作和文档内跳转')
        if min(cfg['batch_pages'],cfg['batch_chars'])<1 or cfg['context_pages']<0:
            raise ValueError('批次配置无效')
    if name=='settings' and (cfg['min_font_size']<=0 or cfg['line_spacing']<1):
        raise ValueError('字号或行距配置无效')
    return cfg
