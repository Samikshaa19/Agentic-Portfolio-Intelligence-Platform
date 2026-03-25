import streamlit as st
from datetime import datetime, timezone
import pandas as pd
import time
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from streamlit_ui.utils.api_client import APIClient

st.set_page_config(
    page_title="Collection Dashboard - PE Org-AI-R",
    page_icon="📊",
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
            --shadow-glow-pink: 0 0 20px rgba(236, 72, 153, 0.3);
            --shadow-glow-cyan: 0 0 20px rgba(6, 182, 212, 0.3);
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

        /* Metric Cards with Gradients */
        .metric-card {
            background: var(--gradient-purple);
            border-radius: 20px;
            padding: 2rem 1.75rem;
            box-shadow: var(--shadow-card);
            transition: all 0.4s cubic-bezier(0.4, 0, 0.2, 1);
            border: 1px solid rgba(255, 255, 255, 0.1);
            color: white;
            position: relative;
            overflow: hidden;
            height: 100%;
            display: flex;
            flex-direction: column;
            justify-content: center;
        }

        .metric-card::before {
            content: '';
            position: absolute;
            top: -50%;
            right: -50%;
            width: 200%;
            height: 200%;
            background: radial-gradient(circle, rgba(255, 255, 255, 0.1) 0%, transparent 70%);
            opacity: 0;
            transition: opacity 0.4s ease;
        }

        .metric-card:hover {
            transform: translateY(-6px) scale(1.02);
            box-shadow: var(--shadow-glow);
        }

        .metric-card:hover::before {
            opacity: 1;
        }

        .metric-label {
            font-size: 0.85rem;
            font-weight: 600;
            opacity: 0.95;
            text-transform: uppercase;
            letter-spacing: 1px;
            margin-bottom: 0.75rem;
            position: relative;
            z-index: 1;
        }

        .metric-value {
            font-size: 2.5rem;
            font-weight: 800;
            margin: 0;
            position: relative;
            z-index: 1;
            text-shadow: 0 2px 8px rgba(0, 0, 0, 0.2);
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

        /* Sidebar Styling */
        [data-testid="stSidebar"] {
            background: var(--bg-secondary);
            border-right: 1px solid rgba(255, 255, 255, 0.05);
        }

        /* Dividers */
        hr {
            margin: 2.5rem 0;
            border: none;
            height: 1px;
            background: rgba(255, 255, 255, 0.1);
        }

        /* Info/Warning/Success boxes */
        .stAlert {
            border-radius: 16px;
            border: none;
            box-shadow: var(--shadow-card);
            background: var(--card-bg) !important;
            border: 1px solid rgba(255, 255, 255, 0.05);
        }

        /* Multiselect */
        .stMultiSelect > div > div {
            background-color: var(--card-bg);
            border-radius: 12px;
        }

        /* Progress bar */
        .stProgress > div > div {
            background: var(--gradient-purple);
        }

        /* Expander */
        .streamlit-expanderHeader {
            background-color: var(--card-bg);
            border-radius: 12px;
            color: var(--text-primary);
        }

        /* Container borders */
        [data-testid="stVerticalBlock"] > [data-testid="stVerticalBlock"] {
            background-color: var(--card-bg);
            border-radius: 16px;
            padding: 1.5rem;
            border: 1px solid rgba(255, 255, 255, 0.05);
        }

        strong {
            color: var(--text-primary);
        }
    </style>
""", unsafe_allow_html=True)

# Initialize API client
api = APIClient()

# Hero Section
st.markdown("""
    <div class="hero-section">
        <div class="hero-content">
            <h1 class="hero-title">Evidence Collection Dashboard</h1>
            <p class="hero-subtitle">Run signal collection pipelines for target companies — Automated signal gathering across technology hiring, innovation activity, digital presence, and leadership indicators</p>
        </div>
    </div>
""", unsafe_allow_html=True)

# Target companies configuration
TARGET_COMPANIES = {
    "CAT": {"name": "Caterpillar Inc.", "sector": "Manufacturing", "assignee": "Caterpillar Inc."},
    "DE": {"name": "Deere & Company", "sector": "Manufacturing", "assignee": "Deere & Company"},
    "UNH": {"name": "UnitedHealth Group", "sector": "Healthcare", "assignee": "UnitedHealth Group Incorporated"},
    "HCA": {"name": "HCA Healthcare", "sector": "Healthcare", "assignee": "HCA Healthcare, Inc."},
    "ADP": {"name": "Automatic Data Processing", "sector": "Services", "assignee": "Automatic Data Processing, Inc."},
    "PAYX": {"name": "Paychex Inc.", "sector": "Services", "assignee": "Paychex Inc."},
    "WMT": {"name": "Walmart Inc.", "sector": "Retail", "assignee": "Walmart Apollo Llc"},
    "TGT": {"name": "Target Corporation", "sector": "Retail", "assignee": "Target Brands, Inc"},
    "JPM": {"name": "JPMorgan Chase", "sector": "Financial", "assignee": "Jp Morgan Chase Bank, N.A."},
    "GS": {"name": "Goldman Sachs", "sector": "Financial", "assignee": "Goldman Sachs & Co"},
    "NVDA": {"name": "NVIDIA Corporation",   "sector": "Technology",     "assignee": "Nvidia Corp"},
    "DG":   {"name": "Dollar General Corp",  "sector": "Retail",         "assignee": "Dollar General Corporation"},
    "GE":   {"name": "General Electric Co",  "sector": "Manufacturing",  "assignee": "General Electric Company"},
}



# Collection controls
st.markdown('<div class="section-title">Collection Settings</div>', unsafe_allow_html=True)

col1, col2 = st.columns([3, 1])

with col1:
    # Company selection
    company_options = ["All Companies"] + [
        f"{ticker} - {info['name']}" 
        for ticker, info in TARGET_COMPANIES.items()
    ]
    
    selected_companies = st.multiselect(
        "Select companies to collect signals for:",
        company_options,
        default=["All Companies"]
    )
    
    # Parse selected tickers
    if "All Companies" in selected_companies:
        selected_tickers = list(TARGET_COMPANIES.keys())
    else:
        selected_tickers = [opt.split(" - ")[0] for opt in selected_companies]

with col2:
    st.markdown("<div style='padding-top: 28px;'>", unsafe_allow_html=True)
    
    if st.button("Start", type="primary", use_container_width=True):
        if selected_tickers:
            st.session_state.collection_running = True
            st.session_state.selected_tickers = selected_tickers
            st.rerun()
        else:
            st.error("Please select at least one company")



st.markdown('<div class="section-title">Signal Categories Collected</div>', unsafe_allow_html=True)

col1, col2, col3, col4 = st.columns(4)

with col1:
    st.markdown("""
        <div class="modern-card">
            <h4 style="color: var(--text-primary); margin: 0 0 0.5rem 0; font-size: 1.1rem; font-weight: 700;">
                💼 Technology Hiring
            </h4>
            <p style="color: var(--accent-purple); font-size: 0.85rem; margin: 0.25rem 0; font-weight: 600;">
                Weight: 30%
            </p>
            <p style="color: var(--text-muted); font-size: 0.85rem; margin: 0.5rem 0 0 0;">
                ✓ Job postings analysis
            </p>
        </div>
    """, unsafe_allow_html=True)

with col2:
    st.markdown("""
        <div class="modern-card">
            <h4 style="color: var(--text-primary); margin: 0 0 0.5rem 0; font-size: 1.1rem; font-weight: 700;">
                💡 Innovation Activity
            </h4>
            <p style="color: var(--accent-pink); font-size: 0.85rem; margin: 0.25rem 0; font-weight: 600;">
                Weight: 25%
            </p>
            <p style="color: var(--text-muted); font-size: 0.85rem; margin: 0.5rem 0 0 0;">
                ✓ Patent filings (Google Patents)
            </p>
        </div>
    """, unsafe_allow_html=True)

with col3:
    st.markdown("""
        <div class="modern-card">
            <h4 style="color: var(--text-primary); margin: 0 0 0.5rem 0; font-size: 1.1rem; font-weight: 700;">
                🌐 Digital Presence
            </h4>
            <p style="color: var(--accent-cyan); font-size: 0.85rem; margin: 0.25rem 0; font-weight: 600;">
                Weight: 25%
            </p>
            <p style="color: var(--text-muted); font-size: 0.85rem; margin: 0.5rem 0 0 0;">
                ✓ Tech stack scraping
            </p>
        </div>
    """, unsafe_allow_html=True)

with col4:
    st.markdown("""
        <div class="modern-card">
            <h4 style="color: var(--text-primary); margin: 0 0 0.5rem 0; font-size: 1.1rem; font-weight: 700;">
                👔 Leadership Signals
            </h4>
            <p style="color: var(--accent-emerald); font-size: 0.85rem; margin: 0.25rem 0; font-weight: 600;">
                Weight: 20%
            </p>
            <p style="color: var(--text-muted); font-size: 0.85rem; margin: 0.5rem 0 0 0;">
                ✓ Executive AI backgrounds
            </p>
        </div>
    """, unsafe_allow_html=True)

st.divider()

# Collection progress
if st.session_state.get("collection_running"):
    st.markdown('<div class="section-title">Collection in Progress...</div>', unsafe_allow_html=True)
    
    # Initialize progress tracking
    if "collection_progress" not in st.session_state:
        st.session_state.collection_progress = 0
        st.session_state.collection_results = {}
        st.session_state.collection_logs = []
    
    # Progress containers
    progress_bar = st.progress(0)
    status_text = st.empty()
    logs_container = st.container()
    
    selected_tickers = st.session_state.get("selected_tickers", [])
    total_companies = len(selected_tickers)
    
    # All signal types are always enabled
    signal_types = ["technology_hiring", "innovation_activity", "digital_presence", "leadership_signals"]

    total_tasks = total_companies
    status_text.write(f" **Load Mode:** Fetching from database (fast!)")
    
    current_task = 0
    
    for idx, ticker in enumerate(selected_tickers):
        company_info = TARGET_COMPANIES[ticker]
        
        status_text.write(f"**Processing {idx + 1}/{total_companies}:** {company_info['name']} ({ticker})")
        
        # Get or create company
        company_id = api.get_or_create_company(
            ticker=ticker,
            name=company_info['name'],
            sector=company_info['sector']
        )
        
        if not company_id:
            st.session_state.collection_logs.append(
                f"[{datetime.now().strftime('%H:%M:%S')}] ❌ Failed to get company_id for {ticker}"
            )
            continue
        
        st.session_state.collection_logs.append(
            f"[{datetime.now().strftime('%H:%M:%S')}] 📍 Processing {ticker}"
        )
        
        results = {
            'status': '✅ Success',
            'signals_collected': 0,
            'scores': {},
            'data_source': 'database'
        }
        
        current_task += 1
        progress_bar.progress(int((current_task / total_tasks) * 100))
        
        with logs_container:
            st.caption(f"📊 {ticker}: Loading from database...")
        
        try:
            #  Use existing GET endpoint: /signals/companies/{id}/summary
            summary = api.get_signal_summary(company_id)
            
            if summary and summary.get('signal_count', 0) > 0:
                # Data exists in COMPANY_SIGNAL_SUMMARIES table
                results['scores'] = {
                    'technology_hiring': summary.get('technology_hiring_score', 0),
                    'innovation_activity': summary.get('innovation_activity_score', 0),
                    'digital_presence': summary.get('digital_presence_score', 0),
                    'leadership_signals': summary.get('leadership_signals_score', 0)
                }
                results['composite_score'] = summary.get('composite_score', 0)
                results['signals_collected'] = summary.get('signal_count', 0)
                results['last_updated'] = summary.get('last_updated')
                
                st.session_state.collection_logs.append(
                    f"[{datetime.now().strftime('%H:%M:%S')}]  {ticker} - Loaded: "
                    f"Composite {summary.get('composite_score', 0):.1f}/100 "
                    f"({summary.get('signal_count', 0)} signals in DB)"
                )
                
        except Exception as e:
            st.session_state.collection_logs.append(
                f"[{datetime.now().strftime('%H:%M:%S')}] ❌ {ticker} - Database error: {str(e)[:80]}"
            )
            results['status'] = '❌ Error'
        
        
        
        try:
            # Get final summary (either cached or newly refreshed)
            # This fetches from COMPANY_SIGNAL_SUMMARIES table
            summary = api.get_signal_summary(company_id)
            
            if summary:
                # Update results with final scores
                if not results['scores']:
                    results['scores'] = {
                        'technology_hiring': summary.get('technology_hiring_score', 0),
                        'innovation_activity': summary.get('innovation_activity_score', 0),
                        'digital_presence': summary.get('digital_presence_score', 0),
                        'leadership_signals': summary.get('leadership_signals_score', 0)
                    }
                
                results['composite_score'] = summary.get('composite_score', 0)
                
                mode_text = "loaded"
                st.session_state.collection_logs.append(
                    f"[{datetime.now().strftime('%H:%M:%S')}] ✅ {ticker} - Summary {mode_text}: {summary.get('composite_score', 0):.1f}/100"
                )
        except Exception as e:
            st.session_state.collection_logs.append(
                f"[{datetime.now().strftime('%H:%M:%S')}] ⚠️ {ticker} - Summary failed: {str(e)[:50]}"
            )
        
        # Store results
        st.session_state.collection_results[ticker] = results
    
    # Final progress
    progress_bar.progress(100)
    status_text.empty()
    
    
    # Results table
    st.markdown('<div class="section-title">Collection Results</div>', unsafe_allow_html=True)
    
    results_data = []
    for ticker, result in st.session_state.collection_results.items():
        company_info = TARGET_COMPANIES[ticker]
        scores = result.get('scores', {})
        
        status_display = f"{result['status']}"
        
        results_data.append({
            "Ticker": ticker,
            "Company": company_info['name'][:30],
            "Sector": company_info['sector'],
            "Status": status_display,
            "Tech Hiring": f"{scores.get('technology_hiring', 0):.1f}" if isinstance(scores.get('technology_hiring'), (int, float)) else 'N/A',
            "Innovation": f"{scores.get('innovation_activity', 0):.1f}" if isinstance(scores.get('innovation_activity'), (int, float)) else 'Queued',
            "Digital": f"{scores.get('digital_presence', 0):.1f}" if isinstance(scores.get('digital_presence'), (int, float)) else 'N/A',
            "Leadership": f"{scores.get('leadership_signals', 0):.1f}" if isinstance(scores.get('leadership_signals'), (int, float)) else 'N/A',
            "Composite": f"{result.get('composite_score', 0):.1f}" if result.get('composite_score') else 'Pending'
        })
    
    results_df = pd.DataFrame(results_data)

    # Style the dataframe with dark theme colors
    styled_df = results_df.style.set_properties(**{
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
        {'selector': '', 'props': [
            ('border-radius', '16px'),
            ('overflow', 'hidden'),
            ('width', '100%'),
        ]},
    ]).applymap(
        lambda v: 'color: #10b981; font-weight: 700;' if '✅' in str(v) else (
                  'color: #f59e0b; font-weight: 700;' if '⚠️' in str(v) else (
                  'color: #ef4444; font-weight: 700;' if '❌' in str(v) else '')),
        subset=['Status']
    ).applymap(
        lambda v: 'color: #06b6d4; font-weight: 600;' if str(v).replace('.', '').isdigit() and float(v) > 50
                  else ('color: #f59e0b;' if str(v).replace('.', '').isdigit() else ''),
        subset=['Tech Hiring', 'Innovation', 'Digital', 'Leadership', 'Composite']
    )

    st.dataframe(styled_df, use_container_width=True, hide_index=True)
    
    # Summary statistics

    st.markdown('<div class="section-title">Collection Summary</div>', unsafe_allow_html=True)
    
    col1, col2, col3, col4 = st.columns(4)
    
    successful = sum(1 for r in st.session_state.collection_results.values() if '✅' in r['status'])
    total_signals = sum(r['signals_collected'] for r in st.session_state.collection_results.values())
    
    composites = [r.get('composite_score', 0) for r in st.session_state.collection_results.values() if r.get('composite_score')]
    avg_composite = sum(composites) / len(composites) if composites else 0
    
    with col1:
        st.metric("Companies Processed", f"{successful}/{total_companies}")
    
    with col2:
        st.metric("Total Signals", total_signals)
    
    with col3:
        st.metric("Avg Composite Score", f"{avg_composite:.1f}")
    
    with col4:
        success_rate = (successful / total_companies * 100) if total_companies > 0 else 0
        st.metric("Success Rate", f"{success_rate:.0f}%")
    
    # Show logs
    st.divider()
    with st.expander("View Collection Logs", expanded=False):
        for log in st.session_state.collection_logs:
            if '✅' in log:
                color = "#10b981"
            elif '⚠️' in log:
                color = "#f59e0b"
            elif '❌' in log:
                color = "#ef4444"
            elif '⏳' in log:
                color = "#06b6d4"
            else:
                color = "#cbd5e1"
            st.markdown(
                f'<p style="color:{color}; font-size:0.85rem; '
                f'font-family:monospace; margin:0.2rem 0;">{log}</p>',
                unsafe_allow_html=True
            )
    # Export options
    st.divider()

    if st.button("Run Another Collection", use_container_width=True):
        # Clear state
        st.session_state.collection_running = False
        st.session_state.collection_progress = 0
        st.session_state.collection_results = {}
        st.session_state.collection_logs = []
        st.rerun()


    