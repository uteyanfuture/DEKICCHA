import streamlit as st
from datetime import datetime

# ---------------------------------------------------------
# 1. ページ基本設定
# ---------------------------------------------------------
st.set_page_config(
    page_title="DEKICCHA | 学習計画・KPT",
    page_icon="📘",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# ---------------------------------------------------------
# 2. 初期データ（セッションステートで保持）
# ---------------------------------------------------------
if "yearly_goals" not in st.session_state:
    st.session_state.yearly_goals = [
        "第一志望校合格！",
        "模試でA判定をとる！",
        "毎日自習の習慣化",
        "",
        ""
    ]

if "monthly_goals" not in st.session_state:
    st.session_state.monthly_goals = [
        {"goal": "英単語帳1周", "vision": "長文をスラスラ読んで自信を持つ"},
        {"goal": "数学ⅠA苦手克服", "vision": "偏差値60を突破して安心する"},
        {"goal": "", "vision": ""},
        {"goal": "", "vision": ""},
        {"goal": "", "vision": ""},
    ]

if "biweekly_actions" not in st.session_state:
    st.session_state.biweekly_actions = [
        {"text": "英単語 100個復習", "done": True},
        {"text": "数学2次関数5問", "done": False},
        {"text": "英語長文1題", "done": False},
        {"text": "", "done": False},
        {"text": "", "done": False},
    ]

if "weekly_plan" not in st.session_state:
    st.session_state.weekly_plan = [
        {
            "date": "12/02 (水)",
            "mood": "🔥 集中モード",
            "tasks": [
                {"text": "英単語 100個復習", "done": True},
                {"text": "数学 2次関数 5問", "done": True},
                {"text": "英語長文 1題", "done": False},
            ],
            "k": "朝の30分で英単語完璧にできた！",
            "p": "数学の応用問題に時間かかりすぎた",
            "t": "明日はタイマーで20分測ってやる！",
            "likes": 8
        },
        {
            "date": "12/03 (木)",
            "mood": "😴 眠い...",
            "tasks": [
                {"text": "英単語 100個復習", "done": False},
                {"text": "英語長文 1題 (12/02 T反映)", "done": False},
                {"text": "物理演習", "done": False},
            ],
            "k": "",
            "p": "",
            "t": "",
            "likes": 0
        },
        {
            "date": "12/04 (金)",
            "mood": "😊 充実！",
            "tasks": [
                {"text": "", "done": False},
            ],
            "k": "",
            "p": "",
            "t": "",
            "likes": 0
        }
    ]

if "peer_posts" not in st.session_state:
    st.session_state.peer_posts = [
        {
            "name": "ゆうと (Yuto)",
            "avatar": "👦🏻",
            "date": "12/2 (水)",
            "mood": "🔥 集中モード",
            "tasks": [
                {"text": "数学IIA 5問", "done": True},
                {"text": "英単語 100個", "done": True},
                {"text": "現代文", "done": False},
            ],
            "k": "朝の30分で英単語完璧にできた！",
            "p": "数学の応用問題に時間かかりすぎた",
            "t": "明日はタイマーで20分測ってやる！",
            "clap": 8,
            "fire": 15,
            "hands": 5,
            "tape_color": "#4ade80"
        },
        {
            "name": "さくら (Sakura)",
            "avatar": "👧🏻",
            "date": "12/2 (水)",
            "mood": "😊 充実！",
            "tasks": [
                {"text": "英文法 1章", "done": True},
                {"text": "世界史 2ページ", "done": True},
                {"text": "物理 演習", "done": True},
            ],
            "k": "世界史の暗記がめっちゃ進んだ！",
            "p": "夜にスマホ触って30分ロスした",
            "t": "勉強中はスマホを別の部屋に置く！",
            "clap": 12,
            "fire": 8,
            "hands": 4,
            "tape_color": "#f472b6"
        },
        {
            "name": "けんた (Kenta)",
            "avatar": "🧑🏻",
            "date": "12/2 (水)",
            "mood": "😴 眠い...",
            "tasks": [
                {"text": "数学IIA 5問", "done": True},
                {"text": "現代文", "done": False},
            ],
            "k": "朝起きて机に向かうことはできた",
            "p": "睡眠不足で集中力が続かなかった",
            "t": "今日は23時に寝て明日リベンジする！",
            "clap": 10,
            "fire": 4,
            "hands": 7,
            "tape_color": "#fbbf24"
        }
    ]

# ---------------------------------------------------------
# 3. 共通カスタムCSS（画像1のダークUI ＆ 画像2のカードUIを再現）
# ---------------------------------------------------------
st.markdown("""
<style>
    /* 全体の背景をダークネイビーに */
    .stApp {
        background-color: #131720;
        color: #e2e8f0;
    }
    /* 上部余白の調整 */
    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 3rem;
        max-width: 1400px;
    }
    /* ブランドヘッダー */
    .brand-header {
        display: flex;
        align-items: center;
        gap: 12px;
        padding-bottom: 10px;
        border-bottom: 1px solid #2d3748;
        margin-bottom: 15px;
    }
    .brand-title {
        font-size: 1.4rem;
        font-weight: 800;
        color: #ffffff;
        letter-spacing: 0.05em;
    }
    .brand-sub {
        color: #94a3b8;
        font-size: 1.1rem;
        border-left: 1px solid #475569;
        padding-left: 12px;
    }
    /* ダークカード枠 */
    .dark-panel {
        background-color: #1a202c;
        border: 1px solid #2d3748;
        border-radius: 10px;
        padding: 16px;
        height: 100%;
    }
    .panel-title {
        font-size: 0.95rem;
        font-weight: 700;
        color: #f8fafc;
        margin-bottom: 12px;
    }
    /* KPTのカラー枠（画像1の再現） */
    .kpt-box-k {
        border: 1px solid #10b981;
        background-color: rgba(16, 185, 129, 0.12);
        color: #6ee7b7;
        padding: 8px 12px;
        border-radius: 6px;
        margin-bottom: 6px;
        font-size: 0.9rem;
    }
    .kpt-box-p {
        border: 1px solid #ef4444;
        background-color: rgba(239, 68, 68, 0.12);
        color: #fca5a5;
        padding: 8px 12px;
        border-radius: 6px;
        margin-bottom: 6px;
        font-size: 0.9rem;
    }
    .kpt-box-t {
        border: 1px solid #3b82f6;
        background-color: rgba(59, 130, 246, 0.12);
        color: #93c5fd;
        padding: 8px 12px;
        border-radius: 6px;
        margin-bottom: 6px;
        font-size: 0.9rem;
    }
    /* みんなの広場（画像2の温かみのある手帳カード風） */
    .hiroba-bg {
        background-color: #fdf6e3;
        padding: 24px;
        border-radius: 14px;
        color: #1e293b;
    }
    .peer-card {
        background-color: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 12px;
        padding: 18px;
        box-shadow: 0 4px 12px rgba(0,0,0,0.06);
        position: relative;
        margin-bottom: 16px;
        color: #1e293b;
    }
    .tape-badge {
        position: absolute;
        top: -8px;
        left: 20px;
        width: 60px;
        height: 16px;
        opacity: 0.85;
        transform: rotate(-3deg);
        border-radius: 2px;
    }
    .peer-k {
        background-color: #34d399;
        color: #064e3b;
        padding: 6px 10px;
        border-radius: 6px;
        font-size: 0.85rem;
        font-weight: 600;
        margin-bottom: 6px;
    }
    .peer-p {
        background-color: #f87171;
        color: #ffffff;
        padding: 6px 10px;
        border-radius: 6px;
        font-size: 0.85rem;
        font-weight: 600;
        margin-bottom: 6px;
    }
    .peer-t {
        background-color: #38bdf8;
        color: #0c4a6e;
        padding: 6px 10px;
        border-radius: 6px;
        font-size: 0.85rem;
        font-weight: 600;
        margin-bottom: 6px;
    }
    /* タブのスタイル調整 */
    .stTabs [data-baseweb="tab-list"] {
        gap: 16px;
        background-color: transparent;
    }
    .stTabs [data-baseweb="tab"] {
        color: #94a3b8;
        font-weight: 600;
        font-size: 1rem;
    }
    .stTabs [aria-selected="true"] {
        color: #38bdf8 !important;
    }
</style>
""", unsafe_allow_html=True)

# ---------------------------------------------------------
# 4. トップヘッダー＆メインナビゲーション
# ---------------------------------------------------------
st.markdown("""
<div class="brand-header">
    <span style="color:#38bdf8; font-size:1.3rem;">●</span>
    <span class="brand-title">DEKICCHA</span>
    <span class="brand-sub">学習計画・KPT プラットフォーム</span>
</div>
""", unsafe_allow_html=True)

tab_plan, tab_hiroba, tab_pdf = st.tabs([
    "📅 マイ計画",
    "👥 みんなの広場",
    "📄 手帳PDF・印刷"
])

# =========================================================
# TAB 1: マイ計画（画像1の洗練されたダークダッシュボード）
# =========================================================
with tab_plan:
    # --- 上段：年間(5) / 月間(10)＋達成後の姿 / 直近2週間(15) ---
    col_year, col_month, col_biweek = st.columns([1.0, 1.35, 1.0], gap="medium")

    # 1. 年間目標 (5)
    with col_year:
        with st.container(border=True):
            st.markdown("##### 【年間目標 (5)】")
            for i in range(5):
                c_num, c_inp = st.columns([0.18, 0.82])
                c_num.markdown(f"<div style='padding-top:8px; color:#64748b; font-weight:700;'>0{i+1}</div>", unsafe_allow_html=True)
                st.session_state.yearly_goals[i] = c_inp.text_input(
                    f"year_{i}",
                    value=st.session_state.yearly_goals[i],
                    placeholder="今年の大きな目標を入力...",
                    label_visibility="collapsed"
                )

    # 2. 今月の目標 (10) & 達成後の姿（初期5枠表示＋展開で10枠）
    with col_month:
        with st.container(border=True):
            st.markdown("##### 【今月の目標 (10) & 達成後の姿】")
            for i in range(5):
                c1, c_arrow, c2 = st.columns([1, 0.12, 1.1])
                st.session_state.monthly_goals[i]["goal"] = c1.text_input(
                    f"m_goal_{i}",
                    value=st.session_state.monthly_goals[i]["goal"],
                    placeholder=f"0{i+1} 今月の目標",
                    label_visibility="collapsed"
                )
                c_arrow.markdown("<div style='text-align:center; padding-top:8px; color:#38bdf8;'>→</div>", unsafe_allow_html=True)
                st.session_state.monthly_goals[i]["vision"] = c2.text_input(
                    f"m_vis_{i}",
                    value=st.session_state.monthly_goals[i]["vision"],
                    placeholder="達成した後どうなりたいか",
                    label_visibility="collapsed"
                )
            with st.expander("＋ 06 〜 10 の目標枠を開く"):
                st.caption("最大10個まで目標とビジョンを設定できます")
                for j in range(6, 11):
                    c1, c_arrow, c2 = st.columns([1, 0.12, 1.1])
                    c1.text_input(f"m_goal_extra_{j}", placeholder=f"{j:0