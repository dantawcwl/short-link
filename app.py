import sqlite3
import random
from flask import Flask, request, jsonify, redirect, render_template_string

app = Flask(__name__)

# ---------- 1. 初始化数据库（SQLite） ----------
def init_db():
    conn = sqlite3.connect('urls.db')
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS urls (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            long_url TEXT NOT NULL,
            short_code TEXT UNIQUE,   -- 去掉 NOT NULL，允许先为空
            visits INTEGER DEFAULT 0
        )
    ''')
    conn.commit()
    conn.close()

# ---------- 2. Base62 编码算法（将数字ID转为短码） ----------
def encode_base62(num):
    chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    if num == 0:
        return chars[0]
    result = []
    while num > 0:
        result.append(chars[num % 62])
        num //= 62
    return ''.join(reversed(result))

# ---------- 3. 首页（前端界面） ----------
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
        <input type="url" id="longUrl" placeholder="https://github.com/dantawcwl/..." style="width: 70%;">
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

# ---------- 4. 核心接口：接收长链接，返回短链接 ----------
@app.route('/shorten', methods=['POST'])
def shorten():
    data = request.get_json()
    long_url = data.get('url')

    if not long_url:
        return jsonify({'error': '缺少 url 参数'}), 400

    conn = sqlite3.connect('urls.db')
    c = conn.cursor()

    # 先插入一条记录，short_code 暂时设为 NULL
    c.execute('INSERT INTO urls (long_url, short_code) VALUES (?, ?)', (long_url, None))
    conn.commit()
    url_id = c.lastrowid

    # 生成短码
    short_code = encode_base62(url_id)

    # 更新短码
    c.execute('UPDATE urls SET short_code = ? WHERE id = ?', (short_code, url_id))
    conn.commit()
    conn.close()

    short_url = f'http://127.0.0.1:5000/{short_code}'
    return jsonify({'short_url': short_url, 'short_code': short_code})

# ---------- 5. 跳转接口：访问短码 -> 302 重定向到原链接 ----------
@app.route('/<short_code>')
def redirect_to_long(short_code):
    conn = sqlite3.connect('urls.db')
    c = conn.cursor()
    c.execute('SELECT long_url, visits FROM urls WHERE short_code = ?', (short_code,))
    row = c.fetchone()

    if row is None:
        conn.close()
        return '短链接不存在 ❌', 404

    long_url, visits = row
    c.execute('UPDATE urls SET visits = visits + 1 WHERE short_code = ?', (short_code,))
    conn.commit()
    conn.close()

    return redirect(long_url)

# ---------- 6. 启动服务 ----------
if __name__ == '__main__':
    init_db()
    print('🚀 服务已启动：http://127.0.0.1:5000')
    app.run(debug=True)