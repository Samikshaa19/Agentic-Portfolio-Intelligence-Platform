import streamlit as st
import pandas as pd
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from streamlit_ui.utils.api_client import APIClient

st.set_page_config(
    page_title="Data Management - PE Org-AI-R",
    page_icon="🗄️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Modern Dark Theme Styling (Same as home page)
st.markdown("""
    <style>
        /* Dark Theme Color Palette */
        :root {
            --bg-primary: #0f172a;
            --bg-secondary: #1e293b;
            --bg-tertiary: #334155;
            --card-bg: #1e293b;
            --card-hover: #334155;

            --gradient-purple: linear-gradient(135deg, #c084fc 0%, #8b5cf6 100%);
            --gradient-pink: linear-gradient(135deg, #ec4899 0%, #be185d 100%);
            --gradient-cyan: linear-gradient(135deg, #06b6d4 0%, #0891b2 100%);
            --gradient-emerald: linear-gradient(135deg, #10b981 0%, #059669 100%);
            --gradient-hero: linear-gradient(135deg, #8b5cf6 0%, #ec4899 50%, #06b6d4 100%);

            --text-primary: #f1f5f9;
            --text-secondary: #cbd5e1;
            --text-muted: #94a3b8;

            --accent-purple: #c084fc;
            --accent-pink: #ec4899;
            --accent-cyan: #06b6d4;
            --accent-emerald: #10b981;

            --shadow-glow: 0 0 20px rgba(192, 132, 252, 0.3);
            --shadow-card: 0 8px 16px rgba(0, 0, 0, 0.4);
            --shadow-card-hover: 0 12px 24px rgba(0, 0, 0, 0.5);
        }
        /* Hide Streamlit header and toolbar */
    header[data-testid="stHeader"] {
    display: none !important;
    }

    /* Remove top padding that header leaves behind */
.main .block-container {
    padding-top: 1.5rem !important;
}
        /* Main App Background */
        .stApp {
            background: var(--bg-primary);
            background-image:
                radial-gradient(at 0% 0%, rgba(139, 92, 246, 0.1) 0px, transparent 50%),
                radial-gradient(at 100% 0%, rgba(236, 72, 153, 0.1) 0px, transparent 50%),
                radial-gradient(at 100% 100%, rgba(6, 182, 212, 0.1) 0px, transparent 50%),
                radial-gradient(at 0% 100%, rgba(139, 92, 246, 0.1) 0px, transparent 50%);
        }

        .main .block-container {
            padding: 1.5rem 2rem 3rem 2rem;
            max-width: 1400px;
        }

        /* Hero Section */
        .hero-section {
            background: var(--gradient-hero);
            padding: 3.5rem 2.5rem;
            border-radius: 24px;
            margin-bottom: 2.5rem;
            box-shadow: var(--shadow-card);
            position: relative;
            overflow: hidden;
            border: 1px solid rgba(255, 255, 255, 0.1);
        }

        .hero-section::before {
            content: '';
            position: absolute;
            top: -50%;
            left: -50%;
            width: 200%;
            height: 200%;
            background: repeating-linear-gradient(
                45deg,
                transparent,
                transparent 10px,
                rgba(255, 255, 255, 0.03) 10px,
                rgba(255, 255, 255, 0.03) 20px
            );
            animation: shimmer 20s linear infinite;
        }

        @keyframes shimmer {
            0% { transform: translateX(-50%) translateY(-50%) rotate(0deg); }
            100% { transform: translateX(-50%) translateY(-50%) rotate(360deg); }
        }

        .hero-content {
            position: relative;
            z-index: 1;
        }

        .hero-title {
            color: white;
            font-size: 3rem;
            font-weight: 800;
            margin: 0 0 0.75rem 0;
            letter-spacing: -1px;
            text-shadow: 0 4px 12px rgba(0, 0, 0, 0.3);
            background: linear-gradient(to right, #ffffff, #f0f9ff);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            background-clip: text;
        }

        .hero-subtitle {
            color: rgba(255, 255, 255, 0.95);
            font-size: 1.15rem;
            font-weight: 400;
            margin: 0;
            line-height: 1.7;
            text-shadow: 0 2px 8px rgba(0, 0, 0, 0.2);
        }

        /* Section Headers */
        .section-title {
            color: var(--text-primary);
            font-size: 1.85rem;
            font-weight: 800;
            margin: 3rem 0 1.5rem 0;
            display: flex;
            align-items: center;
            gap: 0.75rem;
        }

        .section-title::before {
            content: '';
            width: 5px;
            height: 32px;
            background: var(--gradient-purple);
            border-radius: 3px;
            box-shadow: var(--shadow-glow);
        }

        /* Text styling */
        h1, h2, h3, h4, h5, h6 {
            color: var(--text-primary) !important;
        }

        p, span, div, label {
            color: var(--text-secondary) !important;
        }

        /* Stronger emphasis for better readability */
        strong {
            color: white !important;
            font-weight: 700;
        }

        /* DataFrames */
        .dataframe {
            border-radius: 16px !important;
            overflow: hidden !important;
            box-shadow: var(--shadow-card);
            background: var(--card-bg) !important;
            border: 1px solid rgba(255, 255, 255, 0.05) !important;
        }

        /* Streamlit metric override */
        [data-testid="stMetricValue"] {
            color: var(--text-primary) !important;
        }

        [data-testid="stMetricLabel"] {
            color: var(--text-secondary) !important;
        }

        /* Buttons */
        .stButton > button {
            border-radius: 12px;
            font-weight: 700;
            background: var(--gradient-purple);
            color: white !important;
            border: none;
            padding: 0.65rem 1.75rem;
            transition: all 0.3s ease;
            box-shadow: var(--shadow-card);
        }

        .stButton > button:hover {
            transform: translateY(-3px);
            box-shadow: var(--shadow-glow);
        }

        /* Form submit buttons */
        .stButton > button[kind="primary"] {
            background: var(--gradient-cyan);
            color: white !important;
        }

        /* Caption text */
        .stCaption {
            color: var(--text-muted) !important;
        }

        /* Sidebar Styling */
        [data-testid="stSidebar"] {
            background: var(--bg-secondary);
            border-right: 1px solid rgba(255, 255, 255, 0.05);
        }

        [data-testid="stSidebar"] h1, [data-testid="stSidebar"] h2, [data-testid="stSidebar"] h3 {
            color: var(--text-primary) !important;
        }

        /* Dividers */
        hr {
            margin: 2rem 0;
            border: none;
            height: 1px;
            background: rgba(255, 255, 255, 0.1);
        }

        /* Info/Warning/Success/Error boxes */
        .stAlert {
            border-radius: 16px;
            border: none;
            box-shadow: var(--shadow-card);
            border: 1px solid rgba(255, 255, 255, 0.05);
        }

        /* Text inputs */
        .stTextInput > div > div > input {
            background-color: var(--bg-tertiary) !important;
            color: white !important;
            border: 1px solid rgba(255, 255, 255, 0.1);
            border-radius: 12px;
        }

        .stTextInput > div > div > input::placeholder {
            color: var(--text-muted) !important;
        }

        /* Select boxes */
        .stSelectbox > div > div {
            background-color: var(--bg-tertiary) !important;
            color: white !important;
            border-radius: 12px;
        }

        /* Number inputs */
        .stNumberInput > div > div > input {
            background-color: var(--bg-tertiary) !important;
            color: white !important;
            border: 1px solid rgba(255, 255, 255, 0.1);
            border-radius: 12px;
        }

        /* Radio buttons */
        .stRadio > div {
            color: var(--text-primary) !important;
        }

        .stRadio label {
            color: var(--text-primary) !important;
        }

        /* Checkbox */
        .stCheckbox label {
            color: var(--text-primary) !important;
        }

        /* Tabs */
        .stTabs [data-baseweb="tab-list"] {
            background-color: var(--card-bg);
            border-radius: 16px;
            padding: 0.75rem;
            gap: 0.5rem;
        }

        .stTabs [data-baseweb="tab"] {
            color: var(--text-secondary);
            border-radius: 12px;
            padding: 0.75rem 1.5rem;
            font-weight: 600;
            background-color: transparent;
        }

        .stTabs [aria-selected="true"] {
            background: var(--gradient-purple) !important;
            color: white !important;
        }

        /* Forms */
        .stForm {
            background-color: var(--card-bg);
            border-radius: 16px;
            padding: 1.5rem;
            border: 1px solid rgba(255, 255, 255, 0.05);
        }

        /* Spinner */
        .stSpinner > div {
            border-top-color: var(--accent-purple) !important;
        }
    </style>
""", unsafe_allow_html=True)

api = APIClient()

# ── Sidebar ──────────────────────────────────────────────────────────────────

with st.sidebar:
    st.markdown("""
        <div style="padding: 1.5rem 0; border-bottom: 1px solid rgba(255, 255, 255, 0.1);">
            <h2 style="color: var(--text-primary); margin: 0 0 0.5rem 0;">🗄️ Data Management</h2>
            <p style="color: var(--text-muted); margin: 0; font-size: 0.9rem;">Manage portfolio companies and industry reference data.</p>
        </div>
    """, unsafe_allow_html=True)

    st.write("")

    try:
        health = api.health_check()
        status = health.get("status", "offline")
        if status in ("healthy", "degraded"):
            st.success("✅ API Connected")
        else:
            st.error("❌ API Offline")
    except Exception:
        st.error("❌ API Offline")

    st.divider()

    if st.button("🔄 Refresh Data", use_container_width=True):
        st.rerun()

# ── Hero Section ──────────────────────────────────────────────────────────────

st.markdown("""
    <div class="hero-section">
        <div class="hero-content">
            <h1 class="hero-title">Data Management</h1>
            <p class="hero-subtitle">Create, view, edit and delete companies and industries in the Snowflake database — Complete CRUD operations for portfolio management and industry reference data</p>
        </div>
    </div>
""", unsafe_allow_html=True)

# ── Tabs ──────────────────────────────────────────────────────────────────────

tab_co, tab_ind = st.tabs(["Companies", "Industries"])

# =============================================================================
# COMPANIES TAB
# =============================================================================

with tab_co:
    with st.spinner("Loading..."):
        try:
            co_data = api.get_companies(page_size=100)
            companies = co_data.get("items", [])
            ind_data = api.get_industries(page_size=100)
            industries = ind_data.get("items", [])
            ind_map = {i["id"]: i["name"] for i in industries}
            ind_options = {i["id"]: i["name"] for i in industries}
        except Exception as e:
            st.error(f"Failed to load data: {e}")
            st.stop()

    # Flash messages from the previous form submission (survive st.rerun)
    if "_co_msg" in st.session_state:
        kind, text, url = st.session_state.pop("_co_msg")
        if kind == "success":
            st.success(text)
            if url:
                st.info(f"🔗 Leadership URL: {url}")
        else:
            st.error(text)

    col_table, col_form = st.columns([2, 1], gap="large")

    # ── Left: Companies list ──────────────────────────────────────────────────

    with col_table:
        st.markdown(f'<h3 style="color: white; font-weight: 700; margin: 0 0 1rem 0;">Companies ({len(companies)} total)</h3>', unsafe_allow_html=True)

        search = st.text_input(
            "🔍 Search",
            placeholder="Filter by name or ticker...",
            key="co_search",
        )

        industry_names = ["All Industries"] + sorted(set(i["name"] for i in industries))
        industry_filter = st.selectbox(
            "Filter by Industry", options=industry_names, key="co_ind_filter"
        )

        # Client-side filtering
        filtered = companies
        if search:
            s = search.lower()
            filtered = [
                c for c in filtered
                if s in c["name"].lower() or s in c["ticker"].lower()
            ]
        if industry_filter != "All Industries":
            filtered = [
                c for c in filtered
                if ind_map.get(c["industry_id"]) == industry_filter
            ]

        # Build display DataFrame
        rows = []
        for c in filtered:
            rows.append({
                "Name": c["name"],
                "Ticker": c["ticker"],
                "Industry": ind_map.get(c["industry_id"], "Unknown"),
                "Leadership URL": c.get("leadership_url") or "—",
                "Created": str(c.get("created_at", ""))[:10],
            })

        df = (
            pd.DataFrame(rows)
            if rows
            else pd.DataFrame(
                columns=["Name", "Ticker", "Industry", "Leadership URL", "Created"]
            )
        )

        if not df.empty:
            styled_df = df.style.set_properties(**{
                'background-color': '#1e293b',
                'color': '#cbd5e1',
                'border-color': '#334155'
            }).set_table_styles([
                {'selector': 'thead th', 'props': [
                    ('background-color', '#334155'),
                    ('color', '#c084fc'),
                    ('font-weight', '700'),
                    ('font-size', '0.85rem'),
                    ('text-transform', 'uppercase'),
                    ('letter-spacing', '0.05em'),
                    ('border', 'none'),
                    ('padding', '0.75rem 1rem'),
                ]},
                {'selector': 'tbody tr:hover', 'props': [
                    ('background-color', '#334155'),
                ]},
                {'selector': 'tbody td', 'props': [
                    ('padding', '0.65rem 1rem'),
                    ('border-bottom', '1px solid #334155'),
                ]},
            ])
            st.dataframe(styled_df, use_container_width=True, hide_index=True)
        else:
            st.info("No companies match the current filters.")

        st.caption(f"Showing {len(filtered)} of {len(companies)} companies")

    # ── Right: Action panel ───────────────────────────────────────────────────

    with col_form:
        action = st.radio(
            "",
            ["➕ Add Company", "✏️ Edit Company", "🗑️ Delete Company"],
            key="co_action",
            label_visibility="collapsed",
        )
        st.divider()

        # ── Add Company ───────────────────────────────────────────────────────
        if action == "➕ Add Company":
            with st.form("add_company_form"):
                st.markdown('<h3 style="color: white; font-weight: 700; margin: 0 0 1rem 0;">Add New Company</h3>', unsafe_allow_html=True)
                name = st.text_input("Company Name *")
                ticker = st.text_input(
                    "Ticker Symbol *", help="Automatically uppercased"
                )
                ind_id = st.selectbox(
                    "Industry *",
                    options=list(ind_options.keys()),
                    format_func=lambda x: ind_options[x],
                )
                leadership_url = st.text_input(
                    "Leadership Profile URL",
                    placeholder="https://company.com/leadership",
                    help="URL to company leadership/executive team page (optional)",
                    key="add_co_leadership_url"
                )
                submitted = st.form_submit_button(
                    "Create Company", use_container_width=True, type="primary"
                )
                if submitted:
                    if not name.strip() or not ticker.strip():
                        st.error("Name and ticker are required.")
                    else:
                        # Normalize URL: strip whitespace, auto-prepend https:// if missing
                        url_value = leadership_url.strip() if leadership_url and leadership_url.strip() else None
                        if url_value and not url_value.startswith(("http://", "https://")):
                            url_value = "https://" + url_value

                        result = api.create_company(
                            name.strip(), ticker.strip().upper(), ind_id, 0.0, url_value
                        )
                        if result:
                            st.session_state["_co_msg"] = (
                                "success",
                                f"✅ Created {result.get('name')} ({result.get('ticker')})",
                                result.get('leadership_url'),
                            )
                            st.rerun()
                        else:
                            st.error("❌ Company was not created. Check the error shown above or the API server logs.")

        # ── Edit Company ──────────────────────────────────────────────────────
        elif action == "✏️ Edit Company":
            if not companies:
                st.info("No companies to edit.")
            else:
                selected_co = st.selectbox(
                    "Select company",
                    options=companies,
                    format_func=lambda c: f"{c['name']} ({c['ticker']})",
                    key="co_edit_select",
                )

                ind_keys = list(ind_options.keys())
                current_ind_id = selected_co.get("industry_id", "")
                ind_idx = (
                    ind_keys.index(current_ind_id)
                    if current_ind_id in ind_keys
                    else 0
                )

                with st.form("edit_company_form"):
                    st.markdown('<h3 style="color: white; font-weight: 700; margin: 0 0 1rem 0;">Edit Company</h3>', unsafe_allow_html=True)
                    name = st.text_input(
                        "Company Name *", value=selected_co.get("name", "")
                    )
                    ticker = st.text_input(
                        "Ticker Symbol *",
                        value=selected_co.get("ticker", ""),
                        help="Automatically uppercased",
                    )
                    ind_id = st.selectbox(
                        "Industry *",
                        options=ind_keys,
                        format_func=lambda x: ind_options[x],
                        index=ind_idx,
                    )
                    leadership_url = st.text_input(
                        "Leadership Profile URL",
                        value=selected_co.get("leadership_url") or "",
                        placeholder="https://company.com/leadership",
                        help="URL to company leadership/executive team page (optional)",
                        key="edit_co_leadership_url"
                    )
                    submitted = st.form_submit_button(
                        "Save Changes", use_container_width=True, type="primary"
                    )
                    if submitted:
                        if not name.strip() or not ticker.strip():
                            st.error("Name and ticker are required.")
                        else:
                            # Normalize URL: strip whitespace, auto-prepend https:// if missing
                            url_value = leadership_url.strip() if leadership_url and leadership_url.strip() else None
                            if url_value and not url_value.startswith(("http://", "https://")):
                                url_value = "https://" + url_value

                            result = api.update_company(
                                selected_co["id"],
                                name.strip(),
                                ticker.strip().upper(),
                                ind_id,
                                0.0,
                                url_value,
                            )
                            if result:
                                st.session_state["_co_msg"] = (
                                    "success",
                                    f"✅ Updated {result.get('name')} ({result.get('ticker')})",
                                    result.get('leadership_url'),
                                )
                                st.rerun()
                            else:
                                st.error("❌ Company was not updated. Check the error shown above or the API server logs.")

        # ── Delete Company ────────────────────────────────────────────────────
        elif action == "🗑️ Delete Company":
            if not companies:
                st.info("No companies to delete.")
            else:
                selected_del_co = st.selectbox(
                    "Select company to delete",
                    options=companies,
                    format_func=lambda c: f"{c['name']} ({c['ticker']})",
                    key="co_del_select",
                )
                st.markdown(f"""
<div style="background: rgba(245, 158, 11, 0.1); border: 1px solid rgba(245, 158, 11, 0.3); border-radius: 12px; padding: 1rem; margin: 1rem 0;">
<p style="color: white !important; font-weight: 700; margin: 0;"><strong>{selected_del_co['name']}</strong> ({selected_del_co['ticker']})</p>
<p style="color: var(--text-secondary) !important; margin: 0.5rem 0 0 0;">Industry: {ind_map.get(selected_del_co['industry_id'], 'Unknown')}</p>
</div>
""", unsafe_allow_html=True)

                delete_mode = st.radio(
                    "Delete type",
                    ["🟡 Soft Delete", "🔴 Hard Delete"],
                    key="co_del_mode",
                )

                if delete_mode == "🟡 Soft Delete":
                    st.info(
                        "ℹ️ Soft delete hides the company from all views but "
                        "preserves the record in Snowflake. Can be recovered by "
                        "setting is_deleted = FALSE directly in the database."
                    )
                else:
                    st.error(
                        "⛔ Hard delete permanently removes the row from Snowflake. "
                        "This cannot be undone and will also orphan any signals, "
                        "assessments, or documents linked to this company."
                    )

                confirmed = st.checkbox(
                    "I confirm I want to delete this company", key="co_del_confirm"
                )
                if st.button(
                    "Delete Company",
                    disabled=not confirmed,
                    type="primary",
                    use_container_width=True,
                ):
                    if delete_mode == "🟡 Soft Delete":
                        ok = api.delete_company(selected_del_co["id"])
                    else:
                        ok = api.hard_delete_company(selected_del_co["id"])

                    if ok:
                        mode_label = (
                            "soft-deleted (hidden, record preserved)"
                            if delete_mode == "🟡 Soft Delete"
                            else "permanently deleted from Snowflake"
                        )
                        st.success(
                            f"✅ {selected_del_co['name']} has been {mode_label}."
                        )
                        st.rerun()
                    else:
                        st.error("❌ Failed to delete company.")

# =============================================================================
# INDUSTRIES TAB
# =============================================================================

with tab_ind:
    with st.spinner("Loading..."):
        try:
            ind_data = api.get_industries(page_size=100)
            industries = ind_data.get("items", [])
            co_data = api.get_companies(page_size=100)
            companies = co_data.get("items", [])
        except Exception as e:
            st.error(f"Failed to load data: {e}")
            st.stop()

    col_table, col_form = st.columns([2, 1], gap="large")

    # ── Left: Industries list ─────────────────────────────────────────────────

    with col_table:
        st.markdown(f'<h3 style="color: white; font-weight: 700; margin: 0 0 1rem 0;">Industries ({len(industries)} total)</h3>', unsafe_allow_html=True)

        ind_search = st.text_input(
            "🔍 Search",
            placeholder="Filter by name or sector...",
            key="ind_search",
        )

        filtered_ind = industries
        if ind_search:
            s = ind_search.lower()
            filtered_ind = [
                i for i in filtered_ind
                if s in i["name"].lower() or s in i.get("sector", "").lower()
            ]

        # Build display DataFrame
        ind_rows = []
        for ind in filtered_ind:
            count = sum(1 for c in companies if c.get("industry_id") == ind["id"])
            ind_rows.append({
                "Name": ind["name"],
                "Sector": ind.get("sector", ""),
                "H^R Base": f"{float(ind.get('h_r_base', 50.0)):.1f}",
                "Companies Using": count,
                "Created": str(ind.get("created_at", ""))[:10],
            })

        ind_df = (
            pd.DataFrame(ind_rows)
            if ind_rows
            else pd.DataFrame(
                columns=["Name", "Sector", "H^R Base", "Companies Using", "Created"]
            )
        )

        def style_hr(val):
            v = float(val)
            if v >= 70:
                return "background-color: rgba(16, 185, 129, 0.2); color: #10b981; font-weight: 700;"
            if v >= 50:
                return "background-color: rgba(245, 158, 11, 0.2); color: #f59e0b; font-weight: 700;"
            return "background-color: rgba(239, 68, 68, 0.2); color: #ef4444; font-weight: 700;"

        if not ind_df.empty:
            styled_ind = ind_df.style.set_properties(**{
                'background-color': '#1e293b',
                'color': '#cbd5e1',
                'border-color': '#334155'
            }).set_table_styles([
                {'selector': 'thead th', 'props': [
                    ('background-color', '#334155'),
                    ('color', '#c084fc'),
                    ('font-weight', '700'),
                    ('font-size', '0.85rem'),
                    ('text-transform', 'uppercase'),
                    ('letter-spacing', '0.05em'),
                    ('border', 'none'),
                    ('padding', '0.75rem 1rem'),
                ]},
                {'selector': 'tbody tr:hover', 'props': [
                    ('background-color', '#334155'),
                ]},
                {'selector': 'tbody td', 'props': [
                    ('padding', '0.65rem 1rem'),
                    ('border-bottom', '1px solid #334155'),
                ]},
            ]).applymap(style_hr, subset=["H^R Base"])
            st.dataframe(styled_ind, use_container_width=True, hide_index=True)
        else:
            st.info("No industries match the current search.")

        st.caption(f"Showing {len(filtered_ind)} of {len(industries)} industries")

    # ── Right: Action panel ───────────────────────────────────────────────────

    with col_form:
        action = st.radio(
            "",
            ["➕ Add Industry", "🗑️ Delete Industry"],
            key="ind_action",
            label_visibility="collapsed",
        )
        st.divider()

        SECTORS = [
            "Healthcare",
            "Financial",
            "Technology",
            "Energy",
            "Retail",
            "Professional Services",
            "Manufacturing",
            "Industrials",
            "Services",
        ]

        # ── Add Industry ──────────────────────────────────────────────────────
        if action == "➕ Add Industry":
            with st.form("add_industry_form"):
                st.markdown('<h3 style="color: white; font-weight: 700; margin: 0 0 1rem 0;">Add New Industry</h3>', unsafe_allow_html=True)
                name = st.text_input(
                    "Industry Name *", placeholder="e.g. Enterprise Software"
                )
                sector = st.selectbox("Sector *", SECTORS)
                h_r_base = st.number_input(
                    "H^R Base Score *",
                    0.0,
                    100.0,
                    50.0,
                    0.5,
                    help=(
                        "Industry baseline AI readiness (0–100). "
                        "Used in H^R = base × (1 + 0.15 × PF)"
                    ),
                )
                st.markdown(f"""
<div style="background: rgba(6, 182, 212, 0.1); border: 1px solid rgba(6, 182, 212, 0.3); border-radius: 12px; padding: 1rem; margin: 1rem 0;">
<p style="color: white !important; font-weight: 700; margin: 0 0 0.5rem 0;">Preview</p>
<ul style="color: var(--text-secondary) !important; margin: 0; padding-left: 1.5rem;">
<li><strong style="color: white !important;">Name:</strong> {name or '—'}</li>
<li><strong style="color: white !important;">Sector:</strong> {sector}</li>
<li><strong style="color: white !important;">H^R Base:</strong> {h_r_base:.1f} / 100</li>
<li><strong style="color: white !important;">HR range at PF ±1:</strong> {h_r_base * 0.85:.1f} – {h_r_base * 1.15:.1f}</li>
</ul>
</div>
""", unsafe_allow_html=True)
                submitted = st.form_submit_button(
                    "Create Industry", use_container_width=True, type="primary"
                )
                if submitted:
                    if not name.strip():
                        st.error("Industry name is required.")
                    else:
                        result = api.create_industry(name.strip(), sector, h_r_base)
                        if result:
                            st.success(
                                f"✅ Created industry: {result.get('name')}"
                            )
                            st.rerun()

        # ── Delete Industry ───────────────────────────────────────────────────
        elif action == "🗑️ Delete Industry":
            if not industries:
                st.info("No industries to delete.")
            else:
                del_ind_options = {
                    i["id"]: f"{i['name']} — {i.get('sector', '')}"
                    for i in industries
                }
                del_ind_id = st.selectbox(
                    "Select industry to delete",
                    options=list(del_ind_options.keys()),
                    format_func=lambda x: del_ind_options[x],
                    key="ind_del_select",
                )
                selected_ind = next(
                    (i for i in industries if i["id"] == del_ind_id), None
                )

                if selected_ind:
                    users = [
                        c for c in companies
                        if c.get("industry_id") == del_ind_id
                    ]

                    if len(users) > 0:
                        names = ", ".join(c["name"] for c in users[:5])
                        st.error(
                            f"❌ Cannot delete — {len(users)} company/companies "
                            f"depend on this industry: {names}"
                        )
                    else:
                        st.markdown(f"""
<div style="background: rgba(245, 158, 11, 0.1); border: 1px solid rgba(245, 158, 11, 0.3); border-radius: 12px; padding: 1rem; margin: 1rem 0;">
<p style="color: white !important; font-weight: 700; margin: 0 0 0.5rem 0;"><strong>{selected_ind['name']}</strong></p>
<p style="color: var(--text-secondary) !important; margin: 0.25rem 0;">Sector: {selected_ind.get('sector', '—')}</p>
<p style="color: var(--text-secondary) !important; margin: 0.25rem 0 0 0;">H^R Base: {float(selected_ind.get('h_r_base', 50.0)):.1f}</p>
</div>
""", unsafe_allow_html=True)
                        st.warning(
                            "⚠️ This will permanently delete the industry "
                            "from the database."
                        )
                        confirmed = st.checkbox(
                            "I confirm I want to delete this industry",
                            key="ind_del_confirm",
                        )
                        if st.button(
                            "Delete Industry",
                            disabled=not confirmed,
                            type="primary",
                            use_container_width=True,
                        ):
                            ok = api.delete_industry(del_ind_id)
                            if ok:
                                st.success(
                                    f"✅ Deleted industry: {selected_ind['name']}"
                                )
                                st.rerun()
                            else:
                                st.error("❌ Failed to delete industry.")
