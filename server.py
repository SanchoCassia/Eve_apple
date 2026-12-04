#!/usr/bin/env python3
"""
server.py — 本地管理服务器
用法：python server.py
访问 http://localhost:8080  看网站
访问 http://localhost:8080/admin  编辑内容
"""

import http.server
import json, os, subprocess, urllib.parse, base64, uuid, mimetypes
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
CONTENT = BASE / 'content'
UPLOADS = BASE / 'uploads' / 'photos'
PORT = int(os.environ.get('PORT', 8080))


# ── 工具函数 ──

def esc_md(s):
    """把用户输入里的 frontmatter 分隔符转义"""
    if not isinstance(s, str):
        s = str(s)
    return s.replace('---', '\\---')


def list_entries(category):
    """列出某分类下的所有 .md 文件"""
    cat_dir = CONTENT / category
    if not cat_dir.exists():
        return []
    entries = []
    for f in sorted(cat_dir.iterdir(), reverse=True):
        if f.suffix.lower() in ('.md', '.markdown'):
            meta, body = parse_frontmatter(f.read_text('utf-8'))
            entries.append({
                'slug': f.stem,
                'title': meta.get('title', f.stem),
                'date': meta.get('date', ''),
                'author': meta.get('author', meta.get('director', '')),
                'rating': meta.get('rating', 0),
                'status': meta.get('status', ''),
                'recommend': meta.get('recommend', ''),
                'added': meta.get('added', ''),
                'excerpts': meta.get('excerpts', []),
                'tags': meta.get('tags', []),
                'type': meta.get('type', ''),
                'file': meta.get('file', ''),
                'body': body[:100] + ('…' if len(body) > 100 else ''),
            })
    return entries


def get_entry(category, slug):
    """获取单篇文章"""
    f = CONTENT / category / f'{slug}.md'
    if not f.exists():
        return None
    meta, body = parse_frontmatter(f.read_text('utf-8'))
    return {
        'slug': slug,
        'title': meta.get('title', slug),
        'date': meta.get('date', ''),
        'author': meta.get('author', ''),
        'director': meta.get('director', ''),
        'rating': meta.get('rating', 0),
        'status': meta.get('status', 'read'),
        'recommend': meta.get('recommend', ''),
        'added': meta.get('added', ''),
        'excerpts': meta.get('excerpts', []),
        'tags': meta.get('tags', []),
        'type': meta.get('type', ''),
        'file': meta.get('file', ''),
        'body': body,
    }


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
            lines = fm_text.split('\n')
            i = 0
            while i < len(lines):
                line = lines[i]
                stripped = line.strip()
                if ':' in stripped:
                    k, v = stripped.split(':', 1)
                    k = k.strip()
                    v = v.strip()
                    # 多行列表格式 (excerpts: 后面跟着 - "xxx")
                    if v == '' and i + 1 < len(lines) and lines[i+1].strip().startswith('- '):
                        items = []
                        i += 1
                        while i < len(lines) and lines[i].strip().startswith('- '):
                            item = lines[i].strip()[2:].strip().strip('"\'')
                            items.append(item)
                            i += 1
                        meta[k] = items
                        continue
                    else:
                        v = v.strip('"\'')
                        if k in ('tags',) and v:
                            if v.startswith('[') and v.endswith(']'):
                                meta[k] = [t.strip().strip('"\'') for t in v[1:-1].split(',') if t.strip()]
                            else:
                                meta[k] = [v]
                        elif k == 'rating':
                            try:
                                meta[k] = int(v)
                            except ValueError:
                                meta[k] = 0
                        else:
                            meta[k] = v
                i += 1
    return meta, body


def _scalar(v):
    """把值写成 YAML 安全的一行标量（必要时加引号，换行折成空格）"""
    s = str(v).replace('\r', '').replace('\n', ' ').strip()
    if not s:
        return ''
    need_quote = any(c in s for c in ':#"\'') or s[0] in '-*&!%@`[]{}>' or s != s.strip()
    if need_quote:
        return '"' + s.replace('\\', '\\\\').replace('"', '\\"') + '"'
    return s


def build_frontmatter(data):
    """从 data dict 生成 frontmatter + body"""
    lines = ['---']
    for key in ['title', 'author', 'director', 'date', 'status', 'type', 'file', 'recommend', 'added']:
        val = _scalar(data.get(key, ''))
        if val:
            lines.append(f'{key}: {val}')
    rating = data.get('rating', 0)
    if rating:
        lines.append(f'rating: {int(rating)}')
    tags = data.get('tags', [])
    if tags and isinstance(tags, list):
        tag_str = ', '.join(f'"{t}"' for t in tags if t.strip())
        if tag_str:
            lines.append(f'tags: [{tag_str}]')
    elif tags and isinstance(tags, str) and tags.strip():
        lines.append(f'tags: [{tags}]')
    excerpts = data.get('excerpts', [])
    if excerpts and isinstance(excerpts, list):
        lines.append('excerpts:')
        for ex in excerpts:
            if ex.strip():
                lines.append(f'  - "{esc_md(ex.strip())}"')
    lines.append('---')
    lines.append('')
    lines.append(data.get('body', ''))
    return '\n'.join(lines)


def save_entry(category, slug, data):
    """保存文章到 .md 文件"""
    cat_dir = CONTENT / category
    cat_dir.mkdir(parents=True, exist_ok=True)
    content = build_frontmatter(data)
    f = cat_dir / f'{slug}.md'
    f.write_text(content, 'utf-8')
    return True


def delete_entry(category, slug):
    """删除文章（照片会顺手删掉对应图片文件）"""
    f = CONTENT / category / f'{slug}.md'
    if not f.exists():
        return False
    if category == 'photos':
        try:
            meta, _ = parse_frontmatter(f.read_text('utf-8'))
            fp = str(meta.get('file', '') or '')
            if fp.startswith('uploads/'):
                img = BASE / fp
                if img.is_file():
                    img.unlink()
        except Exception:
            pass
    f.unlink()
    return True


def run_build():
    """运行 build.py"""
    try:
        result = subprocess.run(
            ['python', str(BASE / 'build.py')],
            capture_output=True, text=True, cwd=BASE,
            timeout=30
        )
        return result.stdout + result.stderr
    except subprocess.TimeoutExpired:
        return '构建超时（30秒）'
    except Exception as e:
        return f'构建失败: {e}'


def _set_remote(url):
    """设置 origin 远程地址（不存在时自动添加）"""
    r = subprocess.run(['git', 'remote', 'set-url', 'origin', url],
                       capture_output=True, text=True, cwd=BASE, timeout=10)
    if r.returncode != 0:
        subprocess.run(['git', 'remote', 'add', 'origin', url],
                       capture_output=True, text=True, cwd=BASE, timeout=10)


def git_push():
    """自动提交并推送到 GitHub"""
    try:
        # 确保 git 身份（Render 等云环境可能没配）
        subprocess.run(['git', 'config', 'user.email', 'bot@eve-apple.local'],
                       capture_output=True, text=True, cwd=BASE, timeout=10)
        subprocess.run(['git', 'config', 'user.name', 'sancho-bot'],
                       capture_output=True, text=True, cwd=BASE, timeout=10)

        # Render 常以 detached HEAD 运行：此时提交不会落到任何分支，
        # `git push origin main` 会变成「Everything up-to-date」并返回 0，
        # 看起来成功但实际什么都没推。先归到 main 分支。
        head_ref = subprocess.run(['git', 'rev-parse', '--abbrev-ref', 'HEAD'],
                                  capture_output=True, text=True, cwd=BASE, timeout=10).stdout.strip()
        if head_ref == 'HEAD':
            subprocess.run(['git', 'checkout', '-B', 'main'],
                           capture_output=True, text=True, cwd=BASE, timeout=30)

        # 添加所有变更
        subprocess.run(['git', 'add', '-A'], capture_output=True, text=True, cwd=BASE, timeout=10)

        token = os.environ.get('GITHUB_TOKEN', '')
        plain_url = 'https://github.com/SanchoCassia/Eve_apple.git'
        if not token:
            return '⚠ 未设置 GITHUB_TOKEN，内容无法持久化'

        # 没有变更就跳过
        r2 = subprocess.run(['git', 'diff', '--cached', '--quiet'], capture_output=True, cwd=BASE, timeout=10)
        if r2.returncode == 0:
            return '没有新变更，跳过推送'

        r3 = subprocess.run(['git', 'commit', '-m', 'auto: 更新内容'],
                            capture_output=True, text=True, cwd=BASE, timeout=10)
        if r3.returncode != 0:
            return f'⚠ 提交失败: {r3.stderr.strip()[:150]}'

        # 用 token 认证的地址推送
        authed_url = f'https://SanchoCassia:{token}@github.com/SanchoCassia/Eve_apple.git'
        _set_remote(authed_url)

        r4 = subprocess.run(['git', 'push', '-u', 'origin', 'main'],
                            capture_output=True, text=True, cwd=BASE, timeout=90)

        # 推送被拒（远端有更新）→ rebase 后重试
        if r4.returncode != 0 and ('rejected' in r4.stderr or 'non-fast-forward' in r4.stderr or 'fetch first' in r4.stderr):
            subprocess.run(['git', 'pull', '--rebase', 'origin', 'main'],
                           capture_output=True, text=True, cwd=BASE, timeout=90)
            r4 = subprocess.run(['git', 'push', '-u', 'origin', 'main'],
                                capture_output=True, text=True, cwd=BASE, timeout=90)

        # 恢复无 token 的地址（不把 token 留在配置里）
        _set_remote(plain_url)

        # 退出码 0 不等于推送成功（可能 Everything up-to-date），核对远端 SHA
        if r4.returncode == 0:
            local_sha = subprocess.run(['git', 'rev-parse', 'HEAD'],
                                       capture_output=True, text=True, cwd=BASE, timeout=10).stdout.strip()
            _set_remote(authed_url)
            lsr = subprocess.run(['git', 'ls-remote', 'origin', 'refs/heads/main'],
                                 capture_output=True, text=True, cwd=BASE, timeout=60)
            _set_remote(plain_url)
            remote_sha = lsr.stdout.split()[0] if lsr.stdout.strip() else ''
            if remote_sha and remote_sha == local_sha:
                return '✅ 已推送到 GitHub'
            return (f'⚠ 推送未生效（本地 {local_sha[:7] or "?"} / 远端 {remote_sha[:7] or "?"}）'
                    f' {r4.stderr.strip()[:120]}')
        return f'⚠ 推送失败: {r4.stderr.strip()[:200]}'
    except subprocess.TimeoutExpired:
        return '⏱ 推送超时'
    except Exception as e:
        return f'⚠ 推送出错: {e}'


def handle_upload(data):
    """处理图片上传（base64 → 文件）"""
    filename = data.get('filename', 'photo.jpg')
    file_data = data.get('data', '')
    if not file_data:
        return {'error': 'no data'}

    # 从 base64 解码（支持 data:image/xxx;base64, 格式）
    if ',' in file_data:
        file_data = file_data.split(',', 1)[1]

    # 保留原扩展名
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ('.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp'):
        ext = '.jpg'

    # 生成唯一文件名
    unique_name = f'{uuid.uuid4().hex}{ext}'
    UPLOADS.mkdir(parents=True, exist_ok=True)
    save_path = UPLOADS / unique_name

    try:
        raw = base64.b64decode(file_data)
        save_path.write_bytes(raw)
        rel_path = f'uploads/photos/{unique_name}'
        return {'url': rel_path, 'filename': unique_name}
    except Exception as e:
        return {'error': str(e)}


def json_response(data, status=200):
    body = json.dumps(data, ensure_ascii=False).encode('utf-8')
    return http.server.HTTPServer(('', 0), type('', (), {}))  # dummy, won't be used


class AdminHandler(http.server.SimpleHTTPRequestHandler):
    """HTTP 请求处理"""

    # 静态文件显式声明 UTF-8，避免部分移动端浏览器（尤其 iOS PWA）
    # 把中文按 ISO-8859-1 解码成乱码
    extensions_map = dict(http.server.SimpleHTTPRequestHandler.extensions_map)
    extensions_map.update({
        '.html': 'text/html; charset=utf-8',
        '.css': 'text/css; charset=utf-8',
        '.js': 'application/javascript; charset=utf-8',
        '.json': 'application/json; charset=utf-8',
        '.webmanifest': 'application/manifest+json; charset=utf-8',
        '.md': 'text/markdown; charset=utf-8',
        '.svg': 'image/svg+xml; charset=utf-8',
        '.txt': 'text/plain; charset=utf-8',
    })

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(BASE), **kwargs)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)

        # ── API 路由 ──
        if parsed.path == '/api/list':
            category = params.get('category', ['books'])[0]
            entries = list_entries(category)
            self._send_json(entries)

        elif parsed.path == '/api/get':
            category = params.get('category', ['books'])[0]
            slug = params.get('slug', [''])[0]
            if not slug:
                self._send_json({'error': 'missing slug'}, 400)
                return
            entry = get_entry(category, slug)
            if entry:
                self._send_json(entry)
            else:
                self._send_json({'error': 'not found'}, 404)

        elif parsed.path == '/admin':
            # 重定向到 admin.html
            self.send_response(302)
            self.send_header('Location', '/admin.html')
            self.end_headers()

        elif parsed.path == '/api/total':
            total = 0
            for cat in ('books', 'films', 'tv', 'photos'):
                cat_dir = CONTENT / cat
                if cat_dir.exists():
                    total += sum(1 for f in cat_dir.iterdir()
                                if f.suffix.lower() in ('.md', '.markdown'))
            self._send_json({'total': total})

        else:
            # 默认：静态文件
            super().do_GET()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        content_len = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_len).decode('utf-8')
        try:
            data = json.loads(body) if body.strip() else {}
        except json.JSONDecodeError:
            data = {}

        if not data and parsed.path not in ('/api/build', '/api/delete'):
            self._send_json({'error': 'invalid or empty body'}, 400)
            return

        if parsed.path == '/api/save':
            category = data.get('category', 'books')
            slug = data.get('slug', '')
            entry_data = data.get('data', {})
            if not slug:
                # 用 title 作为 slug
                slug = entry_data.get('title', 'untitled').strip()
                # 如果已存在则加数字后缀
                counter = 1
                orig_slug = slug
                while (CONTENT / category / f'{slug}.md').exists():
                    slug = f'{orig_slug}_{counter}'
                    counter += 1
                # 新建：记录添加时间
                entry_data.setdefault('added', datetime.now().strftime('%Y-%m-%dT%H:%M:%S'))
            else:
                # 编辑：沿用原有的 added，没有才补
                existing = get_entry(category, slug) or {}
                entry_data.setdefault(
                    'added',
                    existing.get('added') or datetime.now().strftime('%Y-%m-%dT%H:%M:%S')
                )
            save_entry(category, slug, entry_data)
            self._send_json({'success': True, 'slug': slug})

        elif parsed.path == '/api/delete':
            category = data.get('category', 'books')
            slug = data.get('slug', '')
            ok = delete_entry(category, slug)
            self._send_json({'success': ok})

        elif parsed.path == '/api/build':
            output = run_build()
            push_result = git_push()
            self._send_json({'success': True, 'output': output, 'push': push_result})

        elif parsed.path == '/api/upload':
            result = handle_upload(data)
            if 'error' in result:
                self._send_json({'success': False, 'error': result['error']})
            else:
                self._send_json({'success': True, 'url': result['url']})

        else:
            self._send_json({'error': 'unknown endpoint'}, 404)

    def _send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    print(f'🚀 启动服务器...')
    print(f'   网站地址: http://localhost:{PORT}')
    print(f'   后台管理: http://localhost:{PORT}/admin')
    print(f'   Ctrl+C 停止')
    print()
    server = http.server.HTTPServer(('0.0.0.0', PORT), AdminHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\n⏹ 已停止')
        server.server_close()


if __name__ == '__main__':
    main()
