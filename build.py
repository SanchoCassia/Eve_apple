#!/usr/bin/env python3
"""
build.py — 从 content/ 里的 Markdown 文件生成独立页面
用法：python build.py
生成：index.html + books.html + films.html + tv.html + photos.html
"""

import os, re, json, urllib.parse
from pathlib import Path

BASE = Path(__file__).resolve().parent
CONTENT = BASE / 'content'
TEMPLATES = BASE / 'templates'

# 分类配置
CATEGORIES = {
    'books': {'icon': '📖', 'title': '书', 'file': 'books.html'},
    'films': {'icon': '🎬', 'title': '电影', 'file': 'films.html'},
    'tv':    {'icon': '📺', 'title': '电视', 'file': 'tv.html'},
    'photos':{'icon': '📷', 'title': '照片', 'file': 'photos.html'},
}

# 依赖
try:
    import yaml
except ImportError:
    yaml = None


def parse_frontmatter(text):
    """解析 YAML frontmatter"""
    text = text.strip()
    meta = {}
    body = text
    if text.startswith('---'):
        parts = text.split('---', 2)
        if len(parts) >= 3:
            fm_text = parts[1].strip()
            body = parts[2].strip()
            if yaml:
                meta = yaml.safe_load(fm_text) or {}
            else:
                # 无 PyYAML 时的兜底解析：必须同时支持
                #   tags: [a, b]        （行内列表）
                #   excerpts:           （多行列表）
                #     - "第一句"
                cur_list_key = None
                for line in fm_text.split('\n'):
                    if not line.strip():
                        continue
                    stripped = line.strip()
                    # 列表项
                    if stripped.startswith('- ') and cur_list_key:
                        meta[cur_list_key].append(stripped[2:].strip().strip('"\''))
                        continue
                    # 只认顶格 key，避免把正文里的冒号误当字段
                    if line[:1] in (' ', '\t') or ':' not in line:
                        continue
                    k, v = line.split(':', 1)
                    k = k.strip()
                    v = v.strip()
                    if v == '':
                        cur_list_key = k
                        meta[k] = []
                        continue
                    cur_list_key = None
                    v = v.strip('"\'')
                    if k == 'tags' and v.startswith('[') and v.endswith(']'):
                        meta[k] = [t.strip().strip('"\'') for t in v[1:-1].split(',') if t.strip()]
                    elif k == 'rating':
                        try: meta[k] = int(v)
                        except: meta[k] = 0
                    else:
                        meta[k] = v
    return meta, body


def esc(s):
    """HTML 转义"""
    if not isinstance(s, str):
        s = str(s)
    return (s.replace('&', '&amp;').replace('<', '&lt;')
             .replace('>', '&gt;').replace('"', '&quot;'))


def stars_html(n):
    n = int(n)
    filled = '★' * n
    empty  = '☆' * (5 - n)
    return f'<span class="card-rating">{filled}{empty}</span>'


def truncate(text, n=120):
    text = re.sub(r'<[^>]+>', '', text).strip()
    return text[:n].rstrip() + '…' if len(text) > n else text


def write_atomic(path, text):
    """原子写入：先写 .tmp 再 os.replace。
    重建时页面会被并发访问，直接 write_text 会让访问者读到半截文件（乱码/截断）。"""
    path = Path(path)
    tmp = path.with_name(path.name + '.tmp')
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(text)
    os.replace(tmp, path)


def md_files_by_added(cat_dir):
    """按 frontmatter 的 added（添加时间）倒序 —— 最新添加的排最前。
    没有 added 的（老数据）排到最后，彼此按标题排序。"""
    files = [f for f in cat_dir.iterdir() if f.suffix.lower() in ('.md', '.markdown')]

    def key(f):
        meta, _ = parse_frontmatter(f.read_text('utf-8'))
        return (str(meta.get('added', '') or ''), str(meta.get('title', f.stem)))

    return sorted(files, key=key, reverse=True)


def collect_cards(category):
    """扫描 content/{category}/ → 卡片 HTML 列表"""
    cards = []
    cat_dir = CONTENT / category
    if not cat_dir.exists():
        return cards
    for f in md_files_by_added(cat_dir):
        if f.suffix.lower() not in ('.md', '.markdown'):
            continue
        meta, body = parse_frontmatter(f.read_text('utf-8'))
        title = meta.get('title', f.stem)
        author = meta.get('author', meta.get('director', ''))
        date = meta.get('date', '')
        rating = meta.get('rating', 0)
        tags = meta.get('tags', [])
        desc = esc(body)

        t = f'<a class="card has-detail" href="{category}/' + urllib.parse.quote(f.stem) + '.html">'
        t += f'<div class="card-title">{esc(title)}</div>'
        t += f'<div class="card-meta">{esc(author)}{" · " + str(date) if author and date else (str(date) if date else "")}</div>'
        if desc:
            t += f'<div class="card-desc">{esc(desc)}</div>'
        if rating:
            t += stars_html(rating)
        if tags:
            t += '<div class="card-tags">' + ''.join(f'<span class="tag">{esc(str(t))}</span>' for t in tags) + '</div>'
        t += '</a>'
        cards.append(t)
    return cards


def collect_books_grouped():
    """扫描 content/books/ → 按 status 分组返回 HTML（分组标题带「新增」，卡片标题右侧带「详情」）"""
    groups = {'read': [], 'want': []}
    cat_dir = CONTENT / 'books'
    if not cat_dir.exists():
        groups = {'read': [], 'want': []}

    if cat_dir.exists():
        for f in md_files_by_added(cat_dir):
            if f.suffix.lower() not in ('.md', '.markdown'):
                continue
            meta, body = parse_frontmatter(f.read_text('utf-8'))
            status = meta.get('status', 'read')
            title = meta.get('title', f.stem)
            author = meta.get('author', '')
            date = meta.get('date', '')
            rating = meta.get('rating', 0)
            tags = meta.get('tags', [])
            rec = meta.get('recommend', '')
            desc = esc(body)

            link = 'books/' + urllib.parse.quote(f.stem) + '.html'
            meta_txt = author + (' · ' + str(date) if author and date else (str(date) if date else ''))
            if status == 'want':
                # 想看的书：卡片保留推荐原因等信息，便于挑选
                card = f'<a class="card has-detail" href="{link}">'
                card += f'<div class="card-title">{esc(title)}</div>'
                if meta_txt:
                    card += f'<div class="card-meta">{esc(meta_txt)}</div>'
                if rec:
                    card += f'<div class="card-recommend"><span class="rec-label">推荐原因</span>{esc(rec)}</div>'
                if body.strip():
                    card += f'<div class="card-desc">{esc(body)}</div>'
                card += '</a>'
                groups['want'].append(card)
            else:
                # 看过的书：外面只露书名 + 作者，读后感/摘抄都在详情页里收起
                card = f'<a class="card has-detail card-simple" href="{link}">'
                card += f'<div class="card-title">{esc(title)}</div>'
                if author:
                    card += f'<div class="card-meta">{esc(author)}</div>'
                card += '</a>'
                groups['read'].append(card)

    # 生成带二级标题的 HTML（两个分组标题始终显示，便于随时新增）
    parts = []
    total = 0
    for key, label in [('read', '看过的书'), ('want', '想看的书')]:
        items = groups[key]
        parts.append(
            '<h2 class="section-subtitle">'
            f'<span class="sub-left">{label}<span class="badge">{len(items)}</span></span>'
            f'<button class="add-btn" type="button" onclick="openAdd(\'{key}\')">＋ 新增</button>'
            '</h2>'
        )
        if items:
            parts.append('<div class="card-grid">\n' + '\n'.join(items) + '\n</div>')
        else:
            parts.append('<div class="empty-hint">还没有。</div>')
        total += len(items)

    return '\n'.join(parts), total


def generate_book_detail_pages():
    """为每本书生成 books/<slug>.html 详情页"""
    cat_dir = CONTENT / 'books'
    out_dir = BASE / 'books'
    tmpl_path = TEMPLATES / 'book_detail.html'
    if not cat_dir.exists() or not tmpl_path.exists():
        return 0
    tmpl = tmpl_path.read_text('utf-8')
    out_dir.mkdir(exist_ok=True)
    n = 0
    for f in sorted(cat_dir.iterdir()):
        if f.suffix.lower() not in ('.md', '.markdown'):
            continue
        meta, body = parse_frontmatter(f.read_text('utf-8'))
        title = meta.get('title', f.stem)
        author = meta.get('author', '')
        date = meta.get('date') or str(meta.get('added', '') or '')[:10]
        rating = meta.get('rating', 0)
        tags = meta.get('tags', [])
        rec = meta.get('recommend', '')
        excerpts = meta.get('excerpts', [])
        status = meta.get('status', 'read')

        meta_bits = []
        if author:
            meta_bits.append(f'<span>{esc(author)}</span>')
        if date:
            meta_bits.append(f'<span>{esc(str(date))}</span>')
        meta_bits.append(f'<span class="chip">{"想看的书" if status == "want" else "看过的书"}</span>')
        if rating:
            meta_bits.append(stars_html(rating).replace('card-rating', 'stars'))

        sections = []
        if rec:
            sections.append(
                '<section><div class="sec-label">推 荐 原 因</div>'
                f'<div class="recommend">{esc(rec)}</div></section>'
            )
        if body.strip():
            paras = [p.strip() for p in re.split(r'\n\s*\n', body.strip()) if p.strip()]
            body_html = ''.join(f'<p>{esc(p).replace(chr(10), "<br>")}</p>' for p in paras)
            sections.append(
                '<details class="fold"><summary>读 后 感</summary>'
                f'<div class="body">{body_html}</div></details>'
            )
        if excerpts:
            lis = ''.join(f'<li>{esc(ex)}</li>' for ex in excerpts)
            sections.append(
                f'<details class="fold"><summary>摘 抄'
                f'<span class="fold-count">{len(excerpts)}</span></summary>'
                f'<ol class="excerpts">{lis}</ol></details>'
            )
        if tags:
            sections.append(
                '<div class="tags">' + ''.join(f'<span class="tag">{esc(str(t))}</span>' for t in tags) + '</div>'
            )
        if not sections:
            sections.append('<section><div class="empty-hint">还没有写内容。</div></section>')

        html = tmpl.replace('__BOOK_TITLE__', esc(title))
        html = html.replace('__BOOK_META__', ''.join(meta_bits))
        html = html.replace('__BOOK_SECTIONS__', '\n'.join(sections))
        html = html.replace('__BOOK_SLUG__', json.dumps(f.stem, ensure_ascii=False))
        write_atomic(out_dir / f'{f.stem}.html', html)
        n += 1
    return n


def generate_item_detail_pages(category):
    """为电影/电视的每条记录生成 <category>/<slug>.html 详情页（页内可编辑/删除）"""
    cat_dir = CONTENT / category
    out_dir = BASE / category
    tmpl_path = TEMPLATES / 'item_detail.html'
    if not cat_dir.exists() or not tmpl_path.exists():
        return 0
    tmpl = tmpl_path.read_text('utf-8')
    out_dir.mkdir(exist_ok=True)
    n = 0
    for f in sorted(cat_dir.iterdir()):
        if f.suffix.lower() not in ('.md', '.markdown'):
            continue
        meta, body = parse_frontmatter(f.read_text('utf-8'))
        title = meta.get('title', f.stem)
        director = meta.get('director', meta.get('author', ''))
        date = meta.get('date') or str(meta.get('added', '') or '')[:10]
        rating = meta.get('rating', 0)
        tags = meta.get('tags', [])

        meta_bits = []
        if director:
            meta_bits.append(f'<span>{esc(director)}</span>')
        if date:
            meta_bits.append(f'<span>{esc(str(date))}</span>')
        if rating:
            meta_bits.append(stars_html(rating).replace('card-rating', 'stars'))

        sections = []
        if body.strip():
            paras = [p.strip() for p in re.split(r'\n\s*\n', body.strip()) if p.strip()]
            body_html = ''.join(f'<p>{esc(p).replace(chr(10), "<br>")}</p>' for p in paras)
            sections.append(f'<section><div class="body">{body_html}</div></section>')
        if tags:
            sections.append('<div class="tags">' + ''.join(
                f'<span class="tag">{esc(str(t))}</span>' for t in tags) + '</div>')
        if not sections:
            sections.append('<section><div class="empty-hint">还没有写内容。</div></section>')

        html = tmpl.replace('__ITEM_TITLE__', esc(title))
        html = html.replace('__ITEM_META__', ''.join(meta_bits))
        html = html.replace('__ITEM_SECTIONS__', '\n'.join(sections))
        html = html.replace('__ITEM_SLUG__', json.dumps(f.stem, ensure_ascii=False))
        html = html.replace('__ITEM_CAT__', json.dumps(category))
        html = html.replace('__ITEM_LABEL__', CATEGORIES[category]['title'])
        write_atomic(out_dir / f'{f.stem}.html', html)
        n += 1
    return n


def generate_photo_detail_pages():
    """为每张照片生成 photos/<slug>.html 详情页"""
    cat_dir = CONTENT / 'photos'
    out_dir = BASE / 'photos'
    tmpl_path = TEMPLATES / 'photo_detail.html'
    if not cat_dir.exists() or not tmpl_path.exists():
        return 0
    tmpl = tmpl_path.read_text('utf-8')
    out_dir.mkdir(exist_ok=True)
    n = 0
    for f in sorted(cat_dir.iterdir()):
        if f.suffix.lower() not in ('.md', '.markdown'):
            continue
        meta, body = parse_frontmatter(f.read_text('utf-8'))
        title = meta.get('title', f.stem)
        file = meta.get('file', '')
        date = meta.get('date') or str(meta.get('added', '') or '')[:10]

        img = ''
        if file:
            src = file if re.match(r'^(https?:)?/', file) else '../' + file
            img = f'<img src="{esc(src)}" alt="{esc(title)}">'

        meta_bits = []
        if date:
            meta_bits.append(f'<span>{esc(str(date))}</span>')

        html = tmpl.replace('__PHOTO_TITLE__', esc(title))
        html = html.replace('__PHOTO_META__', ''.join(meta_bits))
        html = html.replace('__PHOTO_IMG__', img or '<div class="no-img">还没有图片</div>')
        html = html.replace('__PHOTO_DESC__', esc(body).replace('\n', '<br>') if body.strip() else '')
        html = html.replace('__PHOTO_SLUG__', json.dumps(f.stem, ensure_ascii=False))
        write_atomic(out_dir / f'{f.stem}.html', html)
        n += 1
    return n


def collect_photos():
    """扫描 content/photos/ → 照片网格 HTML"""
    cells = []
    cat_dir = CONTENT / 'photos'
    if not cat_dir.exists():
        return cells
    for f in md_files_by_added(cat_dir):
        if f.suffix.lower() not in ('.md', '.markdown'):
            continue
        meta, body = parse_frontmatter(f.read_text('utf-8'))
        title = meta.get('title', f.stem)
        file = meta.get('file', '')

        desc = truncate(body, 60) if body else ''
        link = 'photos/' + urllib.parse.quote(f.stem) + '.html'

        if file and (BASE / file).exists():
            cells.append(f'''<a class="photo-item" href="{link}">
              <img src="{esc(file)}" alt="{esc(title)}">
              <div class="photo-label">{esc(title)}</div>
            </a>''')
        else:
            cells.append(f'<a class="photo-empty" href="{link}">{esc(title)}</a>')
    return cells


def generate_category_page(category_key, cards, prebuilt_html=None, prebuilt_count=0):
    """从模板生成分类页面"""
    if prebuilt_html is not None:
        cards_html = prebuilt_html
        count_text = f'共 {prebuilt_count} 条'
    elif not cards:
        cards_html = '<div class="empty-state">还没有记录。</div>'
        count_text = '0 条'
    else:
        count_text = f'共 {len(cards)} 条'
        if category_key == 'photos':
            cards_html = '<div class="photo-grid">\n' + '\n'.join(cards) + '\n</div>'
        else:
            cards_html = '<div class="card-grid">\n' + '\n'.join(cards) + '\n</div>'
    cat = CATEGORIES[category_key]

    tmpl_path = TEMPLATES / 'category.html'
    if not tmpl_path.exists():
        print(f'⚠ 模板文件不存在: {tmpl_path}')
        return

    html = tmpl_path.read_text('utf-8')
    html = html.replace('__CATEGORY__', category_key)
    html = html.replace('__TITLE__', cat['title'])
    html = html.replace('__HEADER_ICON__', cat['icon'])
    html = html.replace('__HEADER_TITLE__', cat['title'])
    html = html.replace('__HEADER_COUNT__', count_text)
    html = html.replace('__CONTENT__', cards_html)
    page_add = '' if category_key == 'books' else (
        f'<button class="add-btn" type="button" onclick="openAdd(\'{category_key}\')">＋ 新增</button>'
    )
    html = html.replace('__PAGE_ADD__', page_add)

    output_path = BASE / cat['file']
    write_atomic(output_path, html)
    return cat['file']


def generate_homepage():
    """更新首页的记录数（首页本身不动，只更新 footer）"""
    total = 0
    for cat_key in CATEGORIES:
        cat_dir = CONTENT / cat_key
        if cat_dir.exists():
            total += sum(1 for f in cat_dir.iterdir()
                         if f.suffix.lower() in ('.md', '.markdown'))
    return total


def generate_total_json(total):
    """生成总数 JSON 供首页 footer 调用"""
    import json
    (BASE / 'api').mkdir(exist_ok=True)
    write_atomic(BASE / 'api' / 'total', json.dumps({'total': total}, ensure_ascii=False))
    # 也做一份在根目录方便
    write_atomic(BASE / 'total.json', json.dumps({'total': total}, ensure_ascii=False))


def clean_orphan_details(cat_key):
    """删除已没有对应 .md 的详情页（条目删除后残留的孤儿 HTML）"""
    out_dir = BASE / cat_key
    src_dir = CONTENT / cat_key
    if not out_dir.exists():
        return 0
    stems = {f.stem for f in src_dir.glob('*.md')} if src_dir.exists() else set()
    removed = 0
    for h in out_dir.glob('*.html'):
        if h.stem not in stems:
            h.unlink()
            removed += 1
    return removed


def generate_search_index():
    """生成全站检索索引 search-index.json（书名/作者/日期/摘要，跨四个分类）"""
    items = []
    for cat_key, label in [('books', '书'), ('films', '电影'), ('tv', '电视'), ('photos', '照片')]:
        d = CONTENT / cat_key
        if not d.exists():
            continue
        for f in md_files_by_added(d):
            meta, body = parse_frontmatter(f.read_text('utf-8'))
            added = str(meta.get('added', '') or '')
            date = str(meta.get('date') or (added[:10] if added else ''))
            items.append({
                'cat': label,
                'catKey': cat_key,
                'title': str(meta.get('title', f.stem)),
                'author': str(meta.get('author') or meta.get('director') or ''),
                'date': date,
                'status': str(meta.get('status', '')),
                'desc': truncate(body, 80),
                'url': f'{cat_key}/' + urllib.parse.quote(f.stem) + '.html',
            })
    write_atomic(BASE / 'search-index.json', json.dumps(items, ensure_ascii=False, indent=0))
    return len(items)


def build():
    print('📦 构建个人网站...')
    total = 0

    for cat_key in CATEGORIES:
        if cat_key == 'books':
            html, count = collect_books_grouped()
            file_name = generate_category_page(cat_key, None, prebuilt_html=html, prebuilt_count=count)
            details = generate_book_detail_pages()
            print(f'   📄 书详情页: {details} 个 → books/')
        elif cat_key == 'photos':
            items = collect_photos()
            file_name = generate_category_page(cat_key, items)
            count = len(items)
            details = generate_photo_detail_pages()
            print(f'   📄 照片详情页: {details} 个 → photos/')
        else:
            items = collect_cards(cat_key)
            file_name = generate_category_page(cat_key, items)
            count = len(items)
            details = generate_item_detail_pages(cat_key)
            print(f'   📄 {cat_key} 详情页: {details} 个 → {cat_key}/')
        total += count
        icon = CATEGORIES[cat_key]['icon']
        actual_count = count
        print(f'   {icon} {cat_key}: {actual_count} 条 → {file_name}')

        orphans = clean_orphan_details(cat_key)
        if orphans:
            print(f'   🧹 {cat_key}: 清理孤儿详情页 {orphans} 个')

    generate_total_json(total)
    n_index = generate_search_index()
    print(f'   🔍 检索索引: {n_index} 条 → search-index.json')
    print(f'   共 {total} 条记录')
    print('✅ 完成！')


if __name__ == '__main__':
    build()
