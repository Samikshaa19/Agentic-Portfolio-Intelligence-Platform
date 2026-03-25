"""
streamlit_ui/pages/analyst_notes.py

UI for analysts to submit DD notes, interviews, and findings.
"""

import os
from dotenv import load_dotenv
import streamlit as st
import sys
from pathlib import Path

# Load environment variables
load_dotenv()

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from streamlit_ui.utils.api_client import APIClient

st.set_page_config(
    page_title="Analyst Notes | Org-AI-R",
    page_icon="📝",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Modern Dark Theme Styling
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
            --shadow-glow-pink: 0 0 20px rgba(236, 72, 153, 0.3);
            --shadow-glow-cyan: 0 0 20px rgba(6, 182, 212, 0.3);
            --shadow-card: 0 8px 16px rgba(0, 0, 0, 0.4);
            --shadow-card-hover: 0 12px 24px rgba(0, 0, 0, 0.5);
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

        /* Modern Card Component */
        .modern-card {
            background: var(--card-bg);
            border-radius: 20px;
            padding: 1.75rem;
            box-shadow: var(--shadow-card);
            transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
            border: 1px solid rgba(255, 255, 255, 0.05);
            backdrop-filter: blur(10px);
            height: 100%;
        }

        .modern-card:hover {
            transform: translateY(-4px);
            box-shadow: var(--shadow-card-hover);
            border-color: rgba(192, 132, 252, 0.3);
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

        /* Status Badge */
        .status-badge {
            display: inline-flex;
            align-items: center;
            gap: 0.5rem;
            padding: 0.6rem 1.25rem;
            border-radius: 50px;
            font-size: 0.875rem;
            font-weight: 700;
            background: rgba(16, 185, 129, 0.15);
            color: var(--accent-emerald);
            border: 1.5px solid rgba(16, 185, 129, 0.3);
            box-shadow: 0 0 12px rgba(16, 185, 129, 0.2);
        }

        .status-badge.offline {
            background: rgba(239, 68, 68, 0.15);
            color: #ef4444;
            border: 1.5px solid rgba(239, 68, 68, 0.3);
            box-shadow: 0 0 12px rgba(239, 68, 68, 0.2);
        }

        .status-dot {
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background: currentColor;
            animation: pulse 2s infinite;
            box-shadow: 0 0 8px currentColor;
        }

        @keyframes pulse {
            0%, 100% {
                opacity: 1;
                transform: scale(1);
            }
            50% {
                opacity: 0.7;
                transform: scale(1.1);
            }
        }

        /* Sidebar Styling */
        [data-testid="stSidebar"] {
            background: var(--bg-secondary);
            border-right: 1px solid rgba(255, 255, 255, 0.05);
        }

        /* Text styling */
        h1, h2, h3, h4, h5, h6 {
            color: var(--text-primary) !important;
        }

        p, span, div {
            color: var(--text-secondary);
        }

        /* DataFrames */
        .dataframe {
            border-radius: 16px !important;
            overflow: hidden !important;
            box-shadow: var(--shadow-card);
            background: var(--card-bg) !important;
            border: 1px solid rgba(255, 255, 255, 0.05) !important;
        }

        /* Info/Warning/Success boxes */
        .stAlert {
            border-radius: 16px;
            border: none;
            box-shadow: var(--shadow-card);
            background: var(--card-bg) !important;
            border: 1px solid rgba(255, 255, 255, 0.05);
        }

        /* Code blocks */
        code {
            background: var(--bg-tertiary) !important;
            color: var(--accent-cyan) !important;
            padding: 0.2rem 0.5rem;
            border-radius: 6px;
            font-size: 0.9em;
            border: 1px solid rgba(6, 182, 212, 0.2);
        }

        /* Buttons */
        .stButton > button {
            border-radius: 12px;
            font-weight: 700;
            background: var(--gradient-purple);
            color: white;
            border: none;
            padding: 0.65rem 1.75rem;
            transition: all 0.3s ease;
            box-shadow: var(--shadow-card);
        }

        .stButton > button:hover {
            transform: translateY(-3px);
            box-shadow: var(--shadow-glow);
        }

        /* Caption text */
        .stCaption {
            color: var(--text-muted) !important;
        }

        /* Links */
        a {
            color: var(--accent-cyan);
            text-decoration: none;
            transition: all 0.2s ease;
        }

        a:hover {
            color: var(--accent-purple);
        }

        /* Markdown text */
        .stMarkdown {
            color: var(--text-secondary);
        }

        /* Strong/bold text */
        strong {
            color: var(--text-primary);
        }

        /* Tabs */
        .stTabs [data-baseweb="tab-list"] {
            background-color: var(--card-bg);
            border-radius: 16px;
            padding: 0.75rem;
            gap: 0.5rem;
            box-shadow: var(--shadow-card);
            border: 1px solid rgba(255, 255, 255, 0.05);
        }

        .stTabs [data-baseweb="tab"] {
            color: var(--text-muted);
            border-radius: 10px;
            padding: 0.75rem 1.5rem;
            font-weight: 600;
            transition: all 0.3s ease;
            background: transparent;
            border: 1px solid transparent;
        }

        .stTabs [data-baseweb="tab"]:hover {
            background: var(--bg-tertiary);
            color: var(--text-primary);
        }

        .stTabs [aria-selected="true"] {
            background: var(--gradient-purple) !important;
            color: white !important;
            box-shadow: var(--shadow-glow);
            border: 1px solid rgba(192, 132, 252, 0.3);
        }

        /* Text inputs */
        .stTextInput > div > div > input,
        .stTextArea textarea {
            background-color: var(--bg-tertiary) !important;
            border: 1px solid rgba(255, 255, 255, 0.1) !important;
            border-radius: 10px !important;
            color: var(--text-primary) !important;
            padding: 0.75rem 1rem !important;
        }

        .stTextInput > div > div > input:focus,
        .stTextArea textarea:focus {
            border-color: var(--accent-purple) !important;
            box-shadow: 0 0 0 2px rgba(192, 132, 252, 0.2) !important;
        }

        /* Select boxes */
        .stSelectbox > div > div,
        .stMultiSelect > div > div {
            background-color: var(--bg-tertiary) !important;
            border: 1px solid rgba(255, 255, 255, 0.1) !important;
            border-radius: 10px !important;
            color: var(--text-primary) !important;
        }

        /* Dividers */
        hr {
            margin: 2.5rem 0;
            border: none;
            height: 1px;
            background: linear-gradient(90deg, transparent, rgba(192, 132, 252, 0.3), transparent);
        }

        /* Expanders */
        .streamlit-expanderHeader {
            background-color: var(--card-bg) !important;
            border: 1px solid rgba(255, 255, 255, 0.05) !important;
            border-radius: 10px !important;
            color: var(--text-primary) !important;
            font-weight: 600 !important;
        }

        .streamlit-expanderHeader:hover {
            background-color: var(--bg-tertiary) !important;
            border-color: rgba(192, 132, 252, 0.3) !important;
        }

        .streamlit-expanderContent {
            background-color: var(--card-bg) !important;
            border: 1px solid rgba(255, 255, 255, 0.05) !important;
            border-top: none !important;
            border-radius: 0 0 10px 10px !important;
        }

        /* Form styling */
        [data-testid="stForm"] {
            background: var(--card-bg);
            border-radius: 16px;
            padding: 2rem;
            box-shadow: var(--shadow-card);
            border: 1px solid rgba(255, 255, 255, 0.05);
        }

        /* Success/Error messages in forms */
        .stSuccess, .stError, .stWarning, .stInfo {
            border-radius: 10px !important;
            padding: 1rem 1.25rem !important;
        }

        /* Labels */
        label {
            color: var(--text-primary) !important;
            font-weight: 600 !important;
        }

        /* Remove default streamlit branding colors */
        .stApp header {
            background: transparent !important;
        }
    </style>
""", unsafe_allow_html=True)

api = APIClient()

# Hero Section
st.markdown("""
    <div class="hero-section">
        <div class="hero-content">
            <h1 class="hero-title">📝 Analyst Notes Submission</h1>
            <p class="hero-subtitle">Submit due diligence findings, interview transcripts, and data room summaries to enhance AI-powered investment assessments</p>
        </div>
    </div>
""", unsafe_allow_html=True)

# ── Evidence Indexing Pipeline ────────────────────────────────────────────────

st.markdown('<div class="section-title">Evidence Indexing Pipeline</div>', unsafe_allow_html=True)
st.caption("Fetch latest CS2 signals and index into ChromaDB for RAG search.")

DAG_ID = "evidence_indexing_nightly"

# Status colours
STATUS_ICON = {
    "success":  "✅", "running": "🔄", "queued": "⏳",
    "failed":   "❌", "skipped": "⏭",
}
STATUS_FN = {
    "success": "success", "running": "info", "queued": "warning",
    "failed":  "error",
}

col_btn, col_status = st.columns([1, 3])

with col_btn:
    if st.button("▶ Run Now", type="primary", use_container_width=True):
        result = api.trigger_dag(DAG_ID)
        if "error" in result:
            st.error(f"Failed to trigger DAG: {result['error']}", icon="❌")
        elif result.get("dag_run_id"):
            st.success("DAG triggered successfully!", icon="✅")
            st.session_state["dag_triggered"] = True
        else:
            st.warning("Unexpected response from Airflow.", icon="⚠")

with col_status:
    run = api.get_dag_status(DAG_ID)
    if run and "error" not in run:
        state     = run.get("state", "unknown")
        icon      = STATUS_ICON.get(state, "❓")
        fn        = STATUS_FN.get(state, "info")
        start     = run.get("start_date", "—")[:19].replace("T", " ") if run.get("start_date") else "—"
        end       = run.get("end_date",   "—")[:19].replace("T", " ") if run.get("end_date")   else "—"
        run_id    = run.get("dag_run_id", "—")
        getattr(st, fn)(
            f"{icon} **{state.upper()}** · Started: `{start}` · Ended: `{end}`",
            icon=None,
        )
        st.caption(f"Run ID: `{run_id}` · [View in Airflow](http://localhost:8080/dags/{DAG_ID}/grid)")
    elif run.get("error"):
        st.warning("Airflow not reachable — start it to enable pipeline triggers.", icon="⚠")
    else:
        st.caption("No previous runs found.")

# ── Company Selection ──────────────────────────────────────────────────────
st.markdown('<div class="section-title">Select Company</div>', unsafe_allow_html=True)

col1, col2 = st.columns([1, 3])
with col1:
    ticker = st.text_input("Ticker", placeholder="JPM", key="ticker").upper()

with col2:
    if not ticker:
        st.write("")
        st.info("Enter a company ticker to begin")
    else:
        company = api.get_company_by_ticker(ticker)
        if not company:
            st.error(f"Company {ticker} not found")
            st.stop()
        else:
            st.success(f"{company['name']} ({ticker})")

if not ticker:
    st.stop()

st.divider()

# ── Note Type Tabs ─────────────────────────────────────────────────────────
tab1, tab2, tab3, tab4 = st.tabs([
    "Interview", 
    "DD Finding", 
    "Data Room", 
    "Meeting Notes"
])

# Get current user
assessor = st.session_state.get("user_email", "analyst@firm.com")

# ══════════════════════════════════════════════════════════════════════════
# TAB 1: INTERVIEW TRANSCRIPT
# ══════════════════════════════════════════════════════════════════════════

with tab1:
    st.markdown("### 🎤 Submit Interview Transcript")
    
    with st.form("interview_form"):
        interviewee = st.text_input(
            "Interviewee Name *",
            placeholder=""
        )
        
        interviewee_title = st.text_input(
            "Interviewee Title *",
            placeholder=""
        )
        
        dimensions = st.multiselect(
            "Dimensions Discussed *",
            options=[
                "data_infrastructure",
                "ai_governance",
                "technology_stack",
                "talent",
                "leadership",
                "use_case_portfolio",
                "culture"
            ],
            format_func=lambda x: x.replace("_", " ").title()
        )
        
        transcript = st.text_area(
            "Interview Transcript *",
            placeholder="",
            height=300,
            help="Paste or type the full interview transcript"
        )
        
        submitted = st.form_submit_button("Submit Interview", type="primary")
        
        if submitted:
            if not all([interviewee, interviewee_title, dimensions, transcript]):
                st.error("Please fill all required fields")
            else:
                with st.spinner("Indexing interview..."):
                    try:
                        result = api.submit_interview_note(
                            company_id=company["id"],
                            ticker=ticker,
                            interviewee=interviewee,
                            interviewee_title=interviewee_title,
                            transcript=transcript,
                            dimensions_discussed=dimensions,
                            assessor=assessor
                        )

                        if result and "note_id" in result:
                            st.success(f"Interview indexed successfully!")
                            st.info(f"Note ID: {result['note_id']}")
                            
                        else:
                            st.error("Failed to index interview: No response from API")

                    except Exception as e:
                        st.error(f"Failed to index interview: {str(e)}")


# ══════════════════════════════════════════════════════════════════════════
# TAB 2: DD FINDING
# ══════════════════════════════════════════════════════════════════════════

with tab2:
    st.markdown("### 🔍 Submit DD Finding / Red Flag")
    
    with st.form("dd_finding_form"):
        finding_title = st.text_input(
            "Finding Title *",
            placeholder=""
        )
        
        dimension = st.selectbox(
            "Related Dimension *",
            options=[
                "data_infrastructure",
                "ai_governance",
                "technology_stack",
                "talent",
                "leadership",
                "use_case_portfolio",
                "culture"
            ],
            format_func=lambda x: x.replace("_", " ").title()
        )
        
        severity = st.select_slider(
            "Severity *",
            options=["low", "medium", "high"],
            value="medium"
        )
        
        finding_text = st.text_area(
            "Finding Details *",
            placeholder="",
            height=250,
            help=""
        )
        
        submitted = st.form_submit_button("Submit Finding", type="primary")
        
        if submitted:
            if not all([finding_title, finding_text]):
                st.error("Please fill all required fields")
            else:
                with st.spinner("Indexing finding..."):
                    try:
                        result = api.submit_dd_finding(
                            company_id=company["id"],
                            ticker=ticker,
                            title=finding_title,
                            finding=finding_text,
                            dimension=dimension,
                            severity=severity,
                            assessor=assessor
                        )
                        
                        severity_color = {
                            "high": "🔴",
                            "medium": "🟡",
                            "low": "🟢"
                        }
                        
                        if result and "note_id" in result:
                            st.success(f"Finding indexed successfully! {severity_color[severity]} {severity.upper()}")
                            st.info(f"Note ID: {result['note_id']}")
                        else:
                            st.error("Failed to index finding: No response from API")

                    except Exception as e:
                        st.error(f"Failed to index finding: {str(e)}")


# ══════════════════════════════════════════════════════════════════════════
# TAB 3: DATA ROOM DOCUMENT
# ══════════════════════════════════════════════════════════════════════════

with tab3:
    st.markdown("### 📂 Submit Data Room Document Summary")
    
    with st.form("data_room_form"):
        doc_name = st.text_input(
            "Document Name *",
            placeholder=""
        )
        
        dimension = st.selectbox(
            "Related Dimension *",
            options=[
                "data_infrastructure",
                "ai_governance",
                "technology_stack",
                "talent",
                "leadership",
                "use_case_portfolio",
                "culture"
            ],
            format_func=lambda x: x.replace("_", " ").title(),
            key="dr_dimension"
        )
        
        summary = st.text_area(
            "Document Summary *",
            placeholder=".",
            height=250,
            help=""
        )
        
        submitted = st.form_submit_button("Submit Summary", type="primary")
        
        if submitted:
            if not all([doc_name, summary]):
                st.error("Please fill all required fields")
            else:
                with st.spinner("Indexing data room summary..."):
                    try:
                        result = api.submit_data_room_summary(
                            company_id=company["id"],
                            ticker=ticker,
                            document_name=doc_name,
                            summary=summary,
                            dimension=dimension,
                            assessor=assessor
                        )
                        
                        if result and "note_id" in result:
                            st.success(f"Data room summary indexed successfully!")
                            st.info(f"Note ID: {result['note_id']}")
                        else:
                            st.error("Failed to index summary: No response from API")

                    except Exception as e:
                        st.error(f"Failed to index summary: {str(e)}")


# ══════════════════════════════════════════════════════════════════════════
# TAB 4: MANAGEMENT MEETING
# ══════════════════════════════════════════════════════════════════════════

with tab4:
    st.markdown("### 📋 Submit Management Meeting Notes")
    
    with st.form("meeting_form"):
        meeting_title = st.text_input(
            "Meeting Title *",
            placeholder=""
        )
        
        dimensions = st.multiselect(
            "Dimensions Discussed *",
            options=[
                "data_infrastructure",
                "ai_governance",
                "technology_stack",
                "talent",
                "leadership",
                "use_case_portfolio",
                "culture"
            ],
            format_func=lambda x: x.replace("_", " ").title(),
            key="meeting_dims"
        )
        
        notes = st.text_area(
            "Meeting Notes *",
            placeholder="",
            height=300,
            help=""
        )
        
        submitted = st.form_submit_button("Submit Notes", type="primary")
        
        if submitted:
            if not all([meeting_title, dimensions, notes]):
                st.error("Please fill all required fields")
            else:
                with st.spinner("Indexing meeting notes..."):
                    try:
                        result = api.submit_meeting_notes(
                            company_id=company["id"],
                            ticker=ticker,
                            title=meeting_title,
                            notes=notes,
                            dimensions_discussed=dimensions,
                            assessor=assessor
                        )
                        
                        if result and "note_id" in result:
                            st.success(f"Meeting notes indexed successfully!")
                            st.info(f"Note ID: {result['note_id']}")
                        else:
                            st.error(" Failed to index meeting notes: No response from API")
                        
                    except Exception as e:
                        st.error(f" Failed to index notes: {str(e)}")


# ══════════════════════════════════════════════════════════════════════════
# VIEW EXISTING NOTES
# ══════════════════════════════════════════════════════════════════════════
import re

st.divider()
st.markdown('<div class="section-title">Existing Analyst Notes</div>', unsafe_allow_html=True)

if st.button("Load Notes for This Company", type="primary"):
    with st.spinner("Loading notes..."):
        try:
            notes_data = api.get_analyst_notes(company["id"])

            if not notes_data or "total_notes" not in notes_data:
                st.error("Failed to load notes — no response from API.")

            elif notes_data["total_notes"] == 0:
                st.info("No analyst notes submitted yet for this company.")

            else:
                st.success(f"Found {notes_data['total_notes']} note(s) for {ticker}")
                st.markdown("")

                SOURCE_ICON = {
                    "interview_transcript": "🎤",
                    "dd_finding":           "🔍",
                    "data_room_summary":    "📂",
                    "management_meeting":   "📋",
                }
                SEVERITY_BADGE = {
                    "high":   "🔴 HIGH",
                    "medium": "🟡 MEDIUM",
                    "low":    "🟢 LOW",
                }

                for note in notes_data["notes"]:
                    #icon       = SOURCE_ICON.get(note["source_type"], "📄")
                    source_lbl = note["source_type"].replace("_", " ").title()
                    dim_lbl    = note["dimension"].replace("_", " ").title()
                    label      = f"  {source_lbl}  ·  {dim_lbl}"

                    with st.expander(label, expanded=False):

                        # ── Metadata row ──────────────────────────────────
                        m1, m2, m3, m4 = st.columns(4)
                        m1.markdown(f"**Assessor**  \n{note['assessor']}")
                        m2.markdown(f"**Created**  \n{str(note['created_at'])[:10]}")
                        m3.markdown(f"**Confidence**  \n{note['confidence']}")
                        m4.markdown(f"**Note ID**  \n`{note['note_id']}`")

                        if note.get("interviewee"):
                            st.markdown(f"**Interviewee:** {note['interviewee']}")

                        if note.get("severity"):
                            badge = SEVERITY_BADGE.get(note["severity"], note["severity"].upper())
                            st.markdown(f"**Severity:** {badge}")

                        st.markdown("")

                        # ── Content box ───────────────────────────────────
                        raw     = note.get("content", "")
                        clean   = re.sub(r"<[^>]+>", " ", raw)
                        clean   = re.sub(r"\s+", " ", clean).strip()

                        st.markdown(
                            f"""
                            <div style="
                                background: #1e293b;
                                border-left: 3px solid #c084fc;
                                border-radius: 0 10px 10px 0;
                                padding: 1rem 1.25rem;
                                color: #cbd5e1;
                                font-size: 0.9rem;
                                line-height: 1.8;
                                word-wrap: break-word;
                                overflow-wrap: break-word;
                                white-space: normal;
                            ">{clean}</div>
                            """,
                            unsafe_allow_html=True,
                        )

        except Exception as e:
            st.error(f"Failed to load notes: {str(e)}")