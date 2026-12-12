#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""xmp.xyggyx.com 后台通用 CLI：素材库上传 + 商品建品 / 核验 / 修订。

所有操作走后台 HTTP API，不依赖浏览器。token 由用户显式提供（环境变量
XYGG_TOKEN 或 --token 参数），并缓存在本地，避免重复输入。

子命令：
  token                         显示当前有效 token
  tabs                          打印商品分类树（含 level / pid）
  lib [-o FILE]                 导出素材库 url->name 映射
  names [--filter KW]           列出素材库文件名（查重用）
  upload FILE... [选项]          上传图片到素材库
  products                      列出全部商品
  info ID                       查看单个商品详情
  make-config ...               按文件名规则生成建品配置
  add CONFIG [--dry-run]        按配置建品（防重复 + 一级类目试建保护）
  verify CONFIG                 只核验不写入
  edit-intro ID ...             追加/替换某商品简介（补图用）
  del ID                        删除商品（清理重复用）

详见同目录 SKILL.md 与 references/。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

BASE = 'https://xmp.xyggyx.com/inkless'
CACHE = os.path.join(os.path.expanduser('~'), '.workbuddy', '.xygg_token_cache.json')
ORDER = {'head': 0, 'L': 1, 'M': 2, 'R': 3}


# ---------------------------------------------------------------- HTTP / token
def http(path, method='GET', body=None, token='', timeout=60):
    url = BASE + path
    headers = {'User-Agent': 'Mozilla/5.0', 'token': token, 'version': '1.0.0'}
    data = None
    if method == 'POST':
        data = json.dumps(body if body is not None else {}, ensure_ascii=False).encode('utf-8')
        headers['Content-Type'] = 'application/json'
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8'))


def _token_candidates():
    """仅从用户显式提供的来源取 token：环境变量（缓存由 resolve_token 处理）。"""
    out = []
    env = os.environ.get('XYGG_TOKEN', '').strip()
    if env and re.fullmatch(r'[0-9a-f]{32}', env):
        out.append(env)
    return out


def _token_score(t):
    """返回该 token 可见的素材库条数；无效返回 -1。旧账号 token 也有效但数据少。"""
    try:
        d = http('/file/lists?page_no=1&page_size=1', token=t, timeout=15)
        if d.get('code') == 1 and isinstance(d.get('data'), dict):
            return int(d['data'].get('count') or 0)
    except Exception:
        pass
    return -1


def resolve_token(explicit=None, refresh=False):
    if explicit:
        return explicit
    if not refresh:
        try:
            cached = json.load(open(CACHE, encoding='utf-8')).get('token')
            if cached and _token_score(cached) >= 0:
                return cached
        except Exception:
            pass
    scored = []
    for t in _token_candidates():
        s = _token_score(t)
        if s >= 0:
            scored.append((s, t))
    if not scored:
        raise SystemExit(
            '未找到有效 token：请设置环境变量 XYGG_TOKEN（32位hex），'
            '或用 --token 参数显式传入后重试。')
    scored.sort(reverse=True)
    token = scored[0][1]
    try:
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        json.dump({'token': token, 'ts': time.time()}, open(CACHE, 'w', encoding='utf-8'))
    except Exception:
        pass
    return token


# ---------------------------------------------------------------- 读取接口
def lib_names(token, page_size=100):
    """返回 {oss_url: 文件名} 全量映射。"""
    mapping, page, total = {}, 1, None
    while page <= 60:
        d = http(f'/file/lists?page_no={page}&page_size={page_size}', token=token, timeout=30)
        data = d['data']
        total = data.get('count', total)
        rows = data.get('lists', [])
        for it in rows:
            uri = it.get('uri') or it.get('url')
            if uri:
                mapping[uri] = it['name']
        if not rows or (total and len(mapping) >= total):
            break
        page += 1
    return mapping


def tab_levels(token):
    d = http('/Companyproducttab/lists', token=token, timeout=30)
    return {it['id']: (it['name'], it.get('level')) for it in d['data']['lists']}


def products(token):
    rows, page = [], 1
    while page <= 60:
        d = http(f'/Companyproduct/lists?page_no={page}&page_size=100', token=token, timeout=30)
        data = d['data']
        rows += data.get('lists', [])
        rs = data.get('lists', [])
        if not rs or len(rows) >= data.get('count', 0):
            break
        page += 1
    return rows


def info(pid, token):
    return http('/Companyproduct/info', 'POST', {'id': int(pid)}, token)['data']


# ---------------------------------------------------------------- 上传
def upload_one(path, token, target_name=None, cid=0):
    tmpdir = None
    src = path
    if target_name and target_name != os.path.basename(path):
        tmpdir = tempfile.mkdtemp(prefix='xygg_')
        src = os.path.join(tmpdir, target_name)
        shutil.copyfile(path, src)
    try:
        fname = os.path.basename(src)
        ext = os.path.splitext(fname)[1].lower()
        ctype = 'image/png' if ext == '.png' else 'image/jpeg'
        boundary = uuid.uuid4().hex
        data = open(src, 'rb').read()
        body = b''
        body += f'--{boundary}\r\n'.encode()
        body += b'Content-Disposition: form-data; name="cid"\r\n\r\n'
        body += f'{cid}\r\n'.encode()
        body += f'--{boundary}\r\n'.encode()
        body += (f'Content-Disposition: form-data; name="file"; filename="{fname}"\r\n'
                 f'Content-Type: {ctype}\r\n\r\n').encode('utf-8')
        body += data + b'\r\n'
        body += f'--{boundary}--\r\n'.encode()
        req = urllib.request.Request(
            BASE + '/upload/image', data=body, method='POST',
            headers={'User-Agent': 'Mozilla/5.0', 'token': token, 'version': '1.0.0',
                     'Content-Type': f'multipart/form-data; boundary={boundary}'})
        with urllib.request.urlopen(req, timeout=180) as r:
            return json.loads(r.read().decode('utf-8'))
    finally:
        if tmpdir:
            shutil.rmtree(tmpdir, ignore_errors=True)


# ---------------------------------------------------------------- 建品配置
def load_cfg(path):
    cfg = json.load(open(path, encoding='utf-8'))
    if 'groups' not in cfg or not cfg['groups']:
        raise SystemExit('配置缺少 groups')
    for g in cfg['groups']:
        if not g.get('name') or not g.get('intro'):
            raise SystemExit('每组必须有 name 与 intro（简介图片文件名有序列表）')
        g.setdefault('tab_id', cfg.get('tab_id'))
        if g['tab_id'] is None:
            raise SystemExit(f"{g['name']} 缺少 tab_id")
    cfg.setdefault('stock', 99)
    cfg.setdefault('status', 1)
    cfg.setdefault('price', '0.00')
    return cfg


def html_frag(files, name2url):
    return ''.join(
        f'<p><img src="{name2url[f]}" alt="{os.path.splitext(f)[0]}"></p>' for f in files)


def build_payload(g, cfg, name2url):
    cover = g.get('cover') or g['intro'][0]
    frag = html_frag(g['intro'], name2url)
    return {
        'name': g['name'], 'tab_id': g['tab_id'], 'stock': cfg['stock'],
        'product_type': 'virtual', 'price': cfg['price'], 'spec_type': 0,
        'image': name2url[cover], 'images': [name2url[cover]],
        'introduce': frag, 'detail': frag, 'video_id': 0, 'files': [],
        'status': cfg['status'],
    }


def precheck(cfg, name2url):
    missing = []
    for g in cfg['groups']:
        for f in set(g['intro'] + ([g['cover']] if g.get('cover') else [])):
            if f not in name2url:
                missing.append((g['name'], f))
    if missing:
        for n, f in missing:
            print(f'FAIL 素材库缺失: [{n}] {f}')
        raise SystemExit('请先上传缺失图片（或修正配置中的文件名）')
    if cfg.get('expect'):
        for g in cfg['groups']:
            want = g.get('expect', cfg['expect'])
            if len(g['intro']) != want:
                raise SystemExit(f"分组张数不符: {g['name']} 实际 {len(g['intro'])} / 期望 {want}")
    print(f'预检通过：{len(cfg["groups"])} 组，素材库 {len(name2url)} 条')


def add(cfg, token, dry_run=False):
    name2url = {v: k for k, v in lib_names(token).items()}
    precheck(cfg, name2url)
    for g in cfg['groups']:
        cover = g.get('cover') or g['intro'][0]
        print(f"  {g['name']:<32} tab={g['tab_id']:<3} cover={cover} 简介{len(g['intro'])}张")
    if dry_run:
        print('DRY-RUN：未写入后台')
        return

    by_name = {}
    for it in products(token):
        by_name.setdefault(it['name'], []).append(it['id'])

    # 一级类目（无二级子类）先试建一组，验证后台确实保存该 tab_id
    levels = tab_levels(token)
    need_trial = any(levels.get(g['tab_id'], ('', 2))[1] == 1 for g in cfg['groups'])
    todo = [g for g in cfg['groups'] if g['name'] not in by_name]
    if need_trial and todo:
        t = todo[0]
        r = http('/Companyproduct/add', 'POST', build_payload(t, cfg, name2url), token)
        if r.get('code') != 1:
            raise SystemExit(f"试建失败 {t['name']}: {r}")
        d = info(products_by_name(token, t['name'])[0], token)
        print(f"试建验证 {t['name']}: tab_id={d['tab_id']}（期望 {t['tab_id']}）")
        if d['tab_id'] != t['tab_id']:
            raise SystemExit('后台未接受该一级类目，已中止；请核对分类后调整')
        todo = todo[1:]
        print('OK   一级类目已验证')

    for g in todo:
        r = http('/Companyproduct/add', 'POST', build_payload(g, cfg, name2url), token)
        print(('OK   ' if r.get('code') == 1 else 'FAIL ') +
              f"{g['name']} {r.get('msg', '')}")
    for g in cfg['groups']:
        if g['name'] in by_name:
            print('SKIP 已存在', g['name'], by_name[g['name']])


def products_by_name(token, name):
    return [it['id'] for it in products(token) if it['name'] == name]


def verify(cfg, token):
    name2url = {v: k for k, v in lib_names(token).items()}
    by_name = {}
    for it in products(token):
        by_name.setdefault(it['name'], []).append(it['id'])
    all_ok = True
    for g in cfg['groups']:
        ids = by_name.get(g['name'])
        if not ids or len(ids) != 1:
            print('FAIL', g['name'], '缺失或重复', ids)
            all_ok = False
            continue
        d = info(ids[0], token)
        expect = [name2url[f] for f in g['intro']]
        cover = name2url[g.get('cover') or g['intro'][0]]
        intro = re.findall(r'src="([^"]+)"', d['introduce'])
        checks = {
            '分类': d['tab_id'] == g['tab_id'],
            f"库存{cfg['stock']}": d['stock'] == cfg['stock'],
            '上架': d['status'] == cfg['status'],
            '轮播1张': len(d['images']) == 1 and d['images'][0] == cover,
            '简介张数': len(intro) == len(expect),
            '简介顺序': intro == expect,
            '主图在简介首位': cover not in intro or intro[0] == cover,
            'detail一致': d['detail'] == d['introduce'],
        }
        if not g.get('cover'):
            del checks['主图在简介首位']
        bad = [k for k, v in checks.items() if not v]
        print(('PASS ' if not bad else 'FAIL ') +
              f"{d['id']} {g['name']} tab={d['tab_id']} 简介{len(intro)}张", bad or '')
        if bad:
            all_ok = False
    print('===== 总结:', '全部通过' if all_ok else '存在问题', '=====')
    return all_ok


# ---------------------------------------------------------------- 编辑 / 删除
def edit_intro(pid, token, files, mode, cover=None):
    name2url = {v: k for k, v in lib_names(token).items()}
    missing = [f for f in files + ([cover] if cover else []) if f not in name2url]
    if missing:
        raise SystemExit('素材库缺失: ' + str(missing))
    d = info(pid, token)
    if mode == 'set':
        frag = html_frag(files, name2url)
    else:
        exist = set(re.findall(r'src="([^"]+)"', d['introduce']))
        frag = d['introduce'] + ''.join(
            f'<p><img src="{name2url[f]}" alt="{os.path.splitext(f)[0]}"></p>'
            for f in files if name2url[f] not in exist)
    images = [name2url[cover]] if cover else d['images']
    image = name2url[cover] if cover else d['image']
    payload = {
        'id': d['id'], 'name': d['name'], 'tab_id': d['tab_id'], 'stock': d['stock'],
        'product_type': d['product_type'], 'price': d['price'], 'spec_type': d['spec_type'],
        'image': image, 'images': images, 'introduce': frag, 'detail': frag,
        'video_id': d.get('video_id', 0), 'files': d.get('files', []), 'status': d['status'],
    }
    r = http('/Companyproduct/edit', 'POST', payload, token)
    v = info(pid, token)
    print('edit ->', r.get('code'), r.get('msg'))
    print(f"结果: 简介 {len(re.findall(r'src=', v['introduce']))} 张 | 轮播 {len(v['images'])} 张 | "
          f"tab={v['tab_id']} 库存={v['stock']} 上架={v['status']} detail一致={v['detail'] == v['introduce']}")


def del_product(pid, token):
    r = http('/Companyproduct/del', 'POST', {'id': int(pid)}, token)
    print('del ->', r.get('code'), r.get('msg'))


# ---------------------------------------------------------------- 生成配置
def make_config(args):
    files = []
    if args.files:
        files = [l.strip() for l in open(args.files, encoding='utf-8').read().splitlines() if l.strip()]
    elif args.files_json:
        files = json.load(open(args.files_json, encoding='utf-8'))
    if not files:
        raise SystemExit('未提供文件名清单')
    if args.dir:
        miss = [f for f in files if not os.path.exists(os.path.join(args.dir, f))]
        if miss:
            print('警告：本地目录找不到以下文件：', miss)

    cover_map = {}
    if args.cover_map:
        cover_map = json.load(open(args.cover_map, encoding='utf-8'))
    alias = {}
    if args.alias:
        alias = json.load(open(args.alias, encoding='utf-8'))

    pat = re.compile(r'^(.+)\((\d+)\)_(head|L|M|R)\.(png|jpg)$', re.I)
    param = re.compile(r'^(.+)_参数表_手机版\.(png|jpg)$', re.I)
    groups, unmatched = {}, []
    for f in files:
        m = pat.match(f)
        if m:
            g = alias.get(m.group(1), m.group(1))
            slot = m.group(3)
            slot = 'head' if slot.lower() == 'head' else slot.upper()
            groups.setdefault(g, []).append((int(m.group(2)), ORDER[slot], f))
            continue
        m = param.match(f)
        if m:
            g = alias.get(m.group(1), m.group(1))
            groups.setdefault(g, []).append((9999, 99, f))
            continue
        unmatched.append(f)

    # 参数表组名归并（如 LP2604-C -> LP2604-C系列）
    for g in list(groups):
        names = [f for _, _, f in groups[g]]
        if len(names) == 1 and '参数表' in names[0]:
            cands = [k for k in groups if k != g and k.startswith(g)]
            if len(cands) == 1:
                groups[cands[0]] += groups.pop(g)
                print(f'归并参数表: {g} -> {cands[0]}')

    out = {'batch': args.batch, 'tab_id': args.tab, 'stock': 99, 'status': 1, 'groups': []}
    for g in sorted(groups):
        fs = [f for _, _, f in sorted(groups[g])]
        cover = cover_map.get(g)
        intro = ([cover] if cover else []) + fs
        item = {'name': g, 'tab_id': args.tab, 'intro': intro}
        if cover:
            item['cover'] = cover
        out['groups'].append(item)
        print(f"  {g}: 折页{len(fs)}张 -> 简介{len(intro)}张" + (f' 封面={cover}' if cover else ' 封面=简介首图'))
    if args.expect:
        out['expect'] = args.expect
    print('未分组文件（通常是整页封面，需 --cover-map 或手工处理）:', unmatched)
    json.dump(out, open(args.output, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('已写入', args.output)


# ---------------------------------------------------------------- CLI
def main():
    ap = argparse.ArgumentParser(description='xmp.xyggyx.com 后台商品批量上传工具')
    ap.add_argument('--token', help='显式指定 token（默认从环境变量或缓存读取）')
    ap.add_argument('--refresh-token', action='store_true', help='忽略缓存重新探测 token')
    sub = ap.add_subparsers(dest='cmd')

    sub.add_parser('token', help='显示当前有效 token')
    sub.add_parser('tabs', help='打印分类树')
    p = sub.add_parser('lib', help='导出素材库映射')
    p.add_argument('-o', '--output', default='素材库全量映射.json')
    p = sub.add_parser('names', help='列出素材库文件名')
    p.add_argument('--filter', default='')

    p = sub.add_parser('upload', help='上传图片')
    p.add_argument('files', nargs='+')
    p.add_argument('--dir', default='', help='文件所在目录（相对文件名时拼接）')
    p.add_argument('--rename', action='append', default=[], metavar='原名=目标名',
                   help='上传时改名，防止与已有素材重名；可重复')
    p.add_argument('--force', action='store_true', help='同名时也强制上传')

    sub.add_parser('products', help='列出全部商品')
    p = sub.add_parser('info', help='查看商品详情')
    p.add_argument('id', type=int)

    p = sub.add_parser('make-config', help='按文件名规则生成建品配置')
    p.add_argument('--files', help='文件名清单 txt（每行一个）')
    p.add_argument('--files-json', help='文件名清单 JSON 数组')
    p.add_argument('--dir', default='', help='本地源目录（仅用于存在性检查）')
    p.add_argument('--batch', default='新批次')
    p.add_argument('--tab', type=int, required=True, help='分类 tab_id')
    p.add_argument('--cover-map', help='JSON: {"组名": "封面文件名"}')
    p.add_argument('--alias', help='JSON: {"参数表组名": "折页组名"}')
    p.add_argument('--expect', type=int, help='每组简介张数（不含自动封面则按总数）')
    p.add_argument('-o', '--output', default='config.json')

    p = sub.add_parser('add', help='按配置建品')
    p.add_argument('config')
    p.add_argument('--dry-run', action='store_true')
    p = sub.add_parser('verify', help='按配置核验')
    p.add_argument('config')

    p = sub.add_parser('edit-intro', help='追加/替换简介')
    p.add_argument('id', type=int)
    p.add_argument('--append', nargs='+', default=[], metavar='文件')
    p.add_argument('--set', nargs='+', default=[], dest='set_files', metavar='文件')
    p.add_argument('--cover', help='同时替换轮播图为该文件')
    p = sub.add_parser('del', help='删除商品')
    p.add_argument('id', type=int)

    args = ap.parse_args()
    if not args.cmd:
        ap.print_help()
        return
    if args.cmd == 'make-config':
        make_config(args)
        return
    token = resolve_token(args.token, args.refresh_token)

    if args.cmd == 'token':
        print(token)
    elif args.cmd == 'tabs':
        for tid, (name, level) in sorted(tab_levels(token).items()):
            print(f'  {tid:<3} level={level}  {name}')
    elif args.cmd == 'lib':
        m = lib_names(token)
        json.dump(m, open(args.output, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('saved', args.output, len(m), 'items')
    elif args.cmd == 'names':
        names = sorted(lib_names(token).values())
        for n in names:
            if not args.filter or args.filter.lower() in n.lower():
                print(n)
        print('total', len(names))
    elif args.cmd == 'upload':
        renames = dict(x.split('=', 1) for x in args.rename)
        have = set(lib_names(token).values()) if not args.force else set()
        ok = skip = fail = 0
        for f in args.files:
            path = f if os.path.isabs(f) or not args.dir else os.path.join(args.dir, f)
            if not os.path.exists(path):
                print('MISS ', path)
                fail += 1
                continue
            base = os.path.basename(f)
            target = renames.get(base, base)
            if target in have:
                print('SKIP ', target)
                skip += 1
                continue
            try:
                r = upload_one(path, token, target_name=target if target != base else None)
                good = r.get('code') == 1
                print(('OK   ' if good else 'FAIL ') + target + ' ' + str(r.get('msg', ''))[:80])
                ok, fail = (ok + 1, fail) if good else (ok, fail + 1)
            except Exception as e:
                print('ERROR', target, e)
                fail += 1
        print(f'完成: 上传 {ok} / 跳过 {skip} / 失败 {fail}')
    elif args.cmd == 'products':
        rows = products(token)
        print('商品总数', len(rows))
        for it in sorted(rows, key=lambda x: x['id']):
            print(f"  {it['id']:<4} tab={str(it.get('tab_id')):<3} {it['name']}")
    elif args.cmd == 'info':
        d = info(args.id, token)
        print(json.dumps({k: d.get(k) for k in
                          ['id', 'name', 'tab_id', 'stock', 'status', 'price',
                           'product_type', 'image', 'images', 'introduce', 'detail']},
                         ensure_ascii=False, indent=1)[:6000])
    elif args.cmd == 'add':
        add(load_cfg(args.config), token, args.dry_run)
    elif args.cmd == 'verify':
        ok = verify(load_cfg(args.config), token)
        sys.exit(0 if ok else 1)
    elif args.cmd == 'edit-intro':
        files = args.set_files or args.append
        if not files:
            raise SystemExit('需指定 --append 或 --set')
        edit_intro(args.id, token, files, 'set' if args.set_files else 'append', args.cover)
    elif args.cmd == 'del':
        del_product(args.id, token)


if __name__ == '__main__':
    main()
