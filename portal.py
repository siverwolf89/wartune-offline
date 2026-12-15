"""Portal local do Wartune Reborn (thay thế portal PHP).

Chạy:  uv run python portal/portal.py   (a partir da raiz do wartune-server)

Faz o papel de D:/xampp/htdocs/wartune-reborn/portal + cdn + game:
  /                 login/registro + lista de servidores
  /play?server=N    emite play_ticket e mostra a URL do Loading.swf
  /client-config    config.xml do servidor (substitui client-config.php)
  /cdn/*            espelho res134 (ResourcePath)
  /game/*           espelho s134 (site do jogo: client/, xml/, images/)
"""

from __future__ import annotations

import hashlib
import hmac
import html
import os
import secrets
import socket
import sqlite3
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import quote

from aiohttp import ClientSession, web

ROOT = Path(__file__).resolve().parent.parent
CDN_DIR = Path(
    os.environ.get("WARTUNE_CDN_DIR", ROOT.parent.parent / "Wartune Reborn CDN (English v1.20261101)")
)
RES134 = CDN_DIR / "res134-bmclas-sq.7road.net"
S134 = CDN_DIR / "s134-bmclas-sq.7road.net"
DB = ROOT / "data" / "wartune.db"
CONFIG_TEMPLATE = S134 / "client" / "config.xml"

HOST = "127.0.0.1"
PORT = 8090
RUFFLE_EXE = os.environ.get("WARTUNE_RUFFLE", r"E:\Wartune\wartune-tools\ruffle\ruffle.exe")
BASE = f"http://{HOST}:{PORT}"
CDN_URL = f"{BASE}/cdn/"
SITE_URL = f"{BASE}/game/"
TICKET_TTL = timedelta(minutes=15)
PBKDF2_ITERATIONS = 200_000


def _dotenv() -> dict[str, str]:
    env: dict[str, str] = {}
    f = ROOT / ".env"
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    return env


# cổng nạp virtual: POST /gm/recharge no servidor do jogo (mesmo .env do wartune-server)
DOTENV = _dotenv()
GM_SECRET = os.environ.get("WARTUNE_GM_SECRET") or DOTENV.get("WARTUNE_GM_SECRET", "")
GAME_HTTP = os.environ.get("WARTUNE_GAME_HTTP", "http://127.0.0.1:8080").rstrip("/")

# sessões em memória: token -> (account_id, expira)
SESSIONS: dict[str, tuple[int, float]] = {}
SESSION_TTL = 7 * 24 * 3600


def db() -> sqlite3.Connection:
    con = sqlite3.connect(DB, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def now_utc() -> datetime:
    return datetime.now(UTC)


def fmt_dt(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S.%f")


# ---------- senha (pbkdf2_sha256) ----------

def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iters, salt, expected = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iters))
        return hmac.compare_digest(dk.hex(), expected)
    except (ValueError, TypeError):
        return False


# ---------- sessão ----------

def session_account(request: web.Request) -> int | None:
    token = request.cookies.get("wt_session")
    if not token:
        return None
    entry = SESSIONS.get(token)
    if not entry or entry[1] < time.time():
        SESSIONS.pop(token, None)
        return None
    return entry[0]


def set_session(response: web.StreamResponse, account_id: int) -> None:
    token = secrets.token_urlsafe(32)
    SESSIONS[token] = (account_id, time.time() + SESSION_TTL)
    response.set_cookie("wt_session", token, httponly=True, samesite="Lax", max_age=SESSION_TTL)


# ---------- helpers ----------

def esc(s: object) -> str:
    return html.escape(str(s), quote=True)


def page(title: str, body: str) -> web.Response:
    return web.Response(
        text=(
            "<!doctype html><html><head><meta charset='utf-8'>"
            f"<title>{esc(title)} - Wartune Reborn</title>"
            "<style>body{font-family:sans-serif;background:#1a1a2e;color:#eee;max-width:720px;margin:40px auto;padding:0 16px}"
            "input{padding:8px;margin:4px 0;width:100%;box-sizing:border-box}button,a.btn{display:inline-block;padding:10px 18px;margin:6px 8px 6px 0;"
            "background:#e94560;color:#fff;border:0;border-radius:6px;text-decoration:none;cursor:pointer;font-size:15px}"
            "table{border-collapse:collapse;width:100%}td,th{border:1px solid #333;padding:8px;text-align:left}"
            ".err{color:#ff6b6b}.ok{color:#7bed9f}h1{color:#e94560}</style></head><body>"
            f"<h1>Wartune Reborn</h1>{body}</body></html>"
        ),
        content_type="text/html",
    )


def servers() -> list[sqlite3.Row]:
    with db() as con:
        return con.execute(
            "SELECT id, name, site, public_host, http_port, socket_port, websocket_port, timezone, rsa_modulus, rsa_exponent "
            "FROM game_servers ORDER BY id"
        ).fetchall()


def server_online(s: sqlite3.Row) -> bool:
    try:
        with socket.create_connection((s["public_host"], s["socket_port"]), timeout=1):
            return True
    except OSError:
        return False


def account_characters(account_id: int) -> dict[int, str | None]:
    with db() as con:
        rows = con.execute(
            "SELECT server_id, nickname FROM characters WHERE account_id = ?", (account_id,)
        ).fetchall()
    return {r["server_id"]: r["nickname"] for r in rows}


def account_chars_full(account_id: int) -> list[sqlite3.Row]:
    with db() as con:
        return con.execute(
            "SELECT id, server_id, nickname, point, gift_token FROM characters WHERE account_id = ? "
            "ORDER BY server_id, id",
            (account_id,),
        ).fetchall()


# ---------- rotas ----------

async def index(request: web.Request) -> web.Response:
    account_id = session_account(request)
    if account_id is None:
        return page(
            "Đăng nhập",
            """
            <h2>Đăng nhập</h2>
            <form method='post' action='/login'>
              <input name='username' placeholder='Tên đăng nhập' required>
              <input name='password' type='password' placeholder='Mật khẩu' required>
              <button type='submit'>Đăng nhập</button>
            </form>
            <h2>Tạo tài khoản</h2>
            <form method='post' action='/register'>
              <input name='username' placeholder='Tên đăng nhập (3-32 ký tự)' required>
              <input name='password' type='password' placeholder='Mật khẩu' required>
              <button type='submit'>Đăng ký</button>
            </form>
            """,
        )

    with db() as con:
        acc = con.execute("SELECT username, banned FROM accounts WHERE id = ?", (account_id,)).fetchone()
    if acc is None or acc["banned"]:
        return page("Tài khoản", "<p class='err'>Tài khoản bị khóa hoặc không tồn tại.</p>")

    chars = account_characters(account_id)
    rows = ""
    any_online = False
    for s in servers():
        online = server_online(s)
        any_online = any_online or online
        nick = chars.get(s["id"])
        status = "<span class='ok'>trực tuyến</span>" if online else "<span class='err'>ngoại tuyến</span>"
        who = esc(nick) if nick else "<i>chưa có nhân vật</i>"
        action = (
            f"<a class='btn' href='/play?server={s['id']}'>CHƠI</a>"
            if online
            else "<span class='err'>máy chủ ngoại tuyến</span>"
        )
        rows += (
            f"<tr><td>{s['id']}</td><td>{esc(s['name'])}</td><td>{status}</td>"
            f"<td>{who}</td><td>{esc(s['timezone'])}</td><td>{action}</td></tr>"
        )
    if not rows:
        rows = "<tr><td colspan='6'>Chưa có máy chủ nào — hãy chạy <code>wartune-server run</code>.</td></tr>"

    return page(
        "Máy chủ",
        f"""
        <p>Đăng nhập: <b>{esc(acc['username'])}</b> — <a href='/nap'>NẠP BALENS</a> — <a href='/logout'>đăng xuất</a></p>
        <table><tr><th>#</th><th>Máy chủ</th><th>Trạng thái</th><th>Nhân vật</th><th>Múi giờ</th><th></th></tr>{rows}</table>
        <p class='err'>{'Lưu ý: không có máy chủ nào trực tuyến.' if not any_online and servers() else ''}</p>
        """,
    )


async def register(request: web.Request) -> web.Response:
    data = await request.post()
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))
    if not (3 <= len(username) <= 32) or len(password) < 4:
        return page("Lỗi", "<p class='err'>Tên đăng nhập (3-32 ký tự) và mật khẩu (tối thiểu 4) không hợp lệ.</p><p><a href='/'>quay lại</a></p>")
    with db() as con:
        try:
            cur = con.execute(
                "INSERT INTO accounts (username, password_hash, created_at, banned) VALUES (?, ?, ?, 0)",
                (username, hash_password(password), fmt_dt(now_utc())),
            )
            con.commit()
            account_id = cur.lastrowid
        except sqlite3.IntegrityError:
            return page("Lỗi", "<p class='err'>Tên đăng nhập đã tồn tại.</p><p><a href='/'>quay lại</a></p>")
    resp = web.HTTPFound("/")
    set_session(resp, account_id)
    return resp


async def login(request: web.Request) -> web.Response:
    data = await request.post()
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))
    with db() as con:
        acc = con.execute("SELECT id, password_hash, banned FROM accounts WHERE username = ?", (username,)).fetchone()
    if acc is None or acc["banned"] or not verify_password(password, acc["password_hash"]):
        return page("Lỗi", "<p class='err'>Sai tên đăng nhập hoặc mật khẩu.</p><p><a href='/'>quay lại</a></p>")
    with db() as con:
        con.execute("UPDATE accounts SET last_login_at = ? WHERE id = ?", (fmt_dt(now_utc()), acc["id"]))
        con.commit()
    resp = web.HTTPFound("/")
    set_session(resp, acc["id"])
    return resp


async def logout(request: web.Request) -> web.Response:
    token = request.cookies.get("wt_session")
    SESSIONS.pop(token, None)
    resp = web.HTTPFound("/")
    resp.del_cookie("wt_session")
    return resp


def make_ticket(account_id: int, server_id: int) -> str:
    token = secrets.token_hex(32)
    created = now_utc()
    with db() as con:
        con.execute(
            "INSERT INTO play_tickets (token, account_id, server_id, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
            (token, account_id, server_id, fmt_dt(created), fmt_dt(created + TICKET_TTL)),
        )
        con.commit()
    return token


def swf_url_for(srv: sqlite3.Row, username: str, ticket: str, server_id: int) -> str:
    config_url = f"{BASE}/client-config/{server_id}"
    return (
        f"{SITE_URL}client/Loading.swf"
        f"?user={quote(username)}&key={ticket}&site={quote(srv['site'])}"
        f"&config={quote(config_url, safe='')}&playfb=0"
    )


def play_context(request: web.Request) -> tuple[int, sqlite3.Row | None, sqlite3.Row | None]:
    """(account_id, servidor, conta) — valida sessão e server_id da query."""
    account_id = session_account(request)
    if account_id is None:
        return 0, None, None
    try:
        server_id = int(request.query.get("server", "0"))
    except ValueError:
        server_id = 0
    srv = next((s for s in servers() if s["id"] == server_id), None)
    with db() as con:
        acc = con.execute("SELECT username FROM accounts WHERE id = ?", (account_id,)).fetchone()
    return account_id, srv, acc


async def play(request: web.Request) -> web.Response:
    account_id, srv, acc = play_context(request)
    if account_id == 0:
        return web.HTTPFound("/")
    if srv is None or acc is None:
        return page("Lỗi", "<p class='err'>Máy chủ không hợp lệ.</p><p><a href='/'>quay lại</a></p>")
    if not server_online(srv):
        return page("Lỗi", f"<p class='err'>Máy chủ {esc(srv['name'])} đang ngoại tuyến.</p><p><a href='/'>quay lại</a></p>")

    ticket = make_ticket(account_id, srv["id"])
    swf_url = swf_url_for(srv, acc["username"], ticket, srv["id"])
    # limpa tickets velhos da conta (>1 dia)
    with db() as con:
        con.execute(
            "DELETE FROM play_tickets WHERE account_id = ? AND expires_at < ?",
            (account_id, fmt_dt(now_utc() - timedelta(days=1))),
        )
        con.commit()

    return page(
        f"Chơi trên {srv['name']}",
        f"""
        <p>Máy chủ: <b>{esc(srv['name'])}</b> — vé có hiệu lực {int(TICKET_TTL.total_seconds() // 60)} phút.</p>
        <p><a class='btn' href='/launch?server={srv['id']}'>1-CLICK: tải Choi-Wartune.bat</a></p>
        <p>Hoặc mở URL này bằng Ruffle desktop / Flash Player:</p>
        <p><a class='btn' href='{esc(swf_url)}'>Mở Loading.swf</a></p>
        <p><a href='/'>← quay lại</a></p>
        <details><summary>URL game</summary><p><code>{esc(swf_url)}</code></p></details>
        """,
    )


async def launch(request: web.Request) -> web.Response:
    """Gera um .bat que abre o Ruffle com um ticket novo (1-click)."""
    account_id, srv, acc = play_context(request)
    if account_id == 0:
        return web.HTTPFound("/")
    if srv is None or acc is None:
        return page("Lỗi", "<p class='err'>Máy chủ không hợp lệ.</p><p><a href='/'>quay lại</a></p>")
    if not server_online(srv):
        return page("Lỗi", f"<p class='err'>Máy chủ {esc(srv['name'])} đang ngoại tuyến.</p><p><a href='/'>quay lại</a></p>")

    ticket = make_ticket(account_id, srv["id"])
    swf_url = swf_url_for(srv, acc["username"], ticket, srv["id"])
    bat = (
        "@echo off\r\n"
        f'start "" "{RUFFLE_EXE}" --tcp-connections allow --socket-allow 127.0.0.1:5000 "{swf_url}"\r\n'
    )
    return web.Response(
        body=bat.encode("mbcs", errors="replace"),
        content_type="application/octet-stream",
        headers={"Content-Disposition": 'attachment; filename="Choi-Wartune.bat"'},
    )


async def api_play(request: web.Request) -> web.Response:
    """1-click: GET /api/play?server=N&user=U -> text/plain com a URL do Loading.swf.

    Sem sessão (só localhost): usado pelo CHOI-GAME.bat. A conta precisa existir
    (crie uma vez pelo portal web).
    """
    try:
        server_id = int("".join(ch for ch in request.query.get("server", "") if ch.isdigit()) or 0)
    except ValueError:
        server_id = 0
    srv = next((s for s in servers() if s["id"] == server_id), None)
    if srv is None:
        return web.Response(text="ERR may chu khong hop le", status=404)
    username = request.query.get("user", "").strip()
    with db() as con:
        if username:
            acc = con.execute("SELECT id FROM accounts WHERE username = ?", (username,)).fetchone()
        else:
            acc = con.execute("SELECT id FROM accounts ORDER BY id LIMIT 1").fetchone()
    if acc is None:
        return web.Response(text="ERR tai khoan khong ton tai", status=404)
    if not server_online(srv):
        return web.Response(text="ERR may chu ngoai tuyen", status=503)
    ticket = make_ticket(acc["id"], srv["id"])
    return web.Response(text=swf_url_for(srv, username or _username_of(acc["id"]), ticket, srv["id"]), content_type="text/plain")


def _username_of(account_id: int) -> str:
    with db() as con:
        row = con.execute("SELECT username FROM accounts WHERE id = ?", (account_id,)).fetchone()
    return row["username"] if row else ""


async def client_config(request: web.Request) -> web.Response:
    raw = request.match_info.get("server") or request.query.get("server", "0")
    digits = "".join(ch for ch in str(raw) if ch.isdigit())
    server_id = int(digits) if digits else 0
    srv = next((s for s in servers() if s["id"] == server_id), None)
    if srv is None:
        return web.Response(text="may chu khong xac dinh", status=404)

    xml = CONFIG_TEMPLATE.read_text(encoding="utf-8")
    xml = xml.replace(
        '<REQUEST_PATH value="https://s134-bmclas-sq.7road.net/" />',
        f'<REQUEST_PATH value="http://{srv["public_host"]}:{srv["http_port"]}/" />',
    )
    xml = xml.replace(
        '<SocktPath value="s134-bmclas-sq.7road.net" SocketPort="5000" />',
        f'<SocktPath value="{srv["public_host"]}" SocketPort="{srv["socket_port"]}" />',
    )
    xml = xml.replace(
        '<TEMPLATE_PATH value="https://s134-bmclas-sq.7road.net/xml/" />',
        f'<TEMPLATE_PATH value="{SITE_URL}xml/" />',
    )
    xml = xml.replace(
        '<ResourcePath value="https://res134-bmclas-sq.7road.net/" />',
        f'<ResourcePath value="{CDN_URL}" />',
    )
    xml = xml.replace("site='bmclas_0134'", f"site='{srv['site']}'")
    xml = xml.replace('site="bmclas_0134"', f'site="{srv["site"]}"')
    xml = xml.replace(
        'PublicKeyModulus="AIu0+SZdBrZr2T5znwXJ0I/SpyntlETpuBrf//4WAMtz0hrYDa+6iD9XhLWcyccjPqs47UGwbDskaGFmS+tEmi7NRQgD3+A/suVfJgaAhWIpk0b2KthG1kTGtMUQF+L8i6AWBnGesAOYryEhVMOukKDlsENpHAzf4ln2SA4EQCKl"',
        f'PublicKeyModulus="{srv["rsa_modulus"]}"',
    )
    xml = xml.replace('publicExponent="AQAB"', f'publicExponent="{srv["rsa_exponent"]}"')
    xml = xml.replace("https://res134-bmclas-sq.7road.net/", CDN_URL)
    xml = xml.replace("https://s134-bmclas-sq.7road.net/", SITE_URL)
    return web.Response(text=xml, content_type="application/xml")


RECHARGE_PACKAGES = (1000, 5000, 10000, 50000)


async def recharge_page(request: web.Request) -> web.Response:
    """Cổng nạp virtual: cada pacote é um pagamento de Balens (``cash_ledger`` ``recharge``)."""
    account_id = session_account(request)
    if account_id is None:
        return web.HTTPFound("/")
    notice = request.query.get("msg", "")
    chars = account_chars_full(account_id)
    rows = ""
    for ch in chars:
        packs = "".join(
            f"<form method='post' action='/api/recharge' style='display:inline'>"
            f"<input type='hidden' name='character_id' value='{ch['id']}'>"
            f"<input type='hidden' name='amount' value='{p}'><button type='submit'>+{p:,}</button></form>"
            for p in RECHARGE_PACKAGES
        )
        custom = (
            f"<form method='post' action='/api/recharge' style='display:inline'>"
            f"<input type='hidden' name='character_id' value='{ch['id']}'>"
            f"<input name='amount' type='number' min='1' max='10000000' placeholder='số tiền' "
            f"style='width:90px;padding:6px;margin:0' required>"
            f"<button type='submit'>Nạp</button></form>"
        )
        rows += (
            f"<tr><td>{esc(ch['nickname'] or '(chưa đặt tên)')}</td><td>S{ch['server_id']}</td>"
            f"<td><b>{ch['point']:,}</b> Balens<br><small>{ch['gift_token']:,} vinculados</small></td>"
            f"<td>{packs}<br>{custom}</td></tr>"
        )
    if not rows:
        rows = "<tr><td colspan='4'>Tài khoản này chưa có nhân vật nào.</td></tr>"
    return page(
        "Nạp Balens",
        f"""
        <p><a href='/'>← danh sách máy chủ</a> — nạp ảo: mỗi gói tính là một lần thanh toán
        (được tính trong các sự kiện nạp, Recharge Gift Pack và các ưu đãi liên quan).</p>
        <p class='{'ok' if notice.startswith('OK') else 'err'}'>{esc(notice)}</p>
        <table><tr><th>Nhân vật</th><th>Máy chủ</th><th>Số dư</th><th>Gói nạp</th></tr>{rows}</table>
        <p><small>Lịch sử nạp (cash_ledger reason=recharge):</small></p>
        {recharge_history(account_id)}
        """,
    )


def recharge_history(account_id: int) -> str:
    with db() as con:
        rows = con.execute(
            "SELECT c.nickname, l.delta_point, l.created_at FROM cash_ledger l "
            "JOIN characters c ON c.id = l.character_id "
            "WHERE c.account_id = ? AND l.reason = 'recharge' ORDER BY l.id DESC LIMIT 15",
            (account_id,),
        ).fetchall()
    if not rows:
        return "<p><i>chưa có lần nạp nào</i></p>"
    return "<table>" + "".join(
        f"<tr><td>{esc(r['nickname'])}</td><td>+{r['delta_point']:,}</td><td>{esc(r['created_at'])}</td></tr>"
        for r in rows
    ) + "</table>"


async def api_recharge(request: web.Request) -> web.Response:
    """POST character_id + amount → /gm/recharge do servidor do jogo."""
    account_id = session_account(request)
    if account_id is None:
        return web.HTTPFound("/")
    data = await request.post()
    try:
        character_id, amount = int(str(data.get("character_id", ""))), int(str(data.get("amount", "")))
    except ValueError:
        character_id, amount = 0, 0
    with db() as con:
        owner = con.execute(
            "SELECT id FROM characters WHERE id = ? AND account_id = ?", (character_id, account_id)
        ).fetchone()
    if owner is None or amount <= 0 or amount > 10_000_000:
        return web.HTTPFound("/nap?msg=" + quote("nhân vật hoặc số tiền không hợp lệ"))
    if not GM_SECRET:
        return web.HTTPFound("/nap?msg=" + quote("chưa cấu hình WARTUNE_GM_SECRET"))
    try:
        async with ClientSession() as http:
            async with http.post(
                f"{GAME_HTTP}/gm/recharge",
                data={"character_id": str(character_id), "amount": str(amount), "ref": "portal"},
                headers={"X-GM-Secret": GM_SECRET},
                timeout=10,
            ) as resp:
                status, body = resp.status, await resp.json()
    except Exception as exc:  # game server offline etc.
        return web.HTTPFound("/nap?msg=" + quote(f"không kết nối được máy chủ game: {exc}"))
    if status == 200 and body.get("ok"):
        return web.HTTPFound("/nap?msg=" + quote(f"OK +{amount:,} Balens — số dư {body.get('point', 0):,}"))
    return web.HTTPFound("/nap?msg=" + quote(f"bị từ chối: {body.get('error', status)}"))


async def crossdomain(request: web.Request) -> web.Response:
    return web.Response(
        text='<?xml version="1.0"?><!DOCTYPE cross-domain-policy SYSTEM "http://www.adobe.com/xml/dtds/cross-domain-policy.dtd">'
        '<cross-domain-policy><allow-access-from domain="*" to-ports="*"/><allow-http-request-from domain="*" ports="*" path="*"/></cross-domain-policy>',
        content_type="application/xml",
    )


def main() -> None:
    app = web.Application()
    app.router.add_get("/", index)
    app.router.add_post("/register", register)
    app.router.add_post("/login", login)
    app.router.add_get("/logout", logout)
    app.router.add_get("/play", play)
    app.router.add_get("/nap", recharge_page)
    app.router.add_post("/api/recharge", api_recharge)
    app.router.add_get("/launch", launch)
    app.router.add_get("/api/play", api_play)
    app.router.add_get("/client-config", client_config)
    app.router.add_get("/client-config/{server}", client_config)
    app.router.add_get("/client-config.php", client_config)
    app.router.add_get("/crossdomain.xml", crossdomain)
    app.router.add_static("/cdn/", RES134, show_index=False)
    app.router.add_static("/game/", S134, show_index=False)

    print(f"Portal em {BASE}  (CDN: {CDN_URL}  site: {SITE_URL})")
    web.run_app(app, host=HOST, port=PORT, print=None)


if __name__ == "__main__":
    main()
