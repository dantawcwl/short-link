import sqlite3
import redis
from flask import Flask, request, jsonify, redirect, render_template_string
import os

app = Flask(__name__)

# ---------- 连接 Redis（从环境变量读取，默认本地） ----------
redis_client = redis.Redis(
    host=os.getenv('REDIS_HOST', 'localhost'),
    port=6379,
    decode_responses=True
)

# ---------- 初始化 SQLite ----------
def init_db():
    conn = sqlite3.connect('urls.db')
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS urls (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            long_url TEXT NOT NULL,
            short_code TEXT UNIQUE,
            visits INTEGER DEFAULT 0
        )
    ''')
    conn.commit()
    conn.close()

# ---------- Base62 编码 ----------
def encode_base62(num):
    chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    if num == 0:
        return chars[0]
    result = []
    while num > 0:
        result.append(chars[num % 62])
        num //= 62
    return ''.join(reversed(result))

# ---------- 首页 ----------
@app.route('/')
def index():
    html_content = '''
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <title>🔗 短链接生成器</title>
        <style>
            body { font-family: system-ui; max-width: 600px; margin: 80px auto; padding: 20px; }
            input { width: 70%; padding: 12px; font-size: 16px; border: 1px solid #ddd; border-radius: 8px; }
            button { padding: 12px 24px; background: #2d7aff; color: white; border: none; border-radius: 8px; font-size: 16px; cursor: pointer; }
            .result { margin-top: 20px; padding: 16px; background: #f0f7ff; border-radius: 8px; }
        </style>
    </head>
    <body>
        <h1>🔗 短链接生成器</h1>
        <p>输入长网址，一键生成短链接</p>
        <input type="url" id="longUrl" placeholder="https://github.com/dantawcw1/..." style="width: 70%;">
        <button onclick="shorten()">生成</button>
        <div class="result" id="result"></div>

        <script>
            function shorten() {
                const url = document.getElementById('longUrl').value;
                if (!url) return alert('请输入网址');
                document.getElementById('result').innerHTML = '⏳ 生成中...';

                fetch('/shorten', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ url: url })
                })
                .then(res => res.json())
                .then(data => {
                    if (data.short_url) {
                        document.getElementById('result').innerHTML = 
                            '✅ 短链接：<a href="' + data.short_url + '" target="_blank">' + data.short_url + '</a>';
                    } else {
                        document.getElementById('result').innerHTML = '❌ 生成失败，请检查链接';
                    }
                })
                .catch(() => {
                    document.getElementById('result').innerHTML = '❌ 网络错误，请确保 Flask 服务已启动';
                });
            }
        </script>
    </body>
    </html>
    '''
    return render_template_string(html_content)

# ---------- 生成短链 ----------
@app.route('/shorten', methods=['POST'])
def shorten():
    data = request.get_json()
    long_url = data.get('url')
    if not long_url:
        return jsonify({'error': '缺少 url'}), 400

    conn = sqlite3.connect('urls.db')
    c = conn.cursor()
    c.execute('INSERT INTO urls (long_url, short_code) VALUES (?, ?)', (long_url, None))
    conn.commit()
    url_id = c.lastrowid
    short_code = encode_base62(url_id)
    c.execute('UPDATE urls SET short_code = ? WHERE id = ?', (short_code, url_id))
    conn.commit()
    conn.close()

    # 写入 Redis（如果 Redis 未启动，忽略异常）
    try:
        redis_client.setex(f'short:{short_code}', 604800, long_url)
    except redis.ConnectionError:
        pass

    short_url = f'http://{request.host}/{short_code}'
    return jsonify({'short_url': short_url, 'short_code': short_code})

# ---------- 跳转 ----------
@app.route('/<short_code>')
def redirect_to_long(short_code):
    # 1. 查 Redis
    try:
        long_url = redis_client.get(f'short:{short_code}')
    except redis.ConnectionError:
        long_url = None
    if long_url:
        return redirect(long_url)

    # 2. Redis 未命中，查 SQLite
    conn = sqlite3.connect('urls.db')
    c = conn.cursor()
    c.execute('SELECT long_url, visits FROM urls WHERE short_code = ?', (short_code,))
    row = c.fetchone()
    if not row:
        conn.close()
        return '短链接不存在', 404
    long_url, visits = row
    c.execute('UPDATE urls SET visits = visits + 1 WHERE short_code = ?', (short_code,))
    conn.commit()
    conn.close()

    # 回写 Redis（忽略异常）
    try:
        redis_client.setex(f'short:{short_code}', 604800, long_url)
    except redis.ConnectionError:
        pass
    return redirect(long_url)

# ---------- 启动 ----------
if __name__ == '__main__':
    init_db()
    app.run(host='0.0.0.0', port=5000, debug=True)