import html
from datetime import date, datetime, timedelta, timezone
from io import BytesIO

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
REACTS = [("👏", "すごい！"), ("🔥", "燃えてる！"), ("🙌", "わかる！")]

# ウィジェットのキー接頭辞（週を切り替えても入力が消えないよう保持する）
KEEP_PREFIXES = ("yg_", "mg_", "mv_", "ba_", "bd_", "mood_", "td_", "tx_", "kk_", "pp_", "tt_", "nt_")


def esc(s):
    return html.escape(str(s or ""))


def monday_of(d):
    return d - timedelta(days=d.weekday())


def md(d):
    return f"{d.month:02d}/{d.day:02d}"


def val(key, default=""):
    v = st.session_state.get(key, default)
    return default if v is None else v


# =========================================================
# 1. 初期データ
# =========================================================
def seed():
    ss = st.session_state
    if ss.get("seeded"):
        return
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
    ss[f"kk_{y}"] = "朝の30分で英単語完璧にできた！"
    ss[f"pp_{y}"] = "数学の応用問題に時間かかりすぎた"
    ss[f"tt_{y}"] = "明日はタイマーで20分測ってやる！"

    t0 = TODAY.isoformat()
    ss[f"mood_{t0}"] = "😴 眠い..."
    for k, t in enumerate(["英単語 100個復習", f"英語長文 1題 ({md(TODAY - timedelta(days=1))} T反映)", "物理演習"]):
        ss[f"tx_{t0}_{k}"] = t
        ss[f"td_{t0}_{k}"] = False

    ss.week_start = monday_of(TODAY)
    ss.celebrated = set()
    ss.peer_posts = [
        {"name": "ゆうと (Yuto)", "avatar": "👦🏻", "date": "12/2 (水)", "mood": "🔥 集中モード",
         "tasks": [{"text": "数学IIA 5問", "done": True}, {"text": "英単語 100個", "done": True}, {"text": "現代文", "done": False}],
         "k": "朝の30分で英単語完璧にできた！", "p": "数学の応用問題に時間かかりすぎた", "t": "明日はタイマーで20分測ってやる！",
         "reacts": {"👏": 8, "🔥": 15, "🙌": 5}, "tape": "rgba(74,222,128,.55)", "mine": False},
        {"name": "さくら (Sakura)", "avatar": "👧🏻", "date": "12/2 (水)", "mood": "😊 充実！",
         "tasks": [{"text": "英文法 1章", "done": True}, {"text": "世界史 2ページ", "done": True}, {"text": "物理 演習", "done": True}],
         "k": "世界史の暗記がめっちゃ進んだ！", "p": "夜にスマホ触って30分ロスした", "t": "勉強中はスマホを別の部屋に置く！",
         "reacts": {"👏": 12, "🔥": 8, "🙌": 4}, "tape": "rgba(244,114,182,.55)", "mine": False},
        {"name": "けんた (Kenta)", "avatar": "🧑🏻", "date": "12/2 (水)", "mood": "😴 眠い...",
         "tasks": [{"text": "数学IIA 5問", "done": True}, {"text": "現代文", "done": False}],
         "k": "朝起きて机に向かうことはできた", "p": "睡眠不足で集中力が続かなかった", "t": "今日は23時に寝て明日リベンジする！",
         "reacts": {"👏": 10, "🔥": 4, "🙌": 7}, "tape": "rgba(251,191,36,.55)", "mine": False},
    ]
    ss.seeded = True


seed()

# 週を切り替えると、画面に出ないウィジェットの値が消える仕様への対策
_store = st.session_state.setdefault("store", {})
for _k, _v in _store.items():
    if _k not in st.session_state:
        st.session_state[_k] = _v


# =========================================================
# 2. データ集計・コールバック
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
    t = str(val(f"tt_{ds}", "")).strip()
    if not t:
        return
    for k in range(MAX_TASKS):
        if not str(val(f"tx_{next_ds}_{k}", "")).strip():
            st.session_state[f"tx_{next_ds}_{k}"] = f"{t} ({md(d)} T反映)"
            st.session_state[f"td_{next_ds}_{k}"] = False
            st.session_state[f"nt_{next_ds}"] = max(st.session_state.get(f"nt_{next_ds}", 3), k + 1)
            st.toast("明日の計画に入れたよ 🔁")
            return
    st.toast("明日の枠がいっぱいです")


def shift_week(days):
    st.session_state.week_start = st.session_state.week_start + timedelta(days=days)


def this_week():
    st.session_state.week_start = monday_of(TODAY)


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
        "k": str(val(f"kk_{ds}", "")),
        "p": str(val(f"pp_{ds}", "")),
        "t": str(val(f"tt_{ds}", "")),
    }


def share_today(name):
    day = collect_day(TODAY)
    d = TODAY
    post = {
        "name": name or "あなた", "avatar": "🧑‍🎓",
        "date": f"{d.month}/{d.day} ({WEEKDAYS[d.weekday()]})",
        "mood": day["mood"] or "🙂 ふつう",
        "tasks": day["tasks"], "k": day["k"], "p": day["p"], "t": day["t"],
        "reacts": {"👏": 0, "🔥": 0, "🙌": 0}, "tape": "rgba(56,189,248,.55)", "mine": True,
    }
    st.session_state.peer_posts = [post] + [p for p in st.session_state.peer_posts if not p["mine"]]
    st.toast("広場にシェアしました 🎉")


def react(idx, emoji):
    st.session_state.peer_posts[idx]["reacts"][emoji] += 1


# =========================================================
# 3. CSS（シックなダーク × 手帳の遊び心）
# =========================================================
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Zen+Maru+Gothic:wght@400;500;700;900&display=swap');
.stApp, .stApp input, .stApp textarea, .stApp button, .stMarkdown, .stApp label {
    font-family: 'Zen Maru Gothic', 'Hiragino Maru Gothic ProN', 'Hiragino Sans', sans-serif;
}
.stApp { background: #131720; color: #e2e8f0; }
.block-container { padding-top: 1.2rem; padding-bottom: 4rem; max-width: 1400px; }
header[data-testid="stHeader"] { background: transparent; }

/* ブランド */
.brand { display:flex; align-items:center; gap:12px; padding-bottom:10px; margin-bottom:6px; }
.brand .dot { width:14px; height:14px; border-radius:50%; background:#38bdf8; box-shadow: 14px 6px 0 -3px #818cf8;
    animation: bob 3.2s ease-in-out infinite; }
@keyframes bob { 0%,100% { transform: translateY(0) } 50% { transform: translateY(-4px) } }
.brand .name { font-size:1.45rem; font-weight:900; color:#fff; letter-spacing:.06em; margin-left:10px; }
.brand .sub { color:#94a3b8; font-size:.95rem; border-left:1px solid #334155; padding-left:12px; }

/* タブ */
.stTabs [data-baseweb="tab-list"] { gap: 10px; border-bottom: 1px solid #263041; }
.stTabs [data-baseweb="tab"] { color:#94a3b8; font-weight:700; font-size:1rem; padding: 8px 14px; }
.stTabs [aria-selected="true"] { color:#38bdf8 !important; }
.stTabs [data-baseweb="tab-highlight"] { background-color:#38bdf8; }

/* パネル */
div[data-testid="stVerticalBlockBorderWrapper"] { border-radius: 14px; border-color: #2a3447 !important; background: #181e2a; }
.ptitle { font-size:.98rem; font-weight:900; color:#f8fafc; margin:0 0 8px; }
.ptitle small { color:#64748b; font-weight:500; margin-left:6px; }

/* 入力 */
.stTextInput input { background:#131720 !important; border:1px solid #2f3b50 !important; color:#e2e8f0 !important;
    border-radius:10px !important; }
.stTextInput input:focus { border-color:#38bdf8 !important; box-shadow: 0 0 0 1px #38bdf8 !important; }
.stTextInput input::placeholder { color:#566178 !important; }
div[class*="st-key-kk_"] input { border-color:#10b981 !important; background:rgba(16,185,129,.10) !important; color:#6ee7b7 !important; }
div[class*="st-key-pp_"] input { border-color:#ef4444 !important; background:rgba(239,68,68,.10) !important; color:#fca5a5 !important; }
div[class*="st-key-tt_"] input { border-color:#3b82f6 !important; background:rgba(59,130,246,.10) !important; color:#93c5fd !important; }

/* ボタン */
.stButton > button { border-radius: 999px; border:1px solid #334155; background:#1c2433; color:#cbd5e1;
    font-weight:700; transition: transform .15s ease, border-color .15s ease, background .15s ease; }
.stButton > button:hover { border-color:#38bdf8; color:#38bdf8; transform: translateY(-2px) rotate(-1deg); background:#1a2a3a; }
.stButton > button:active { transform: scale(.96); }
.stDownloadButton > button { border-radius:999px; background:#38bdf8; color:#0b1220; border:0; font-weight:900; }
.stDownloadButton > button:hover { background:#7dd3fc; color:#0b1220; transform: translateY(-2px) rotate(-1deg); }

/* ヒーロー */
.hero { display:flex; align-items:center; justify-content:space-between; gap:18px; flex-wrap:wrap;
    background: linear-gradient(135deg, #1a2333 0%, #18202e 60%, #1b2a3d 100%);
    border:1px solid #2a3447; border-radius:16px; padding:16px 20px; margin: 8px 0 14px; }
.hero h3 { margin:0 0 2px; font-size:1.2rem; font-weight:900; color:#fff; }
.hero p { margin:0; color:#94a3b8; font-size:.88rem; }
.stats { display:flex; gap:12px; flex-wrap:wrap; }
.stat { background:#131720; border:1px solid #2a3447; border-radius:14px; padding:8px 14px; min-width:104px; text-align:center; }
.stat b { display:block; font-size:1.35rem; color:#38bdf8; font-weight:900; }
.stat span { font-size:.72rem; color:#94a3b8; }
.ring { --p: 0; width:64px; height:64px; border-radius:50%;
    background: conic-gradient(#38bdf8 calc(var(--p) * 1%), #2a3447 0);
    display:flex; align-items:center; justify-content:center; }
.ring i { width:50px; height:50px; border-radius:50%; background:#131720; display:flex; align-items:center;
    justify-content:center; font-style:normal; font-weight:900; font-size:.9rem; color:#e2e8f0; }

/* 週見出し */
.weekbar { display:grid; grid-template-columns: 1fr 2.3fr 2.7fr; gap:1rem; padding:10px 16px; margin: 4px 0 8px;
    background:#2b3548; border-radius:12px; font-weight:900; color:#e2e8f0; font-size:.95rem; }

/* 日付セル */
.datecell { position:relative; text-align:center; padding: 6px 0 4px; }
.datecell .md { font-size:1.45rem; font-weight:900; color:#f1f5f9; letter-spacing:.02em; }
.datecell .wk { color:#94a3b8; font-weight:700; margin-left:4px; font-size:1rem; }
.datecell.today .md { color:#38bdf8; }
.today-badge { display:inline-block; background:#38bdf8; color:#0b1220; font-size:.66rem; font-weight:900;
    border-radius:999px; padding:1px 8px; margin-left:6px; vertical-align:middle; }
.mini { height:6px; border-radius:99px; background:#2a3447; margin:8px 14px 2px; overflow:hidden; }
.mini i { display:block; height:100%; background:linear-gradient(90deg,#38bdf8,#818cf8); border-radius:99px; transition: width .4s ease; }
.minilabel { font-size:.74rem; color:#64748b; }
.stamp { position:absolute; right:2px; top:-4px; transform: rotate(-14deg); border:2px solid #34d399; color:#34d399;
    font-weight:900; font-size:.8rem; padding:1px 8px; border-radius:8px; background:rgba(52,211,153,.08);
    animation: pop .5s cubic-bezier(.2,1.6,.4,1) both; }
@keyframes pop { from { transform: rotate(-14deg) scale(2.2); opacity:0 } to { transform: rotate(-14deg) scale(1); opacity:1 } }

/* みんなの広場 */
.sq-head { color:#94a3b8; font-size:.9rem; margin: 2px 0 14px; }
.peer { position:relative; background:#1c2432; border:1px solid #2f3b50; border-radius:14px; padding:20px 20px 14px;
    margin: 14px 0 6px; transform: rotate(var(--rot)); transition: transform .2s ease, border-color .2s ease; }
.peer:hover { transform: rotate(0deg) translateY(-3px); border-color:#38bdf8; }
.tape { position:absolute; top:-10px; left:26px; width:74px; height:20px; transform: rotate(-4deg); border-radius:3px;
    background-image: repeating-linear-gradient(45deg, rgba(255,255,255,.18) 0 4px, transparent 4px 8px); }
.peer-head { display:flex; align-items:center; gap:12px; flex-wrap:wrap; }
.avatar { width:46px; height:46px; border-radius:50%; background:#2a3447; display:flex; align-items:center; justify-content:center; font-size:1.6rem; }
.pname { font-size:1.15rem; font-weight:900; color:#fff; flex:1; }
.pdate { border:1px dashed #475569; border-radius:999px; padding:3px 12px; font-size:.82rem; color:#cbd5e1; font-weight:700; }
.peer-body { display:grid; grid-template-columns: 1fr 1.25fr; gap:16px; margin-top:14px; }
.sec { font-weight:900; font-size:.86rem; color:#94a3b8; margin-bottom:6px; }
.pt { display:flex; align-items:center; gap:8px; padding:5px 0; border-bottom:1px dashed #334155; font-size:.9rem; color:#e2e8f0; }
.pt .cb { width:17px; height:17px; border:1.5px solid #64748b; border-radius:5px; display:inline-flex; align-items:center;
    justify-content:center; font-size:.7rem; color:#0b1220; flex:none; }
.pt.done .cb { background:#34d399; border-color:#34d399; }
.pt .ptx { flex:1; }
.pt.done .ptx { color:#94a3b8; }
.pt .ok { font-size:.72rem; color:#fbbf24; font-weight:700; }
.pk { border-radius:9px; padding:6px 10px; margin-bottom:6px; font-size:.86rem; font-weight:500; border:1px solid; }
.pk b { display:block; font-size:.7rem; letter-spacing:.04em; opacity:.85; }
.pk-k { border-color:#10b981; background:rgba(16,185,129,.12); color:#6ee7b7; }
.pk-p { border-color:#ef4444; background:rgba(239,68,68,.12); color:#fca5a5; }
.pk-t { border-color:#3b82f6; background:rgba(59,130,246,.12); color:#93c5fd; }
.share-note { color:#94a3b8; font-size:.85rem; }
@media (max-width: 800px) { .peer-body, .weekbar { grid-template-columns: 1fr; } }
@media (prefers-reduced-motion: reduce) { .brand .dot, .stamp { animation: none; } .peer, .stButton > button { transition:none; } }
</style>
""", unsafe_allow_html=True)


# =========================================================
# 4. PDF 生成
# =========================================================
def make_pdf(week_days, week_start, goals, size="A4"):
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

    def clean(s):
        return "".join(ch for ch in str(s) if ord(ch) < 0x10000 and not (0x2600 <= ord(ch) <= 0x27BF) and ord(ch) != 0xFE0F)

    def wrap(s, width_pt, fsize):
        lines, cur = [], ""
        for ch in clean(s):
            if pdfmetrics.stringWidth(cur + ch, FONT, fsize) > width_pt:
                lines.append(cur)
                cur = ch
            else:
                cur += ch
        if cur:
            lines.append(cur)
        return lines

    page = landscape(A4 if size == "A4" else B5)
    PW, PH = page
    W0, H0 = 297, 210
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

    def para(x, y, wmm, s, fsize, lead, maxl, color="#1e293b"):
        lines = wrap(s, wmm * mm, fsize)[:maxl]
        for i, ln in enumerate(lines):
            text(x, y + i * lead, ln, fsize, color)
        return len(lines)

    def box(x, ytop, w, h, fill=None, stroke="#cbd5e1", r=1.2):
        if fill:
            c.setFillColor(HexColor(fill))
        if stroke:
            c.setStrokeColor(HexColor(stroke))
            c.setLineWidth(0.4)
        c.roundRect(x * mm, Y(ytop + h), w * mm, h * mm, r * mm, stroke=1 if stroke else 0, fill=1 if fill else 0)

    def check(x, ytop, size_mm, done):
        box(x, ytop, size_mm, size_mm, fill="#0f172a" if done else None, stroke="#64748b", r=0.6)
        if done:
            c.setStrokeColor(HexColor("#ffffff"))
            c.setLineWidth(0.7)
            p = c.beginPath()
            p.moveTo((x + size_mm * 0.22) * mm, Y(ytop + size_mm * 0.55))
            p.lineTo((x + size_mm * 0.42) * mm, Y(ytop + size_mm * 0.78))
            p.lineTo((x + size_mm * 0.80) * mm, Y(ytop + size_mm * 0.25))
            c.drawPath(p, stroke=1, fill=0)

    def sec_title(x, y, label):
        c.setFillColor(HexColor("#0ea5e9"))
        c.rect(x * mm, Y(y + 0.6), 1.4 * mm, 4 * mm, stroke=0, fill=1)
        text(x + 3, y, label, 9, "#0f172a")

    # ヘッダー
    c.setFillColor(HexColor("#131720"))
    c.rect(0, Y(14), W0 * mm, 14 * mm, stroke=0, fill=1)
    c.setFillColor(HexColor("#38bdf8"))
    c.circle(12 * mm, Y(7), 1.6 * mm, stroke=0, fill=1)
    text(16, 9.2, "DEKICCHA", 13, "#ffffff")
    we = week_start + timedelta(days=6)
    text(48, 9, f"学習手帳   {week_start.year}/{md(week_start)} 〜 {md(we)}", 9, "#cbd5e1")

    c.setDash(2, 2)
    c.setStrokeColor(HexColor("#94a3b8"))
    c.setLineWidth(0.4)
    c.line(W0 / 2 * mm, Y(18), W0 / 2 * mm, Y(203))
    c.setDash()

    # ---- 左ページ：目標 ----
    x0, w = 10, W0 / 2 - 16
    sec_title(x0, 24, "年間目標")
    for i in range(5):
        yt = 27 + i * 6
        box(x0, yt, w, 5)
        text(x0 + 2, yt + 3.6, f"0{i + 1}", 7, "#94a3b8")
        para(x0 + 10, yt + 3.6, w - 12, goals["year"][i], 8, 3, 1)

    n_m = max(5, max([i + 1 for i, (g, v) in enumerate(goals["month"]) if g or v] + [0]))
    sec_title(x0, 61, "今月の目標 ＆ 達成後の姿")
    for i in range(n_m):
        yt = 64 + i * 7
        g, v = goals["month"][i]
        box(x0, yt, 62, 6)
        text(x0 + 2, yt + 4.2, f"{i + 1:02d}", 7, "#94a3b8")
        para(x0 + 9, yt + 4.2, 51, g, 7.5, 3, 1)
        text(x0 + 64, yt + 4.2, "→", 9, "#0ea5e9")
        box(x0 + 70, yt, w - 70, 6)
        para(x0 + 72, yt + 4.2, w - 73, v, 7.5, 3, 1)

    y3 = 64 + n_m * 7 + 4
    sec_title(x0, y3, "直近2週間のアクション")
    acts = goals["actions"]
    n_a = max(6, max([i + 1 for i, (t, d) in enumerate(acts) if t] + [0]))
    cw = (w - 4) / 2
    for i in range(n_a):
        col, row = i % 2, i // 2
        yt = y3 + 3 + row * 6
        xx = x0 + col * (cw + 4)
        box(xx, yt, cw, 5)
        check(xx + 1.5, yt + 1, 3, acts[i][1] and bool(acts[i][0]))
        para(xx + 6, yt + 3.6, cw - 8, acts[i][0], 7.5, 3, 1)

    # ---- 右ページ：1週間 ----
    x1, w1 = W0 / 2 + 6, W0 / 2 - 16
    dW, tW = 20, 48
    kW = w1 - dW - tW
    box(x1, 19, w1, 6, fill="#1e293b", stroke=None)
    text(x1 + 4, 23.2, "日付", 7.5, "#ffffff")
    text(x1 + dW + 3, 23.2, "1日の予定", 7.5, "#ffffff")
    text(x1 + dW + tW + 3, 23.2, "1日のKPT", 7.5, "#ffffff")
    for i, day in enumerate(week_days):
        d = day["date"]
        yt = 26 + i * 24.3
        rh = 23.5
        box(x1, yt, w1, rh)
        c.setStrokeColor(HexColor("#cbd5e1"))
        c.setLineWidth(0.4)
        c.line((x1 + dW) * mm, Y(yt), (x1 + dW) * mm, Y(yt + rh))
        c.line((x1 + dW + tW) * mm, Y(yt), (x1 + dW + tW) * mm, Y(yt + rh))
        text(x1 + 2, yt + 7, md(d), 10, "#0f172a")
        text(x1 + 2, yt + 12, f"({WEEKDAYS[d.weekday()]})", 8, "#475569")
        mood = day["mood"].split(" ", 1)[-1] if day["mood"] else ""
        if mood:
            para(x1 + 2, yt + 17, dW - 3, mood, 6.5, 3, 2, "#64748b")
        ty = yt + 4
        for t in day["tasks"]:
            lines = wrap(t["text"], (tW - 9) * mm, 7)[:2]
            if ty + 3.2 * len(lines) > yt + rh:
                break
            check(x1 + dW + 2, ty - 2.6, 3, t["done"])
            for j, ln in enumerate(lines):
                text(x1 + dW + 6.5, ty + j * 3.2, ln, 7, "#94a3b8" if t["done"] else "#1e293b")
            ty += 3.2 * len(lines) + 1.2
        for idx, (lab, key, col) in enumerate([("K", "k", "#10b981"), ("P", "p", "#ef4444"), ("T", "t", "#3b82f6")]):
            by = yt + 1.5 + idx * 7.4
            c.setFillColor(HexColor(col))
            c.roundRect((x1 + dW + tW + 2) * mm, Y(by + 3.2), 3.2 * mm, 3.2 * mm, 0.8 * mm, stroke=0, fill=1)
            text(x1 + dW + tW + 2.75, by + 2.45, lab, 6.5, "#ffffff")
            para(x1 + dW + tW + 6.5, by + 2.4, kW - 8, day[key], 6.5, 3, 2)

    text(W0 / 2, 207, "決めるのは自分。シートは、計画をつくる『ものさし』です。", 7, "#94a3b8", "c")
    c.showPage()
    c.save()
    return buf.getvalue()


# =========================================================
# 5. 画面描画
# =========================================================
def render_day(d, nxt):
    ds = d.isoformat()
    total, done = day_counts(ds)
    complete = total > 0 and done == total
    pct = int(done / total * 100) if total else 0
    is_today = d == TODAY

    with st.container(border=True):
        c1, c2, c3 = st.columns([1.0, 2.3, 2.7], gap="medium")
        with c1:
            stamp = '<div class="stamp">できた！</div>' if complete else ""
            badge = '<span class="today-badge">TODAY</span>' if is_today else ""
            st.markdown(
                f'<div class="datecell {"today" if is_today else ""}">{stamp}'
                f'<span class="md">{md(d)}</span><span class="wk">({WEEKDAYS[d.weekday()]})</span>{badge}'
                f'<div class="mini"><i style="width:{pct}%"></i></div>'
                f'<div class="minilabel">{done} / {total} できた</div></div>',
                unsafe_allow_html=True,
            )
            st.selectbox("気分", MOODS, index=None, placeholder="今日の気分は？", key=f"mood_{ds}", label_visibility="collapsed")
        with c2:
            n = st.session_state.get(f"nt_{ds}", 3)
            for k in range(n):
                a, b = st.columns([0.1, 0.9])
                a.checkbox("done", key=f"td_{ds}_{k}", label_visibility="collapsed")
                b.text_input("task", key=f"tx_{ds}_{k}", placeholder="やること…", label_visibility="collapsed")
            if n < MAX_TASKS:
                st.button("＋ 追加", key=f"add_{ds}", on_click=add_task, args=(ds,))
        with c3:
            st.text_input("K", key=f"kk_{ds}", placeholder="[K] 今日のできたこと…", label_visibility="collapsed")
            st.text_input("P", key=f"pp_{ds}", placeholder="[P] 課題・時間不足…", label_visibility="collapsed")
            st.text_input("T", key=f"tt_{ds}", placeholder="[T] 明日の修正案…", label_visibility="collapsed")
            if str(val(f"tt_{ds}", "")).strip():
                st.button("🔁 Tを明日の計画に入れる", key=f"carry_{ds}", on_click=carry_over, args=(ds, nxt.isoformat(), d))

    if complete and ds not in st.session_state.celebrated:
        st.session_state.celebrated.add(ds)
        st.balloons()
        st.toast(f"{md(d)} 全部できた！おつかれさま 🎉")
    elif not complete:
        st.session_state.celebrated.discard(ds)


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
            kpt += f'<div class="pk pk-{cls}"><b>{label}</b>{esc(p[key])}</div>'
    return (
        f'<div class="peer" style="--rot:{rot}"><div class="tape" style="background-color:{p["tape"]}"></div>'
        f'<div class="peer-head"><div class="avatar">{p["avatar"]}</div><div class="pname">{esc(p["name"])}</div>'
        f'<div class="pdate">{esc(p["date"])} {esc(p["mood"])}</div></div>'
        f'<div class="peer-body"><div><div class="sec">📋 今日の計画</div>{tasks or "<div class=sec>まだ計画なし</div>"}</div>'
        f'<div><div class="sec">KPT</div>{kpt or "<div class=sec>まだ振り返りなし</div>"}</div></div></div>'
    )


# ---- ヘッダー ----
st.markdown(
    '<div class="brand"><span class="dot"></span><span class="name">DEKICCHA</span>'
    '<span class="brand-sub sub">決めるのは自分。シートは、計画をつくる『ものさし』です。</span></div>',
    unsafe_allow_html=True,
)

tab_plan, tab_square, tab_pdf = st.tabs(["📅 マイ計画", "👥 みんなの広場", "📄 手帳PDF・印刷"])
ws = st.session_state.week_start
week_dates = [ws + timedelta(days=i) for i in range(7)]

# =========================================================
# TAB 1: マイ計画
# =========================================================
with tab_plan:
    wt = sum(day_counts(d.isoformat())[0] for d in week_dates)
    wd = sum(day_counts(d.isoformat())[1] for d in week_dates)
    wp = int(wd / wt * 100) if wt else 0
    tt, td_ = day_counts(TODAY.isoformat())
    if wt == 0:
        msg = "まずは今日の1つめを決めよう。小さくてOK。"
    elif wp >= 80:
        msg = "いいペース！この調子でいこう 🔥"
    elif wp >= 40:
        msg = "半分は見えてきた。あと一歩ずつ。"
    else:
        msg = "ゆっくりでも、一歩ずつ進んでいこう。"
    st.markdown(
        f'<div class="hero"><div style="display:flex;align-items:center;gap:16px;">'
        f'<div class="ring" style="--p:{wp}"><i>{wp}%</i></div>'
        f'<div><h3>今週の「できた」 {wd} / {wt}</h3><p>{msg}</p></div></div>'
        f'<div class="stats"><div class="stat"><b>{td_}/{tt}</b><span>今日のできた</span></div>'
        f'<div class="stat"><b>{streak()}日</b><span>🔥 連続できた</span></div></div></div>',
        unsafe_allow_html=True,
    )

    col_year, col_month, col_bi = st.columns([1.0, 1.35, 1.0], gap="medium")

    with col_year:
        with st.container(border=True):
            st.markdown('<div class="ptitle">🎯 年間目標<small>5つまで</small></div>', unsafe_allow_html=True)
            for i in range(5):
                a, b = st.columns([0.14, 0.86])
                a.markdown(f"<div style='padding-top:8px;color:#64748b;font-weight:900;'>0{i + 1}</div>", unsafe_allow_html=True)
                b.text_input("year", key=f"yg_{i}", placeholder="今年の大きな目標…", label_visibility="collapsed")

    with col_month:
        with st.container(border=True):
            st.markdown('<div class="ptitle">🌱 今月の目標 ＆ 達成後の姿<small>10個まで</small></div>', unsafe_allow_html=True)

            def month_row(i):
                a, ar, b = st.columns([1, 0.12, 1.1])
                a.text_input("goal", key=f"mg_{i}", placeholder=f"{i + 1:02d} 今月の目標", label_visibility="collapsed")
                ar.markdown("<div style='text-align:center;padding-top:8px;color:#38bdf8;font-weight:900;'>→</div>", unsafe_allow_html=True)
                b.text_input("vision", key=f"mv_{i}", placeholder="達成した後どうなりたい？", label_visibility="collapsed")

            for i in range(5):
                month_row(i)
            with st.expander("＋ 06〜10 の枠を開く"):
                for i in range(5, 10):
                    month_row(i)

    with col_bi:
        with st.container(border=True):
            st.markdown('<div class="ptitle">⚡ 直近2週間のアクション<small>15個まで</small></div>', unsafe_allow_html=True)

            def action_row(i):
                a, b = st.columns([0.12, 0.88])
                a.checkbox("done", key=f"bd_{i}", label_visibility="collapsed")
                b.text_input("action", key=f"ba_{i}", placeholder=f"{i + 1:02d} やること…", label_visibility="collapsed")

            for i in range(5):
                action_row(i)
            with st.expander("＋ 06〜15 の枠を開く"):
                for i in range(5, 15):
                    action_row(i)

    # ---- 週ナビ ----
    st.markdown("&nbsp;", unsafe_allow_html=True)
    n1, n2, n3, n4 = st.columns([1, 1, 1, 4])
    n1.button("◀ 前の週", on_click=shift_week, args=(-7,), use_container_width=True)
    n2.button("今週", on_click=this_week, use_container_width=True)
    n3.button("次の週 ▶", on_click=shift_week, args=(7,), use_container_width=True)
    n4.markdown(
        f"<div style='padding-top:6px;color:#94a3b8;font-weight:700;'>{ws.year}/{md(ws)} 〜 {md(ws + timedelta(days=6))}</div>",
        unsafe_allow_html=True,
    )

    st.markdown(
        '<div class="weekbar"><div>日付</div><div>📋 1日の予定計画</div><div>📝 1日ごとのKPT振り返り</div></div>',
        unsafe_allow_html=True,
    )
    for i, d in enumerate(week_dates):
        render_day(d, d + timedelta(days=1))

# =========================================================
# TAB 2: みんなの広場
# =========================================================
with tab_square:
    st.markdown(
        '<div class="sq-head">みんなの今日のKPTをのぞいてみよう。リアクションで「いいね」を送れます。</div>',
        unsafe_allow_html=True,
    )
    s1, s2 = st.columns([1, 1])
    my_name = s1.text_input("ニックネーム", value="あなた", key="my_name")
    s2.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
    s2.button("📮 今日の記録を広場にシェアする", on_click=share_today, args=(my_name,))

    posts = st.session_state.peer_posts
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
        st.markdown('<div class="ptitle">📄 見開きPDFを出力<small>目標ページ＋1週間ページ</small></div>', unsafe_allow_html=True)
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

# 入力値を保存（週切り替え時の消失防止）
for _k in list(st.session_state.keys()):
    if isinstance(_k, str) and _k.startswith(KEEP_PREFIXES):
        st.session_state.store[_k] = st.session_state[_k]
