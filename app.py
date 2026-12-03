import hashlib
import html
import json
import re
from datetime import date, datetime, timedelta, timezone
from io import BytesIO

import requests
import streamlit as st

# =========================================================
# 0. 基本設定
# =========================================================
st.set_page_config(
    page_title="DEKICCHA | 学習計画・KPT",
    page_icon="📘",
    layout="wide",
    initial_sidebar_state="collapsed",
)

JST = timezone(timedelta(hours=9))
TODAY = datetime.now(JST).date()
WEEKDAYS = ["月", "火", "水", "木", "金", "土", "日"]
MOODS = ["🔥 集中モード", "😊 充実！", "😴 眠い...", "🤔 もやもや", "🌈 のんびり"]
MAX_TASKS = 6
KPT_MAX = 5
APP_VERSION = "2026-12-03 split-v6"
# カテゴリ → (入力欄キー接頭辞, 項目数キー接頭辞)
KPT_CFG = {"k": ("kk_", "nk_"), "p": ("pp_", "np_"), "t": ("tt_", "ntt_")}
REACTS = [("👏", "すごい！"), ("🔥", "燃えてる！"), ("🙌", "わかる！")]
AVATARS = ["🦊", "🐼", "🐯", "🐸", "🐧", "🐻", "🦉", "🐶"]
TAPES = [
    "rgba(74,222,128,.55)", "rgba(244,114,182,.55)", "rgba(251,191,36,.55)",
    "rgba(129,140,248,.55)", "rgba(56,189,248,.55)",
]
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# ウィジェットのキー接頭辞（週を切り替えても入力が消えないよう保持する）
KEEP_PREFIXES = ("yg_", "mg_", "mv_", "ba_", "bd_", "mood_", "td_", "tx_", "kk_", "pp_", "tt_", "nt_", "nk_", "np_", "ntt_")


def esc(s):
    return html.escape(str(s or ""))


def esc_ml(s):
    """複数行テキストをHTML用に変換（改行は <br>）。1行の文字列にしてMarkdownの解釈崩れを防ぐ"""
    return esc(nl(s)).replace("\n", "<br>")


def nl(s):
    """改行コードを \n に統一"""
    return str(s or "").replace("\r\n", "\n").replace("\r", "\n")


def monday_of(d):
    return d - timedelta(days=d.weekday())


def md(d):
    return f"{d.month:02d}/{d.day:02d}"


def val(key, default=""):
    v = st.session_state.get(key, default)
    return default if v is None else v


def to_bool(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v != 0
    return str(v).strip().lower() in ("true", "1", "yes", "y", "済", "✓")


def to_int(v, default=0):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default


# =========================================================
# 1. セッション初期値
# =========================================================
_ss = st.session_state
_ss.setdefault("user", None)  # {"email", "nickname", "hash"}
_ss.setdefault("week_start", monday_of(TODAY))
_ss.setdefault("selected_day", TODAY.isoformat())
_ss.setdefault("celebrated", set())
_ss.setdefault("peer_posts", [])
_ss.setdefault("store", {})
_ss.setdefault("saved_dates", set())
_ss.setdefault("pdf_bytes", None)

# 週を切り替えると、画面に出ないウィジェットの値が消える仕様への対策
for _k, _v in _ss.store.items():
    if _k not in _ss:
        _ss[_k] = _v


# =========================================================
# 2. GAS API 通信
# =========================================================
def call_gas(action, payload):
    """GASウェブアプリへPOSTし、返却JSON(dict)を返す。失敗時は {"ok": False, "error": ...}"""
    try:
        url = st.secrets["gas_url"]
    except Exception:
        return {"ok": False, "error": "Secrets に gas_url が設定されていません。"}
    try:
        r = requests.post(url, json={"action": action, "payload": payload}, timeout=30)
        r.raise_for_status()
        data = r.json()
    except requests.exceptions.Timeout:
        return {"ok": False, "error": "通信がタイムアウトしました。もう一度試してください。"}
    except ValueError:
        return {"ok": False, "error": "GASの応答がJSONではありません。ウェブアプリのアクセス権限（全員）を確認してください。"}
    except Exception as e:
        return {"ok": False, "error": f"通信に失敗しました: {e}"}
    if not isinstance(data, dict):
        return {"ok": False, "error": "GASの応答形式が想定と違います。"}
    return data


def err_text(res):
    return str(res.get("error") or res.get("message") or "不明なエラーが発生しました。")


def hash_pw(pw):
    return hashlib.sha256(pw.encode("utf-8")).hexdigest()


# =========================================================
# 3. GAS応答 → セッション反映
# =========================================================
def parse_date(v):
    s = str(v or "").strip()
    if not s:
        return None
    try:
        if "T" in s:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            if dt.tzinfo:
                dt = dt.astimezone(JST)
            return dt.date()
        return date.fromisoformat(s[:10])
    except ValueError:
        m = re.match(r"(\d{4})/(\d{1,2})/(\d{1,2})", s)
        if m:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        return None


def parse_tasks(v):
    if isinstance(v, str):
        try:
            v = json.loads(v) if v.strip() else []
        except ValueError:
            v = []
    out = []
    if isinstance(v, list):
        for t in v:
            if isinstance(t, dict):
                out.append({"text": str(t.get("text", "")), "done": to_bool(t.get("done", False))})
    return out


def parse_reacts(r):
    rc = {e: 0 for e, _ in REACTS}
    src = r.get("reacts") or r.get("reactions")
    if isinstance(src, str):
        try:
            src = json.loads(src)
        except ValueError:
            src = None
    if isinstance(src, dict):
        for e in rc:
            rc[e] = to_int(src.get(e, 0))
    aliases = {"👏": ("clap", "react_clap", "👏"), "🔥": ("fire", "react_fire", "🔥"), "🙌": ("hands", "react_hands", "🙌")}
    for e, keys in aliases.items():
        for k in keys:
            if k in r:
                rc[e] = to_int(r[k])
    return rc


def parse_square(rows, my_email):
    posts = {}
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        name = str(r.get("nickname") or "ななし")
        pid = str(r.get("post_id") or f"{name}_{r.get('date_str', '')}")
        mine = str(r.get("email", "")).strip().lower() == my_email
        h = sum(ord(ch) for ch in name)
        posts[pid] = {
            "post_id": pid,
            "name": name,
            "avatar": "🧑‍🎓" if mine else AVATARS[h % len(AVATARS)],
            "date": str(r.get("date_str", "")),
            "mood": str(r.get("mood", "")),
            "tasks": parse_tasks(r.get("tasks_json")),
            "k": nl(r.get("k", "")),
            "p": nl(r.get("p", "")),
            "t": nl(r.get("t", "")),
            "reacts": parse_reacts(r),
            "tape": TAPES[h % len(TAPES)],
            "mine": mine,
        }
    return list(posts.values())[::-1]  # 新しい投稿を上に


def kpt_items(cat, ds):
    """入力済み（空でない）の項目リスト"""
    pref, _ = KPT_CFG[cat]
    items = []
    for i in range(KPT_MAX):
        v = str(val(f"{pref}{ds}_{i}", "")).strip()
        if v:
            items.append(v)
    return items


def kpt_text(cat, ds):
    """複数項目を改行区切りの1文字列にする（GAS・広場・PDF共通の形式）"""
    return "\n".join(kpt_items(cat, ds))


def set_kpt(cat, ds, text):
    """改行区切りの文字列を、項目ごとの入力欄キーへ展開する（6行目以降は5項目目にまとめる）"""
    pref, ncount = KPT_CFG[cat]
    lines = [ln.strip() for ln in nl(text).split("\n") if ln.strip()]
    if len(lines) > KPT_MAX:
        lines = lines[:KPT_MAX - 1] + [" ／ ".join(lines[KPT_MAX - 1:])]
    for i, ln in enumerate(lines):
        st.session_state[f"{pref}{ds}_{i}"] = ln
    st.session_state[f"{ncount}{ds}"] = max(1, len(lines))


def bulletize(text):
    """表示用：各行の先頭を「・」にそろえる"""
    lines = [re.sub(r"^[\s・•●○▪\-－*＊]+", "", ln).strip() for ln in nl(text).split("\n")]
    return "\n".join("・" + ln for ln in lines if ln)


def add_kpt(cat, ds):
    ncount = KPT_CFG[cat][1]
    st.session_state[f"{ncount}{ds}"] = min(KPT_MAX, st.session_state.get(f"{ncount}{ds}", 1) + 1)


def apply_sample():
    """初回ログイン用のサンプルデータ"""
    ss = st.session_state
    for i, v in enumerate(["第一志望校合格！", "模試でA判定をとる！", "毎日自習の習慣化", "", ""]):
        ss[f"yg_{i}"] = v
    for i, (g, v) in enumerate([
        ("英単語帳1周", "長文をスラスラ読んで自信を持つ"),
        ("数学ⅠA苦手克服", "偏差値60を突破して安心する"),
    ]):
        ss[f"mg_{i}"] = g
        ss[f"mv_{i}"] = v
    for i, (t, dn) in enumerate([("英単語 100個復習", True), ("数学2次関数5問", False), ("英語長文1題", False)]):
        ss[f"ba_{i}"] = t
        ss[f"bd_{i}"] = dn

    y = (TODAY - timedelta(days=1)).isoformat()
    ss[f"mood_{y}"] = "🔥 集中モード"
    for k, (t, dn) in enumerate([("英単語 100個復習", True), ("数学 2次関数 5問", True), ("英語長文 1題", False)]):
        ss[f"tx_{y}_{k}"] = t
        ss[f"td_{y}_{k}"] = dn
    set_kpt("k", y, "朝の30分で英単語完璧にできた！\n音読も続けられた")
    set_kpt("p", y, "数学の応用問題に時間かかりすぎた\n英語長文が終わらなかった")
    set_kpt("t", y, "明日はタイマーで20分測ってやる！\n英語長文 1題")

    t0 = TODAY.isoformat()
    ss[f"mood_{t0}"] = "😴 眠い..."
    for k, t in enumerate(["英単語 100個復習", f"英語長文 1題 ({md(TODAY - timedelta(days=1))} T反映)", "物理演習"]):
        ss[f"tx_{t0}_{k}"] = t
        ss[f"td_{t0}_{k}"] = False


def load_user_data(res, email, nickname, pw_hash):
    """login 成功時の応答をセッションへ展開する"""
    ss = st.session_state
    for k in list(ss.keys()):
        if isinstance(k, str) and k.startswith(KEEP_PREFIXES):
            del ss[k]
    ss.store = {}
    ss.saved_dates = set()
    ss.pdf_bytes = None

    goals = res.get("goals") or []
    logs = res.get("logs") or []
    if not goals and not logs:
        apply_sample()
    else:
        for r in goals:
            if not isinstance(r, dict):
                continue
            cat, idx = str(r.get("category", "")), to_int(r.get("idx"), -1)
            t1, t2 = str(r.get("text1", "") or ""), str(r.get("text2", "") or "")
            if cat == "year" and 0 <= idx < 5:
                ss[f"yg_{idx}"] = t1
            elif cat == "month" and 0 <= idx < 10:
                ss[f"mg_{idx}"] = t1
                ss[f"mv_{idx}"] = t2
            elif cat == "action" and 0 <= idx < 15:
                ss[f"ba_{idx}"] = t1
                ss[f"bd_{idx}"] = to_bool(r.get("done", False))
        for r in logs:
            if not isinstance(r, dict):
                continue
            d = parse_date(r.get("date"))
            if d is None:
                continue
            ds = d.isoformat()
            ss.saved_dates.add(ds)
            mood = str(r.get("mood", "") or "")
            if mood in MOODS:
                ss[f"mood_{ds}"] = mood
            tasks = parse_tasks(r.get("tasks_json"))[:MAX_TASKS]
            for k, t in enumerate(tasks):
                ss[f"tx_{ds}_{k}"] = t["text"]
                ss[f"td_{ds}_{k}"] = t["done"]
            ss[f"nt_{ds}"] = max(3, len(tasks))
            set_kpt("k", ds, r.get("k", ""))
            set_kpt("p", ds, r.get("p", ""))
            set_kpt("t", ds, r.get("t", ""))

    # 読み込み時点で完了済みの日は、風船を飛ばさない
    ss.celebrated = set()
    for k in list(ss.keys()):
        if isinstance(k, str) and k.startswith("tx_"):
            ds = k.split("_")[1]
            total, done = day_counts(ds)
            if total > 0 and total == done:
                ss.celebrated.add(ds)

    ss.peer_posts = parse_square(res.get("square"), email)
    ss.week_start = monday_of(TODAY)
    ss.selected_day = TODAY.isoformat()
    ss.user = {"email": email, "nickname": nickname, "hash": pw_hash}


# =========================================================
# 4. データ集計・コールバック
# =========================================================
def day_counts(ds):
    total = done = 0
    for k in range(MAX_TASKS):
        if str(val(f"tx_{ds}_{k}", "")).strip():
            total += 1
            if val(f"td_{ds}_{k}", False):
                done += 1
    return total, done


def streak():
    d = TODAY
    if day_counts(d.isoformat())[1] == 0:
        d -= timedelta(days=1)
    n = 0
    while n < 365 and day_counts(d.isoformat())[1] > 0:
        n += 1
        d -= timedelta(days=1)
    return n


def add_task(ds):
    st.session_state[f"nt_{ds}"] = min(MAX_TASKS, st.session_state.get(f"nt_{ds}", 3) + 1)


def carry_over(ds, next_ds, d):
    """Tの各行（・や-などの箇条書き記号は外す）を、明日の計画の空き枠へ1行ずつ追加する"""
    items = []
    for line in kpt_items("t", ds):
        line = re.sub(r"^[\s・•●○▪\-－*＊]+", "", line).strip()
        if line:
            items.append(line)
    if not items:
        return
    added = 0
    for item in items:
        slot = next((k for k in range(MAX_TASKS) if not str(val(f"tx_{next_ds}_{k}", "")).strip()), None)
        if slot is None:
            break
        st.session_state[f"tx_{next_ds}_{slot}"] = f"{item} ({md(d)} T反映)"
        st.session_state[f"td_{next_ds}_{slot}"] = False
        st.session_state[f"nt_{next_ds}"] = max(st.session_state.get(f"nt_{next_ds}", 3), slot + 1)
        added += 1
    if added == len(items):
        st.toast(f"明日の計画に {added} 件入れたよ 🔁")
    elif added:
        st.toast(f"明日の枠がいっぱいのため {added}/{len(items)} 件だけ入れました")
    else:
        st.toast("明日の枠がいっぱいです")


def shift_week(days):
    ss = st.session_state
    ss.week_start = ss.week_start + timedelta(days=days)
    ss.selected_day = (date.fromisoformat(ss.selected_day) + timedelta(days=days)).isoformat()


def this_week():
    st.session_state.week_start = monday_of(TODAY)
    st.session_state.selected_day = TODAY.isoformat()


def collect_day(d):
    ds = d.isoformat()
    tasks = []
    for k in range(MAX_TASKS):
        t = str(val(f"tx_{ds}_{k}", "")).strip()
        if t:
            tasks.append({"text": t, "done": bool(val(f"td_{ds}_{k}", False))})
    return {
        "date": d,
        "mood": val(f"mood_{ds}", "") or "",
        "tasks": tasks,
        "k": kpt_text("k", ds),
        "p": kpt_text("p", ds),
        "t": kpt_text("t", ds),
    }


def goals_rows():
    rows = []
    for i in range(5):
        rows.append({"category": "year", "idx": i, "text1": str(val(f"yg_{i}", "")), "text2": "", "done": False})
    for i in range(10):
        rows.append({"category": "month", "idx": i, "text1": str(val(f"mg_{i}", "")),
                     "text2": str(val(f"mv_{i}", "")), "done": False})
    for i in range(15):
        rows.append({"category": "action", "idx": i, "text1": str(val(f"ba_{i}", "")), "text2": "",
                     "done": bool(val(f"bd_{i}", False))})
    return rows


def week_log_rows(week_dates):
    rows = []
    for d in week_dates:
        day = collect_day(d)
        has_content = bool(day["tasks"] or day["mood"] or day["k"] or day["p"] or day["t"])
        if not has_content and d.isoformat() not in st.session_state.saved_dates:
            continue  # 空の日は、過去に保存済みでない限り送らない
        rows.append({
            "date": d.isoformat(),
            "mood": day["mood"],
            "tasks_json": json.dumps(day["tasks"], ensure_ascii=False),
            "k": day["k"], "p": day["p"], "t": day["t"],
        })
    return rows


def now_label():
    return datetime.now(JST).strftime("%H:%M")


def save_goals():
    email = st.session_state.user["email"]
    with st.spinner("目標を保存中…"):
        res = call_gas("save_goals", {"email": email, "rows": goals_rows()})
    if res.get("ok"):
        st.session_state.goals_saved_at = now_label()
        st.toast("目標を保存しました 💾")
    else:
        st.error(f"保存に失敗しました：{err_text(res)}")


def save_week(week_dates):
    email = st.session_state.user["email"]
    rows = week_log_rows(week_dates)
    if not rows:
        st.toast("保存する記録がまだありません")
        return
    with st.spinner("今週の記録を保存中…"):
        res = call_gas("save_logs", {"email": email, "rows": rows})
    if res.get("ok"):
        st.session_state.saved_dates.update(r["date"] for r in rows)
        st.session_state.week_saved_at = now_label()
        st.toast("今週の記録を保存しました 💾")
    else:
        st.error(f"保存に失敗しました：{err_text(res)}")


def share_today():
    ss = st.session_state
    u = ss.user
    day = collect_day(TODAY)
    if not day["tasks"] and not (day["k"] or day["p"] or day["t"]):
        st.toast("今日の計画かKPTを入力してからシェアしてね")
        return
    pid = f"{hashlib.sha256(u['email'].encode('utf-8')).hexdigest()[:10]}_{TODAY.isoformat()}"
    date_str = f"{TODAY.month}/{TODAY.day} ({WEEKDAYS[TODAY.weekday()]})"
    mood = day["mood"] or "🙂 ふつう"
    res = call_gas("share_square", {
        "post_id": pid, "email": u["email"], "nickname": u["nickname"], "date_str": date_str, "mood": mood,
        "tasks_json": json.dumps(day["tasks"], ensure_ascii=False), "k": day["k"], "p": day["p"], "t": day["t"],
    })
    if not res.get("ok"):
        st.toast(f"シェアに失敗しました：{err_text(res)}")
        return
    old = next((p for p in ss.peer_posts if p["post_id"] == pid), None)
    post = {
        "post_id": pid, "name": u["nickname"], "avatar": "🧑‍🎓", "date": date_str, "mood": mood,
        "tasks": day["tasks"], "k": day["k"], "p": day["p"], "t": day["t"],
        "reacts": old["reacts"] if old else {e: 0 for e, _ in REACTS},
        "tape": "rgba(56,189,248,.55)", "mine": True,
    }
    ss.peer_posts = [post] + [p for p in ss.peer_posts if p["post_id"] != pid]
    st.toast("広場にシェアしました 🎉")


def react(idx, emoji):
    p = st.session_state.peer_posts[idx]
    res = call_gas("react_square", {"post_id": p["post_id"], "emoji": emoji})
    if res.get("ok"):
        p["reacts"][emoji] += 1
    else:
        st.toast(f"リアクションに失敗しました：{err_text(res)}")


def refresh_square():
    u = st.session_state.user
    res = call_gas("login", {"email": u["email"], "password_hash": u["hash"]})
    if res.get("ok"):
        st.session_state.peer_posts = parse_square(res.get("square"), u["email"])
        st.toast("広場を更新しました 🔄")
    else:
        st.toast(f"更新に失敗しました：{err_text(res)}")


def logout():
    st.session_state.clear()


# =========================================================
# 5a. CSS（ミニマルなバレットジャーナル × ドット方眼）
# =========================================================
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;700;800&family=Inter:wght@400;500;600;700&family=Zen+Maru+Gothic:wght@400;500;700;900&display=swap');
:root { --ink:#18181B; --ink2:#000000; --mute:#71717A; --faint:#A1A1AA; --line:#D4D4D8; --paper:#FCFBF9; --bg:#ECEAE4; }
.stApp, .stApp input, .stApp textarea, .stApp button, .stMarkdown, .stApp label {
    font-family: 'Inter', 'Zen Maru Gothic', 'Hiragino Maru Gothic ProN', 'Hiragino Sans', sans-serif;
}
.stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] { background: var(--bg) !important; color: var(--ink); }
header[data-testid="stHeader"] { background: transparent; }

/* ノート紙面（ドット方眼） */
.block-container, [data-testid="stMainBlockContainer"] {
    max-width: 1280px !important; margin: 22px auto 48px !important; padding: 2rem 2.6rem 3rem !important;
    background-color: var(--paper);
    background-image: radial-gradient(#D4D4D8 1px, transparent 1.2px);
    background-size: 20px 20px; background-position: 10px 10px;
    border: 1px solid var(--line); border-radius: 6px; box-shadow: 0 1px 0 var(--line);
}
@media (max-width: 800px) { .block-container, [data-testid="stMainBlockContainer"] { margin: 8px !important; padding: 1.2rem 1rem 2rem !important; } }

/* ブランド・タブ（インデックス見出し風） */
.brand { display:flex; align-items:baseline; gap:14px; padding-bottom:8px; margin-bottom:2px; }
.brand .dot { width:9px; height:9px; background:var(--ink); border-radius:50%; align-self:center; }
.brand .name { font-family:'DM Sans','Inter',sans-serif; font-size:1.35rem; font-weight:800; color:var(--ink); letter-spacing:.14em; }
.brand .sub { color:var(--mute); font-size:.82rem; border-left:1px solid var(--line); padding-left:14px; }
.stTabs [data-baseweb="tab-list"] { gap: 6px; border-bottom: 1px solid var(--line); }
.stTabs [data-baseweb="tab"] { color:var(--mute); font-weight:600; font-size:.95rem; padding: 8px 16px; background:transparent; }
.stTabs [aria-selected="true"] { color:var(--ink) !important; }
.stTabs [data-baseweb="tab-highlight"] { background-color: var(--ink); height:2px; }
.stTabs [data-baseweb="tab-border"] { background-color: var(--line); }

/* パネル：太枠カードをやめ、極細線に */
div[data-testid="stVerticalBlockBorderWrapper"] { border-color: var(--line) !important; border-radius: 4px; background: transparent; }
.ptitle { font-size:.82rem; font-weight:700; color:var(--ink); letter-spacing:.12em; margin:0 0 10px; padding-bottom:6px; border-bottom:1px solid var(--ink); }
.ptitle small { color:var(--faint); font-weight:500; margin-left:8px; letter-spacing:.04em; }
[data-testid="stExpander"] details { border:1px solid var(--line) !important; border-radius:4px; background:transparent; }
[data-testid="stExpander"] summary { color:var(--mute); }

/* 入力：ノート罫線風の下線 */
.stTextInput div[data-baseweb="input"], .stTextInput div[data-baseweb="base-input"] {
    background: transparent !important; border:0 !important; border-bottom:1px solid var(--line) !important; border-radius:0 !important; }
.stTextInput input { background: transparent !important; border:0 !important; box-shadow:none !important; color:var(--ink) !important;
    -webkit-text-fill-color: var(--ink) !important; border-radius:0 !important; padding-left:2px; }
.stTextInput input::placeholder { color: var(--faint) !important; -webkit-text-fill-color: var(--faint) !important; opacity:1 !important; }
.stTextInput div[data-baseweb="input"]:focus-within { border-bottom:1px solid var(--ink) !important; }
div[data-baseweb="select"] > div { background: var(--paper) !important; border:1px solid var(--line) !important; border-radius:6px !important; color:var(--ink) !important; }
.stCheckbox label span { color: var(--ink); }

/* KPT入力欄：淡いパステル × 細線 × くっきり黒文字 */
div[class*="st-key-kk_"] div[data-baseweb="input"] { background:#ECFDF5 !important; border:1px solid #6EE7B7 !important; border-radius:6px !important; }
div[class*="st-key-pp_"] div[data-baseweb="input"] { background:#FEF2F2 !important; border:1px solid #FCA5A5 !important; border-radius:6px !important; }
div[class*="st-key-tt_"] div[data-baseweb="input"] { background:#EFF6FF !important; border:1px solid #93C5FD !important; border-radius:6px !important; }
div[class*="st-key-kk_"] div[data-baseweb="base-input"], div[class*="st-key-kk_"] input { background:#ECFDF5 !important; }
div[class*="st-key-pp_"] div[data-baseweb="base-input"], div[class*="st-key-pp_"] input { background:#FEF2F2 !important; }
div[class*="st-key-tt_"] div[data-baseweb="base-input"], div[class*="st-key-tt_"] input { background:#EFF6FF !important; }
div[class*="st-key-kk_"] input, div[class*="st-key-pp_"] input, div[class*="st-key-tt_"] input {
    border:0 !important; box-shadow:none !important; padding-left:10px;
    color:#000000 !important; -webkit-text-fill-color:#000000 !important; caret-color:#000000 !important; color-scheme:light !important;
    font-weight:600 !important; }
div[class*="st-key-kk_"] input:focus, div[class*="st-key-pp_"] input:focus, div[class*="st-key-tt_"] input:focus {
    border:0 !important; box-shadow:none !important; -webkit-text-fill-color:#000000 !important; color:#000000 !important; }
div[class*="st-key-kk_"] input::placeholder, div[class*="st-key-pp_"] input::placeholder, div[class*="st-key-tt_"] input::placeholder {
    color:#71717A !important; -webkit-text-fill-color:#71717A !important; opacity:1 !important; font-weight:400; }
div[class*="st-key-kk_"] div[data-baseweb="input"]:focus-within { border-color:#10b981 !important; box-shadow:0 0 0 2px rgba(16,185,129,.18); }
div[class*="st-key-pp_"] div[data-baseweb="input"]:focus-within { border-color:#ef4444 !important; box-shadow:0 0 0 2px rgba(239,68,68,.18); }
div[class*="st-key-tt_"] div[data-baseweb="input"]:focus-within { border-color:#3b82f6 !important; box-shadow:0 0 0 2px rgba(59,130,246,.18); }
/* 保険：placeholderの先頭 [K]/[P]/[T] で判定（st-keyクラスが無い古いStreamlitでも効く） */
input[placeholder^="[K]"] { background:#ECFDF5 !important; color:#000000 !important; -webkit-text-fill-color:#000000 !important; caret-color:#000000 !important; color-scheme:light !important; border:0 !important; box-shadow:none !important; font-weight:600 !important; }
input[placeholder^="[K]"]::placeholder { color:#71717A !important; -webkit-text-fill-color:#71717A !important; opacity:1 !important; font-weight:400; }
div[data-baseweb="input"]:has(input[placeholder^="[K]"]), div[data-baseweb="base-input"]:has(input[placeholder^="[K]"]) { background:#ECFDF5 !important; }
div[data-baseweb="input"]:has(input[placeholder^="[K]"]) { border:1px solid #6EE7B7 !important; border-radius:6px !important; }
input[placeholder^="[P]"] { background:#FEF2F2 !important; color:#000000 !important; -webkit-text-fill-color:#000000 !important; caret-color:#000000 !important; color-scheme:light !important; border:0 !important; box-shadow:none !important; font-weight:600 !important; }
input[placeholder^="[P]"]::placeholder { color:#71717A !important; -webkit-text-fill-color:#71717A !important; opacity:1 !important; font-weight:400; }
div[data-baseweb="input"]:has(input[placeholder^="[P]"]), div[data-baseweb="base-input"]:has(input[placeholder^="[P]"]) { background:#FEF2F2 !important; }
div[data-baseweb="input"]:has(input[placeholder^="[P]"]) { border:1px solid #FCA5A5 !important; border-radius:6px !important; }
input[placeholder^="[T]"] { background:#EFF6FF !important; color:#000000 !important; -webkit-text-fill-color:#000000 !important; caret-color:#000000 !important; color-scheme:light !important; border:0 !important; box-shadow:none !important; font-weight:600 !important; }
input[placeholder^="[T]"]::placeholder { color:#71717A !important; -webkit-text-fill-color:#71717A !important; opacity:1 !important; font-weight:400; }
div[data-baseweb="input"]:has(input[placeholder^="[T]"]), div[data-baseweb="base-input"]:has(input[placeholder^="[T]"]) { background:#EFF6FF !important; }
div[data-baseweb="input"]:has(input[placeholder^="[T]"]) { border:1px solid #93C5FD !important; border-radius:6px !important; }
/* KPTの「＋」ボタンは小さく */
div[class*="st-key-addK_"] button, div[class*="st-key-addP_"] button, div[class*="st-key-addT_"] button {
    padding: 0 6px; min-height: 2.3rem; font-size:.8rem; }

/* ボタン：極細の黒枠ピル */
.stButton > button { border-radius:999px; border:1px solid var(--ink); background:transparent; color:var(--ink);
    font-weight:600; transition: background .15s ease, color .15s ease; box-shadow:none; }
.stButton > button p, .stButton > button span { color: var(--ink) !important; }
.stButton > button:hover { background: var(--ink); border-color: var(--ink); }
.stButton > button:hover p, .stButton > button:hover span { color: var(--paper) !important; }
.stButton > button:active { transform: scale(.97); }
.stDownloadButton > button { border-radius:999px; background:var(--ink); border:1px solid var(--ink); font-weight:700; }
.stDownloadButton > button p, .stDownloadButton > button span { color: var(--paper) !important; }
.stDownloadButton > button:hover { background:#3f3f46; }

/* ヒーロー（手帳ヘッダー） */
.hero { display:flex; align-items:center; justify-content:space-between; gap:18px; flex-wrap:wrap;
    background: transparent; border-top:1px solid var(--ink); border-bottom:1px solid var(--line); padding:14px 2px; margin: 10px 0 18px; }
.hero h3 { margin:0 0 2px; font-size:1.05rem; font-weight:700; color:var(--ink); }
.hero p { margin:0; color:var(--mute); font-size:.84rem; }
.stats { display:flex; gap:0; }
.stat { border-left:1px solid var(--line); padding:2px 22px; min-width:96px; text-align:left; }
.stat b { display:block; font-family:'DM Sans','Inter',sans-serif; font-size:1.5rem; color:var(--ink); font-weight:800; line-height:1.2; }
.stat span { font-size:.7rem; color:var(--mute); letter-spacing:.08em; }
.ring { --p: 0; width:58px; height:58px; border-radius:50%;
    background: conic-gradient(var(--ink) calc(var(--p) * 1%), #E4E4E7 0);
    display:flex; align-items:center; justify-content:center; }
.ring i { width:50px; height:50px; border-radius:50%; background:var(--paper); display:flex; align-items:center;
    justify-content:center; font-style:normal; font-family:'DM Sans','Inter',sans-serif; font-weight:700; font-size:.85rem; color:var(--ink); }

/* 週見出し */
.weekbar { display:grid; grid-template-columns: 1fr 2.3fr 2.7fr; gap:1rem; padding:8px 4px; margin: 6px 0 8px;
    border-top:1px solid var(--ink); border-bottom:1px solid var(--ink); font-weight:700; color:var(--ink); font-size:.78rem; letter-spacing:.12em; }

/* 日付セル（バレットジャーナル風） */
.datecell { position:relative; text-align:left; padding: 2px 0 4px; }
.datecell .md { font-family:'DM Sans','Inter',sans-serif; font-size:2rem; font-weight:800; color:var(--ink); letter-spacing:-.01em; line-height:1.1; }
.datecell.today .md { background: linear-gradient(transparent 62%, #DDE7DD 62%); }
.chips { display:flex; gap:6px; margin-top:6px; flex-wrap:wrap; }
.chip { display:inline-block; border:1px solid var(--ink); border-radius:999px; padding:0 10px; font-size:.72rem; font-weight:600; color:var(--ink); line-height:1.7; }
.chip.today-badge { letter-spacing:.1em; font-family:'DM Sans','Inter',sans-serif; font-weight:700; }
.mini { height:2px; background:#E4E4E7; margin:12px 0 4px; overflow:hidden; }
.mini i { display:block; height:100%; background:var(--ink); transition: width .4s ease; }
.minilabel { font-size:.72rem; color:var(--mute); }
.stamp { position:absolute; right:0; top:2px; transform: rotate(-12deg); border:1.5px solid var(--ink); color:var(--ink);
    font-weight:700; font-size:.72rem; letter-spacing:.08em; padding:1px 9px; border-radius:4px; background:transparent;
    animation: pop .5s cubic-bezier(.2,1.6,.4,1) both; }
@keyframes pop { from { transform: rotate(-12deg) scale(2); opacity:0 } to { transform: rotate(-12deg) scale(1); opacity:1 } }

/* みんなの広場（インデックスカード） */
.sq-head { color:var(--mute); font-size:.88rem; margin: 2px 0 14px; }
.peer { position:relative; background:#FFFEFC; border:1px solid var(--line); border-radius:4px; padding:20px 20px 14px;
    margin: 14px 0 6px; transition: border-color .2s ease; }
.peer:hover { border-color: var(--ink); }
.tape { position:absolute; top:-9px; left:24px; width:70px; height:16px; transform: rotate(-3deg); border-radius:2px;
    background-color: rgba(212,212,216,.75) !important; background-image:none !important; }
.peer-head { display:flex; align-items:center; gap:12px; flex-wrap:wrap; }
.avatar { width:42px; height:42px; border-radius:50%; background:var(--bg); border:1px solid var(--line); display:flex; align-items:center; justify-content:center; font-size:1.4rem; }
.pname { font-size:1.05rem; font-weight:700; color:var(--ink); flex:1; }
.pdate { border:1px solid var(--ink); border-radius:999px; padding:1px 12px; font-size:.76rem; color:var(--ink); font-weight:600; }
.peer-body { display:grid; grid-template-columns: 1fr 1.25fr; gap:18px; margin-top:14px; }
.sec { font-weight:700; font-size:.74rem; color:var(--mute); letter-spacing:.1em; margin-bottom:6px; }
.pt { display:flex; align-items:center; gap:8px; padding:5px 0; border-bottom:1px solid var(--line); font-size:.88rem; color:var(--ink); }
.pt .cb { width:16px; height:16px; border:1.2px solid var(--ink); border-radius:3px; display:inline-flex; align-items:center;
    justify-content:center; font-size:.65rem; color:var(--paper); flex:none; }
.pt.done .cb { background:var(--ink); }
.pt .ptx { flex:1; }
.pt.done .ptx { color:var(--faint); text-decoration:line-through; }
.pt .ok { font-size:.7rem; color:var(--mute); font-weight:600; }
.pk { border-radius:6px; padding:6px 10px; margin-bottom:6px; font-size:.86rem; font-weight:600; border:1px solid; color:#000000; }
.pk b { display:block; font-size:.66rem; letter-spacing:.1em; font-weight:700; color:var(--mute); }
.pk-k { border-color:#6EE7B7; background:#ECFDF5; }
.pk-p { border-color:#FCA5A5; background:#FEF2F2; }
.pk-t { border-color:#93C5FD; background:#EFF6FF; }
.share-note { color:var(--mute); font-size:.85rem; }
@media (max-width: 800px) { .peer-body, .weekbar { grid-template-columns: 1fr; } .stat { padding:2px 12px; } }
@media (prefers-reduced-motion: reduce) { .stamp { animation: none; } .stButton > button { transition:none; } }

/* 「マイ計画」左右2分割 */
[data-testid="stColumn"]:has(div[class*="st-key-plan_right"]), [data-testid="column"]:has(div[class*="st-key-plan_right"]) {
    border-left:1px solid var(--ink); padding-left:1.8rem !important; }
@media (max-width: 640px) {
  [data-testid="stColumn"]:has(div[class*="st-key-plan_right"]), [data-testid="column"]:has(div[class*="st-key-plan_right"]) {
      border-left:0; padding-left:0 !important; border-top:1px solid var(--ink); padding-top:1.2rem; margin-top:1rem; }
  div[class*="st-key-weeknav"] [data-testid="stHorizontalBlock"] { flex-direction:row !important; flex-wrap:nowrap !important; }
  div[class*="st-key-weeknav"] [data-testid="stColumn"], div[class*="st-key-weeknav"] [data-testid="column"] { min-width:0 !important; width:auto !important; flex:1 1 0 !important; }
}
.hero-mini { padding:10px 2px; margin:0 0 12px; }
.hero-mini .ring { width:48px; height:48px; } .hero-mini .ring i { width:40px; height:40px; font-size:.75rem; }
.hero-mini .stat { padding:2px 14px; min-width:70px; } .hero-mini .stat b { font-size:1.2rem; }
.sec-gap { margin-top:18px; }
.weeklabel { color:var(--mute); font-weight:600; font-family:'DM Sans','Inter',sans-serif; font-size:.85rem; margin:8px 0 4px; }

/* 1行スケジュール（行全体が透明ボタンでクリック可能） */
div[class*="st-key-dayrow_"] { position:relative; gap:0 !important; }
div[class*="st-key-dayrow_"]:hover .dayrow { background:rgba(24,24,27,.04); }
div[class*="st-key-daysel_"] { position:absolute !important; inset:0; z-index:3; margin:0 !important; width:100% !important; height:100%; }
div[class*="st-key-daysel_"] button { position:absolute; inset:0; width:100%; height:100%; opacity:0; cursor:pointer; border-radius:0; }
.dayrow { display:flex; align-items:center; gap:8px; padding:10px 6px; border-bottom:1px solid var(--line); }
.dayrow.sel { background:rgba(24,24,27,.06); box-shadow: inset 3px 0 0 var(--ink); }
.dr-md { font-family:'DM Sans','Inter',sans-serif; font-weight:800; font-size:1.05rem; color:var(--ink); min-width:3.3em; }
.dr-task { flex:1; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; color:var(--ink); font-size:.86rem; }
.dr-task.empty { color:var(--faint); }
.dr-count { font-family:'DM Sans','Inter',sans-serif; font-weight:700; font-size:.82rem; color:var(--mute); }

/* 右カラムの日付見出し・KPTタイトル */
.dayhead { position:relative; display:flex; align-items:center; gap:10px; flex-wrap:wrap; }
.dh-md { font-family:'DM Sans','Inter',sans-serif; font-size:2.1rem; font-weight:800; color:var(--ink); line-height:1.1; }
.dayhead.today .dh-md { background: linear-gradient(transparent 62%, #DDE7DD 62%); }
.kpt-title { display:flex; align-items:center; gap:8px; font-weight:700; font-size:.82rem; color:var(--ink); margin:2px 0 6px; letter-spacing:.04em; }
.kpt-title small { color:var(--faint); font-weight:500; }
.kchip { display:inline-flex; align-items:center; justify-content:center; width:20px; height:20px; border-radius:5px; color:#fff; font-size:.72rem; font-weight:800; font-family:'DM Sans',sans-serif; }
.kc-k { background:#10b981; } .kc-p { background:#ef4444; } .kc-t { background:#3b82f6; }

/* 認証・ユーザーバー */
.auth-hero { text-align:center; margin: 26px 0 18px; }
.auth-hero h2 { font-size:1.4rem; font-weight:700; color:var(--ink); margin:0 0 6px; }
.auth-hero p { color:var(--mute); margin:0; font-size:.9rem; }
[data-testid="stForm"] { border:1px solid var(--line); border-radius:4px; background:var(--paper); padding:18px; }
.userbar { color:var(--ink); font-weight:600; text-align:right; font-size:.88rem; }
.saved-note { color:var(--mute); font-size:.78rem; }
</style>
""", unsafe_allow_html=True)


# =========================================================
# 5b. PDF 生成
# =========================================================
def _char_weight(ch):
    """折り返し計算用の文字幅（全角=1.0、半角英数=0.6）"""
    o = ord(ch)
    return 0.6 if (o < 0x80 or 0xFF61 <= o <= 0xFF9F) else 1.0


def summarize_for_pdf(text, max_lines, max_chars_per_line, bullet=True, sep=" / "):
    """PDF描画専用の整形。画面上の入力データは変更しない。

    - 複数項目（改行・「・」箇条書き）は「・A / ・B」のように1つにつなげる
    - max_chars_per_line（全角換算）で折り返し、max_lines を超えたら末尾を「…」で切る
    - 返り値は描画する行のリスト（空入力なら []）
    """
    items = []
    for ln in str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        ln = re.sub(r"^[\s・•●○▪\-－*＊]+", "", ln).strip()
        if ln:
            items.append(ln)
    if not items or max_lines <= 0 or max_chars_per_line <= 0:
        return []
    joined = sep.join((("・" + it) if bullet else it) for it in items)

    lines, cur, w = [], "", 0.0
    for ch in joined:
        cw = _char_weight(ch)
        if cur and w + cw > max_chars_per_line:
            lines.append(cur.rstrip())
            cur, w = "", 0.0
            if ch == " ":
                continue
        cur += ch
        w += cw
    if cur.strip():
        lines.append(cur.rstrip())

    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1].rstrip(" /")
        while last and sum(_char_weight(c) for c in last) + 1.0 > max_chars_per_line:
            last = last[:-1]
        lines[-1] = last.rstrip(" /") + "…"
    return lines


def make_pdf(week_days, week_start, goals, size="A4"):
    """見開き1ページ（A4/B5 横）。すべての枠の座標・高さは固定値。
    設計は A4横(297×210mm)の座標系で行い、B5は等倍縮小（余白は中央寄せ）する。"""
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4, B5, landscape
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    from reportlab.pdfgen import canvas

    FONT = "HeiseiKakuGo-W5"
    try:
        pdfmetrics.getFont(FONT)
    except KeyError:
        pdfmetrics.registerFont(UnicodeCIDFont(FONT))

    INK, MUTE, LINE = "#18181B", "#71717A", "#CBD5E1"

    def clean(s):
        return "".join(ch for ch in str(s) if ord(ch) < 0x10000 and not (0x2600 <= ord(ch) <= 0x27BF) and ord(ch) != 0xFE0F)

    def swidth(s, fsize):
        return pdfmetrics.stringWidth(s, FONT, fsize)

    def fit_line(s, wmm, fsize):
        """最終ガード：幅(mm)を超える場合は末尾を「…」で切る"""
        s = clean(s)
        wpt = wmm * mm
        if swidth(s, fsize) <= wpt:
            return s
        while s and swidth(s + "…", fsize) > wpt:
            s = s[:-1]
        return s + "…"

    def cpl(wmm, fsize):
        """幅(mm)・フォントサイズ(pt)から、全角換算の1行あたり文字数"""
        return max(1, int(wmm * mm / fsize))

    # ---------- 固定レイアウト（mm） ----------
    W0, H0 = 297.0, 210.0
    CENTER = W0 / 2
    # 左ページ
    LX, LW = 10.0, 132.0
    S1_T, S1_Y0, S1_P = 22.5, 25.5, 6.2      # 年間目標 5行
    S2_T, S2_Y0, S2_P = 63.0, 65.5, 6.8      # 今月の目標 10行
    S3_T, S3_Y0, S3_P = 139.5, 142.0, 6.6    # アクション 2列×8行（15個表示）
    # 右ページ
    RX, RW = 155.0, 132.0
    HEAD_Y, HEAD_H = 19.0, 6.0
    ROW_Y0, ROW_P, ROW_H = 26.5, 24.5, 23.7  # 7日分 → 最下端 197.2mm
    DW, TW = 18.0, 44.0
    KW = RW - DW - TW                         # KPT領域の幅
    FOOT_Y = 206.5

    page = landscape(A4 if size == "A4" else B5)
    PW, PH = page
    sc = min(PW / (W0 * mm), PH / (H0 * mm))
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=page)
    c.setTitle("DEKICCHA 学習手帳")
    c.translate((PW - W0 * mm * sc) / 2, (PH - H0 * mm * sc) / 2)
    c.scale(sc, sc)

    def Y(v):
        return (H0 - v) * mm

    def text(x, y, s, fsize=8, color="#1e293b", align="l"):
        c.setFont(FONT, fsize)
        c.setFillColor(HexColor(color))
        if align == "c":
            c.drawCentredString(x * mm, Y(y), clean(s))
        else:
            c.drawString(x * mm, Y(y), clean(s))

    def tline(x, y, s, wmm, fsize, color="#1e293b"):
        text(x, y, fit_line(s, wmm, fsize), fsize, color)

    def box(x, ytop, w, h, fill=None, stroke=LINE, r=1.2, lw=0.4):
        if fill:
            c.setFillColor(HexColor(fill))
        if stroke:
            c.setStrokeColor(HexColor(stroke))
            c.setLineWidth(lw)
        c.roundRect(x * mm, Y(ytop + h), w * mm, h * mm, r * mm, stroke=1 if stroke else 0, fill=1 if fill else 0)

    def check(x, ytop, size_mm, done):
        box(x, ytop, size_mm, size_mm, fill=INK if done else None, stroke="#64748b", r=0.6)
        if done:
            c.setStrokeColor(HexColor("#ffffff"))
            c.setLineWidth(0.7)
            p = c.beginPath()
            p.moveTo((x + size_mm * 0.22) * mm, Y(ytop + size_mm * 0.55))
            p.lineTo((x + size_mm * 0.42) * mm, Y(ytop + size_mm * 0.78))
            p.lineTo((x + size_mm * 0.80) * mm, Y(ytop + size_mm * 0.25))
            c.drawPath(p, stroke=1, fill=0)

    def sec_title(x, y, label):
        c.setFillColor(HexColor(INK))
        c.rect(x * mm, Y(y + 0.6), 1.4 * mm, 4 * mm, stroke=0, fill=1)
        text(x + 3, y, label, 9, INK)

    def one_line(s, wmm, fsize):
        """目標欄などの1行トリミング（超過時は末尾「…」）"""
        lines = summarize_for_pdf(s, 1, cpl(wmm, fsize), bullet=False)
        return lines[0] if lines else ""

    # ---------- ヘッダー ----------
    c.setFillColor(HexColor(INK))
    c.rect(0, Y(14), W0 * mm, 14 * mm, stroke=0, fill=1)
    c.setFillColor(HexColor("#ECEAE4"))
    c.circle(12 * mm, Y(7), 1.6 * mm, stroke=0, fill=1)
    text(16, 9.2, "DEKICCHA", 13, "#ffffff")
    we = week_start + timedelta(days=6)
    text(48, 9, f"学習手帳   {week_start.year}/{md(week_start)} 〜 {md(we)}", 9, "#d4d4d8")

    c.setDash(2, 2)
    c.setStrokeColor(HexColor("#94a3b8"))
    c.setLineWidth(0.4)
    c.line(CENTER * mm, Y(18), CENTER * mm, Y(200))
    c.setDash()

    # ---------- 左ページ：目標（すべて固定行） ----------
    sec_title(LX, S1_T, "年間目標")
    for i in range(5):
        yt, rh = S1_Y0 + i * S1_P, S1_P - 0.8
        box(LX, yt, LW, rh)
        text(LX + 2, yt + rh * 0.7, f"{i + 1:02d}", 7, MUTE)
        tline(LX + 10, yt + rh * 0.7, one_line(goals["year"][i], LW - 12, 8), LW - 12, 8)

    sec_title(LX, S2_T, "今月の目標 ＆ 達成後の姿")
    GW = 60.0
    for i in range(10):
        yt, rh = S2_Y0 + i * S2_P, S2_P - 0.8
        g, v = goals["month"][i]
        box(LX, yt, GW, rh)
        text(LX + 2, yt + rh * 0.7, f"{i + 1:02d}", 7, MUTE)
        tline(LX + 9, yt + rh * 0.7, one_line(g, GW - 10, 7.5), GW - 10, 7.5)
        text(LX + GW + 2.5, yt + rh * 0.72, "→", 9, INK)
        VX = LX + GW + 8
        box(VX, yt, LW - GW - 8, rh)
        tline(VX + 2, yt + rh * 0.7, one_line(v, LW - GW - 11, 7.5), LW - GW - 11, 7.5)

    sec_title(LX, S3_T, "直近2週間のアクション")
    CW = (LW - 4) / 2
    acts = goals["actions"]
    for i in range(15):
        col, row = i // 8, i % 8            # 左列 1〜8、右列 9〜15
        xx = LX + col * (CW + 4)
        yt, rh = S3_Y0 + row * S3_P, S3_P - 0.8
        box(xx, yt, CW, rh)
        text(xx + 1.5, yt + rh * 0.7, f"{i + 1:02d}", 6.5, MUTE)
        check(xx + 7, yt + (rh - 3) / 2, 3, bool(acts[i][1]) and bool(str(acts[i][0]).strip()))
        tline(xx + 11.5, yt + rh * 0.7, one_line(acts[i][0], CW - 13, 7.5), CW - 13, 7.5)

    # ---------- 右ページ：1週間（7日×固定高） ----------
    box(RX, HEAD_Y, RW, HEAD_H, fill=INK, stroke=None)
    text(RX + 3, HEAD_Y + 4.2, "日付", 7.5, "#ffffff")
    text(RX + DW + 3, HEAD_Y + 4.2, "1日の予定", 7.5, "#ffffff")
    text(RX + DW + TW + 3, HEAD_Y + 4.2, "1日のKPT", 7.5, "#ffffff")

    KPAD, KGAP = 1.5, 1.5
    KCW = (KW - KPAD * 2 - KGAP) / 2          # 上段の1セル幅（K/P）
    K_TOP_H, K_BOT_H = 11.0, 9.2              # 上段(K,P) / 下段(T) の固定高
    KFS, KLEAD = 6.2, 3.0
    CHIP = 3.0

    def kpt_cell(x, ytop, w, h, letter, body, fill, stroke, chipcol, max_lines):
        box(x, ytop, w, h, fill=fill, stroke=stroke, r=0.9, lw=0.35)
        c.setFillColor(HexColor(chipcol))
        c.roundRect((x + 0.7) * mm, Y(ytop + 0.7 + CHIP), CHIP * mm, CHIP * mm, 0.6 * mm, stroke=0, fill=1)
        text(x + 0.7 + CHIP / 2, ytop + 0.7 + CHIP * 0.78, letter, 5.5, "#ffffff", "c")
        tw = w - CHIP - 2.2
        for j, ln in enumerate(summarize_for_pdf(body, max_lines, cpl(tw, KFS))):
            tline(x + CHIP + 1.4, ytop + 3.1 + j * KLEAD, ln, tw, KFS, "#000000")

    for i in range(7):
        day = week_days[i]
        d = day["date"]
        yt = ROW_Y0 + i * ROW_P
        box(RX, yt, RW, ROW_H, stroke=LINE)
        c.setStrokeColor(HexColor(LINE))
        c.setLineWidth(0.4)
        for vx in (RX + DW, RX + DW + TW):
            c.line(vx * mm, Y(yt), vx * mm, Y(yt + ROW_H))

        # 日付
        text(RX + 2, yt + 7.5, md(d), 10.5, INK)
        text(RX + 2, yt + 12.5, f"({WEEKDAYS[d.weekday()]})", 8, "#475569")
        mood = day["mood"].split(" ", 1)[-1] if day["mood"] else ""
        for j, ln in enumerate(summarize_for_pdf(mood, 2, cpl(DW - 3, 6.2), bullet=False)):
            tline(RX + 2, yt + 17.5 + j * 3.0, ln, DW - 3, 6.2, MUTE)

        # 予定（最大6行。超過分は「+他N件」）
        tasks = day["tasks"]
        TFS, TLEAD = 7, 3.6
        t_wmm = TW - 9.0
        if len(tasks) > 6:
            shown, rest = tasks[:5], len(tasks) - 5
        else:
            shown, rest = tasks, 0
        per = 2 if len(tasks) <= 3 else 1
        ly = 0
        for t in shown:
            lines = summarize_for_pdf(t["text"], per, cpl(t_wmm, TFS), bullet=False) or [""]
            by = yt + 4.0 + ly * TLEAD
            check(RX + DW + 2, by - 2.4, 2.8, t["done"])
            for j, ln in enumerate(lines):
                tline(RX + DW + 6, by + j * TLEAD, ln, t_wmm, TFS, "#A1A1AA" if t["done"] else "#1e293b")
            ly += len(lines)
        if rest:
            text(RX + DW + 6, yt + 4.0 + 5 * TLEAD, f"+他{rest}件", 6.2, MUTE)

        # KPT：上段 K | P、下段 T
        kx = RX + DW + TW + KPAD
        ky = yt + 1.2
        kpt_cell(kx, ky, KCW, K_TOP_H, "K", day["k"], "#ECFDF5", "#6EE7B7", "#10b981", 3)
        kpt_cell(kx + KCW + KGAP, ky, KCW, K_TOP_H, "P", day["p"], "#FEF2F2", "#FCA5A5", "#ef4444", 3)
        kpt_cell(kx, ky + K_TOP_H + 1.0, KW - KPAD * 2, K_BOT_H, "T", day["t"], "#EFF6FF", "#93C5FD", "#3b82f6", 2)

    text(CENTER, FOOT_Y, "決めるのは自分。シートは、計画をつくる『ものさし』です。", 7, "#94a3b8", "c")
    c.showPage()
    c.save()
    return buf.getvalue()


# =========================================================
# 5c. 画面部品
# =========================================================
def kpt_inputs(cat, ds, label, hint):
    """K/P/Tの1カテゴリ分のタイトル＋1行入力欄（最大5つ）。さらに追加できるなら True を返す"""
    pref, ncount = KPT_CFG[cat]
    n = st.session_state.get(f"{ncount}{ds}", 1)
    name = {"k": "Keep", "p": "Problem", "t": "Try"}[cat]
    st.markdown(
        f'<div class="kpt-title"><span class="kchip kc-{cat}">{label}</span>{name}<small>{hint}</small></div>',
        unsafe_allow_html=True,
    )
    for i in range(n):
        st.text_input(
            label, key=f"{pref}{ds}_{i}", label_visibility="collapsed",
            placeholder=f"[{label}] {hint}" if i == 0 else f"[{label}] {i + 1}つめ",
        )
    return n < KPT_MAX


def select_day(ds):
    st.session_state.selected_day = ds


def month_row(i):
    a, ar, b = st.columns([1, 0.12, 1.1])
    a.text_input("goal", key=f"mg_{i}", placeholder=f"{i + 1:02d} 今月の目標", label_visibility="collapsed")
    ar.markdown("<div style='text-align:center;padding-top:8px;color:#18181B;font-weight:700;'>→</div>", unsafe_allow_html=True)
    b.text_input("vision", key=f"mv_{i}", placeholder="達成した後どうなりたい？", label_visibility="collapsed")


def action_row(i):
    a, b = st.columns([0.12, 0.88])
    a.checkbox("done", key=f"bd_{i}", label_visibility="collapsed")
    b.text_input("action", key=f"ba_{i}", placeholder=f"{i + 1:02d} やること…", label_visibility="collapsed")


def render_day_list(week_dates, sel_ds):
    """左カラム：月〜日の1行サマリー。行全体がクリック領域（透明ボタンを重ねる）"""
    for d in week_dates:
        ds = d.isoformat()
        total, done = day_counts(ds)
        first = next((str(val(f"tx_{ds}_{k}", "")).strip() for k in range(MAX_TASKS) if str(val(f"tx_{ds}_{k}", "")).strip()), "")
        cls = ("sel " if ds == sel_ds else "") + ("today" if d == TODAY else "")
        badge = '<span class="chip today-badge">TODAY</span>' if d == TODAY else ""
        task_html = f'<span class="dr-task">{esc(first)}</span>' if first else '<span class="dr-task empty">—</span>'
        with st.container(key=f"dayrow_{ds}"):
            st.markdown(
                f'<div class="dayrow {cls}"><span class="dr-md">{md(d)}</span>'
                f'<span class="chip">{WEEKDAYS[d.weekday()]}</span>{badge}{task_html}'
                f'<span class="dr-count">{done}/{total}</span></div>',
                unsafe_allow_html=True,
            )
            st.button("この日を開く", key=f"daysel_{ds}", on_click=select_day, args=(ds,))


def render_day_detail(d, nxt, week_dates):
    """右カラム：選択中の日の気分・予定・KPT"""
    ds = d.isoformat()
    total, done = day_counts(ds)
    complete = total > 0 and done == total
    pct = int(done / total * 100) if total else 0
    is_today = d == TODAY

    h1, h2 = st.columns([1.3, 1], vertical_alignment="center")
    with h1:
        stamp = '<div class="stamp">できた！</div>' if complete else ""
        badge = '<span class="chip today-badge">TODAY</span>' if is_today else ""
        st.markdown(
            f'<div class="dayhead {"today" if is_today else ""}">{stamp}'
            f'<span class="dh-md">{md(d)}</span><span class="chip">{WEEKDAYS[d.weekday()]}</span>{badge}</div>'
            f'<div class="mini"><i style="width:{pct}%"></i></div>'
            f'<div class="minilabel">{done} / {total} できた</div>',
            unsafe_allow_html=True,
        )
    with h2:
        st.selectbox("気分", MOODS, index=None, placeholder="今日の気分は？", key=f"mood_{ds}", label_visibility="collapsed")

    s1, s2 = st.columns([1.3, 1], vertical_alignment="center")
    if s1.button("💾 今週の記録を保存する", key="save_week_btn", use_container_width=True):
        save_week(week_dates)
    s2.markdown(
        f'<div class="saved-note">{"最終保存 " + st.session_state.week_saved_at if st.session_state.get("week_saved_at") else "押したときだけ保存されます"}</div>',
        unsafe_allow_html=True,
    )

    # ---- 1日の予定計画 ----
    st.markdown('<div class="ptitle sec-gap">📋 1日の予定計画<small>最大6つ</small></div>', unsafe_allow_html=True)
    n = st.session_state.get(f"nt_{ds}", 3)
    for k in range(n):
        a, b = st.columns([0.1, 0.9])
        a.checkbox("done", key=f"td_{ds}_{k}", label_visibility="collapsed")
        b.text_input("task", key=f"tx_{ds}_{k}", placeholder="やること…", label_visibility="collapsed")
    if n < MAX_TASKS:
        st.button("＋ 追加", key=f"add_{ds}", on_click=add_task, args=(ds,))

    # ---- KPTの振り返り（上段 K | P、下段 T） ----
    st.markdown('<div class="ptitle sec-gap">📝 KPTの振り返り<small>項目ごとに最大5つ</small></div>', unsafe_allow_html=True)
    kc1, kc2 = st.columns(2, gap="small")
    with kc1:
        if kpt_inputs("k", ds, "K", "できたこと・うまくいった工夫"):
            st.button("＋ Kを追加", key=f"addK_{ds}", on_click=add_kpt, args=("k", ds))
    with kc2:
        if kpt_inputs("p", ds, "P", "課題・時間不足"):
            st.button("＋ Pを追加", key=f"addP_{ds}", on_click=add_kpt, args=("p", ds))
    can_add_t = kpt_inputs("t", ds, "T", "明日の修正案")
    t1, t2 = st.columns([1, 1.6], gap="small")
    if can_add_t:
        t1.button("＋ Tを追加", key=f"addT_{ds}", on_click=add_kpt, args=("t", ds))
    if kpt_items("t", ds):
        t2.button("🔁 Tを明日の計画に入れる", key=f"carry_{ds}", on_click=carry_over, args=(ds, nxt.isoformat(), d))


def check_celebrations(week_dates):
    ss = st.session_state
    for d in week_dates:
        ds = d.isoformat()
        total, done = day_counts(ds)
        if total > 0 and total == done:
            if ds not in ss.celebrated:
                ss.celebrated.add(ds)
                st.balloons()
                st.toast(f"{md(d)} 全部できた！おつかれさま 🎉")
        else:
            ss.celebrated.discard(ds)


def peer_card_html(p, i):
    rot = "-0.5deg" if i % 2 == 0 else "0.6deg"
    tasks = ""
    for t in p["tasks"]:
        if not str(t["text"]).strip():
            continue
        cls = "done" if t["done"] else ""
        mark = "✓" if t["done"] else ""
        ok = '<span class="ok">✨ できた！</span>' if t["done"] else ""
        tasks += f'<div class="pt {cls}"><span class="cb">{mark}</span><span class="ptx">{esc(t["text"])}</span>{ok}</div>'
    kpt = ""
    for key, label, cls in (("k", "Keep", "k"), ("p", "Problem", "p"), ("t", "Try", "t")):
        if str(p[key]).strip():
            kpt += f'<div class="pk pk-{cls}"><b>{label}</b>{esc_ml(bulletize(p[key]))}</div>'
    return (
        f'<div class="peer" style="--rot:{rot}"><div class="tape" style="background-color:{p["tape"]}"></div>'
        f'<div class="peer-head"><div class="avatar">{p["avatar"]}</div><div class="pname">{esc(p["name"])}</div>'
        f'<div class="pdate">{esc(p["date"])} {esc(p["mood"])}</div></div>'
        f'<div class="peer-body"><div><div class="sec">📋 今日の計画</div>{tasks or "<div class=sec>まだ計画なし</div>"}</div>'
        f'<div><div class="sec">KPT</div>{kpt or "<div class=sec>まだ振り返りなし</div>"}</div></div></div>'
    )


# =========================================================
# 6. ログイン / 新規登録画面
# =========================================================
def auth_screen():
    st.markdown(
        '<div class="brand"><span class="dot"></span><span class="name">DEKICCHA</span>'
        '<span class="brand-sub sub">学習計画・KPT プラットフォーム</span></div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="auth-hero"><h2>おかえり。今日もいっちょやってみよう</h2>'
        '<p>決めるのは自分。シートは、計画をつくる『ものさし』です。</p></div>',
        unsafe_allow_html=True,
    )
    _, mid, _ = st.columns([1, 1.5, 1])
    with mid:
        t_login, t_reg = st.tabs(["🔑 ログイン", "✨ 新規登録"])

        with t_login:
            with st.form("login_form"):
                email = st.text_input("メールアドレス", key="li_email", placeholder="you@example.com")
                pw = st.text_input("パスワード", type="password", key="li_pw")
                submitted = st.form_submit_button("ログイン", use_container_width=True)
            if submitted:
                email = email.strip().lower()
                if not EMAIL_RE.match(email) or not pw:
                    st.error("メールアドレスとパスワードを入力してください。")
                else:
                    pw_hash = hash_pw(pw)
                    with st.spinner("ログイン中…"):
                        res = call_gas("login", {"email": email, "password_hash": pw_hash})
                    if res.get("ok"):
                        load_user_data(res, email, str(res.get("nickname") or "ななし"), pw_hash)
                        st.rerun()
                    else:
                        st.error(err_text(res))

        with t_reg:
            with st.form("register_form"):
                r_email = st.text_input("メールアドレス", key="rg_email", placeholder="you@example.com")
                r_nick = st.text_input("ニックネーム（広場に表示されます）", key="rg_nick", max_chars=20)
                r_pw = st.text_input("パスワード（8文字以上）", type="password", key="rg_pw")
                r_pw2 = st.text_input("パスワード（確認）", type="password", key="rg_pw2")
                reg_submitted = st.form_submit_button("登録する", use_container_width=True)
            if reg_submitted:
                r_email = r_email.strip().lower()
                r_nick = r_nick.strip()
                if not EMAIL_RE.match(r_email):
                    st.error("メールアドレスの形式が正しくありません。")
                elif not r_nick:
                    st.error("ニックネームを入力してください。")
                elif len(r_pw) < 8:
                    st.error("パスワードは8文字以上にしてください。")
                elif r_pw != r_pw2:
                    st.error("確認用パスワードが一致しません。")
                else:
                    with st.spinner("登録中…"):
                        res = call_gas("register", {"email": r_email, "password_hash": hash_pw(r_pw), "nickname": r_nick})
                    if res.get("ok"):
                        st.success("登録できました！「ログイン」タブからログインしてね 🎉")
                    else:
                        st.error(err_text(res))


if not st.session_state.user:
    auth_screen()
    st.stop()

user = st.session_state.user

# =========================================================
# 7. メイン画面
# =========================================================
hb1, hb2 = st.columns([5, 2], vertical_alignment="center")
hb1.markdown(
    '<div class="brand"><span class="dot"></span><span class="name">DEKICCHA</span>'
    '<span class="brand-sub sub">学習計画・KPT プラットフォーム</span></div>',
    unsafe_allow_html=True,
)
with hb2:
    u1, u2 = st.columns([1.5, 1], vertical_alignment="center")
    u1.markdown(f'<div class="userbar">👤 {esc(user["nickname"])} さん</div>', unsafe_allow_html=True)
    u2.button("ログアウト", key="logout_btn", on_click=logout, use_container_width=True)

tab_plan, tab_square, tab_pdf = st.tabs(["📅 マイ計画", "👥 みんなの広場", "📄 手帳PDF・印刷"])
ws = st.session_state.week_start
week_dates = [ws + timedelta(days=i) for i in range(7)]

# =========================================================
# TAB 1: マイ計画
# =========================================================
with tab_plan:
    sel_ds = st.session_state.selected_day
    sel_d = date.fromisoformat(sel_ds)
    left, right = st.columns([45, 55], gap="large")

    # ================= 左カラム：目標 ＋ 今週の1行スケジュール =================
    with left:
        with st.container(key="plan_left"):
            wt = sum(day_counts(d.isoformat())[0] for d in week_dates)
            wd = sum(day_counts(d.isoformat())[1] for d in week_dates)
            wp = int(wd / wt * 100) if wt else 0
            tt, td_ = day_counts(TODAY.isoformat())
            if wt == 0:
                msg = "まずは今日の1つめを決めよう。"
            elif wp >= 80:
                msg = "いいペース！この調子で。"
            elif wp >= 40:
                msg = "半分は見えてきた。"
            else:
                msg = "ゆっくりでも一歩ずつ。"
            st.markdown(
                f'<div class="hero hero-mini"><div style="display:flex;align-items:center;gap:14px;">'
                f'<div class="ring" style="--p:{wp}"><i>{wp}%</i></div>'
                f'<div><h3>今週の「できた」 {wd} / {wt}</h3><p>{msg}</p></div></div>'
                f'<div class="stats"><div class="stat"><b>{td_}/{tt}</b><span>今日</span></div>'
                f'<div class="stat"><b>{streak()}日</b><span>連続記録</span></div></div></div>',
                unsafe_allow_html=True,
            )

            with st.expander("🎯 年間目標"):
                for i in range(5):
                    a, b = st.columns([0.14, 0.86])
                    a.markdown(f"<div style='padding-top:8px;color:#71717A;font-weight:700;font-family:DM Sans,sans-serif;'>0{i + 1}</div>", unsafe_allow_html=True)
                    b.text_input("year", key=f"yg_{i}", placeholder="今年の大きな目標…", label_visibility="collapsed")
            with st.expander("🌱 今月の目標 ＆ 達成後の姿"):
                for i in range(10):
                    month_row(i)
            with st.expander("⚡ 直近2週間のアクション"):
                for i in range(15):
                    action_row(i)

            gs1, gs2 = st.columns([1.2, 1], vertical_alignment="center")
            if gs1.button("💾 目標を保存する", key="save_goals_btn", use_container_width=True):
                save_goals()
            gs2.markdown(
                f'<div class="saved-note">{"最終保存 " + st.session_state.goals_saved_at if st.session_state.get("goals_saved_at") else "押したときだけ保存されます"}</div>',
                unsafe_allow_html=True,
            )

            st.markdown('<div class="ptitle sec-gap">今週のスケジュール<small>日をタップで右に表示</small></div>', unsafe_allow_html=True)
            with st.container(key="weeknav"):
                n1, n2, n3 = st.columns(3)
                n1.button("◀ 前の週", on_click=shift_week, args=(-7,), use_container_width=True)
                n2.button("今週", on_click=this_week, use_container_width=True)
                n3.button("次の週 ▶", on_click=shift_week, args=(7,), use_container_width=True)
            st.markdown(
                f"<div class='weeklabel'>{ws.year}/{md(ws)} 〜 {md(ws + timedelta(days=6))}</div>",
                unsafe_allow_html=True,
            )
            render_day_list(week_dates, sel_ds)

    # ================= 右カラム：選択中の日の詳細 ＆ 横並びKPT =================
    with right:
        with st.container(key="plan_right"):
            render_day_detail(sel_d, sel_d + timedelta(days=1), week_dates)

    check_celebrations(week_dates)

# =========================================================
# TAB 2: みんなの広場
# =========================================================
with tab_square:
    st.markdown(
        '<div class="sq-head">みんなの今日のKPTをのぞいてみよう。リアクションで「いいね」を送れます。</div>',
        unsafe_allow_html=True,
    )
    s1, s2, _ = st.columns([1.6, 1, 2])
    s1.button("📮 今日の記録を広場にシェアする", on_click=share_today, use_container_width=True)
    s2.button("🔄 広場を更新", on_click=refresh_square, use_container_width=True)

    posts = st.session_state.peer_posts
    if not posts:
        st.info("まだ投稿がありません。最初のシェアをしてみよう ✨")
    for row in range(0, len(posts), 2):
        cols = st.columns(2, gap="large")
        for j in range(2):
            idx = row + j
            if idx >= len(posts):
                break
            p = posts[idx]
            with cols[j]:
                st.markdown(peer_card_html(p, idx), unsafe_allow_html=True)
                bcols = st.columns(len(REACTS))
                for bc, (emo, label) in zip(bcols, REACTS):
                    bc.button(f"{emo} {p['reacts'][emo]} {label}", key=f"react_{idx}_{emo}",
                              on_click=react, args=(idx, emo), use_container_width=True)

# =========================================================
# TAB 3: 手帳PDF・印刷
# =========================================================
with tab_pdf:
    with st.container(border=True):
        st.markdown('<div class="ptitle">見開きPDFを出力<small>目標ページ＋1週間ページ</small></div>', unsafe_allow_html=True)
        st.caption(f"出力する週：{ws.year}/{md(ws)} 〜 {md(ws + timedelta(days=6))}（「マイ計画」の週ナビで変更できます）")
        size = st.radio("用紙サイズ", ["A4", "B5"], horizontal=True, key="pdf_size")

        goals = {
            "year": [str(val(f"yg_{i}", "")) for i in range(5)],
            "month": [(str(val(f"mg_{i}", "")), str(val(f"mv_{i}", ""))) for i in range(10)],
            "actions": [(str(val(f"ba_{i}", "")), bool(val(f"bd_{i}", False))) for i in range(15)],
        }
        if st.button("🖨️ PDFをつくる", key="make_pdf_btn"):
            try:
                st.session_state.pdf_bytes = make_pdf([collect_day(d) for d in week_dates], ws, goals, size=size)
                st.session_state.pdf_name = f"dekiccha_{ws:%Y%m%d}_{size}.pdf"
            except ModuleNotFoundError:
                st.error("PDF出力に必要な reportlab が入っていません。requirements.txt に `reportlab` を追加してください。")
        if st.session_state.get("pdf_bytes"):
            st.success("できました！ダウンロードして印刷してね 🎉")
            st.download_button("⬇️ PDFをダウンロード", data=st.session_state.pdf_bytes,
                               file_name=st.session_state.pdf_name, mime="application/pdf")

st.markdown(f'<div class="saved-note" style="text-align:center;margin-top:28px">DEKICCHA UI {APP_VERSION}</div>', unsafe_allow_html=True)

# 入力値を保存（週切り替え時の消失防止）
for _k in list(st.session_state.keys()):
    if isinstance(_k, str) and _k.startswith(KEEP_PREFIXES):
        st.session_state.store[_k] = st.session_state[_k]
