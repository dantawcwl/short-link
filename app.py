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

# ---------- 首页（与之前相同） ----------
@app.route('/')
def index():
    # 保持你之前的 HTML 页面，不重复贴了，可以复制原版
    return render_template_string('...')  # 建议从原文件复制

# ---------- 生成短链（写入 SQLite + Redis） ----------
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

    # 写入 Redis（过期时间 7 天，可选）
    redis_client.setex(f'short:{short_code}', 604800, long_url)

    short_url = f'http://{request.host}/{short_code}'
    return jsonify({'short_url': short_url, 'short_code': short_code})

# ---------- 跳转（先查 Redis，再查 SQLite） ----------
@app.route('/<short_code>')
def redirect_to_long(short_code):
    # 1. 查 Redis
    long_url = redis_client.get(f'short:{short_code}')
    if long_url:
        # 异步增加访问次数（可做，先跳过）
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

    # 回写 Redis（下次直接命中）
    redis_client.setex(f'short:{short_code}', 604800, long_url)
    return redirect(long_url)

# ---------- 启动 ----------
if __name__ == '__main__':
    init_db()
    app.run(host='0.0.0.0', port=5000, debug=True)