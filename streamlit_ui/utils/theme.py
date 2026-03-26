"""
Reusable theme components for consistent styling across all pages.
Mirrors the dark theme used in home.py exactly.
"""
import streamlit as st


def apply_page_theme():
    """
    Apply consistent dark theme styling to any page.
    Call this at the top of each page after st.set_page_config().
    """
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

            /* Consistent spacing between sections */
            .element-container {
                margin-bottom: 0 !important;
            }

            /* Hero / Page Header */
            .page-header {
                background: var(--gradient-hero);
                padding: 3.5rem 2.5rem;
                border-radius: 24px;
                margin-bottom: 2.5rem;
                box-shadow: var(--shadow-card);
                position: relative;
                overflow: hidden;
                border: 1px solid rgba(255, 255, 255, 0.1);
            }

            .page-header::before {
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
                0%   { transform: translateX(-50%) translateY(-50%) rotate(0deg); }
                100% { transform: translateX(-50%) translateY(-50%) rotate(360deg); }
            }

            .page-header h1 {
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
                position: relative;
                z-index: 1;
            }

            .page-header p {
                color: rgba(255, 255, 255, 0.95);
                font-size: 1.15rem;
                font-weight: 400;
                margin: 0;
                line-height: 1.7;
                text-shadow: 0 2px 8px rgba(0, 0, 0, 0.2);
                position: relative;
                z-index: 1;
            }

            /* Section Headers */
            .section-header {
                display: flex;
                align-items: center;
                gap: 0.75rem;
                margin: 3rem 0 1.5rem 0;
            }

            .section-header::before {
                content: '';
                display: inline-block;
                width: 5px;
                height: 32px;
                background: var(--gradient-purple);
                border-radius: 3px;
                box-shadow: var(--shadow-glow);
                flex-shrink: 0;
            }

            .section-header h3 {
                color: var(--text-primary) !important;
                font-size: 1.85rem;
                font-weight: 800;
                margin: 0;
                border: none !important;
                padding: 0 !important;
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

            /* Sidebar Styling */
            [data-testid="stSidebar"] {
                background: var(--bg-secondary);
                border-right: 1px solid rgba(255, 255, 255, 0.05);
            }

            [data-testid="stSidebar"] .element-container {
                padding: 0.5rem 1rem;
            }

            [data-testid="stSidebar"] * { color: var(--text-primary) !important; }

            /* Sidebar nav links */
            [data-testid="stSidebarNav"] a {
                border-radius: 10px;
                padding: 0.6rem 1rem;
                color: var(--text-muted) !important;
                transition: all 0.2s ease;
            }

            [data-testid="stSidebarNav"] a:hover {
                background: rgba(192, 132, 252, 0.15);
                color: var(--accent-purple) !important;
                transform: translateX(2px);
            }

            [data-testid="stSidebarNav"] a[aria-current="page"] {
                background: var(--gradient-purple);
                color: white !important;
                font-weight: 600;
            }

            /* Sidebar Title */
            .sidebar-title {
                background: var(--gradient-hero);
                color: white;
                padding: 2rem 1.25rem;
                margin: -1rem -1rem 1.5rem -1rem;
                border-radius: 0;
                text-align: center;
                box-shadow: var(--shadow-glow);
                position: relative;
                overflow: hidden;
            }

            .sidebar-title::before {
                content: '';
                position: absolute;
                top: 0; left: 0; right: 0; bottom: 0;
                background: linear-gradient(45deg, transparent 30%, rgba(255, 255, 255, 0.1) 50%, transparent 70%);
                animation: shine 3s infinite;
            }

            @keyframes shine {
                0%, 100% { transform: translateX(-100%); }
                50%       { transform: translateX(100%); }
            }

            .sidebar-title h2 {
                margin: 0;
                font-size: 1.65rem;
                font-weight: 800;
                color: white;
                position: relative;
                z-index: 1;
                text-shadow: 0 2px 8px rgba(0, 0, 0, 0.3);
            }

            .sidebar-title p {
                margin: 0.5rem 0 0 0;
                font-size: 0.85rem;
                opacity: 0.95;
                color: rgba(255, 255, 255, 0.95);
                position: relative;
                z-index: 1;
            }

            /* Sidebar Stats */
            .sidebar-stat {
                background: var(--card-bg);
                border-radius: 16px;
                padding: 1.25rem;
                margin: 0.75rem 0;
                box-shadow: var(--shadow-card);
                border: 1px solid rgba(255, 255, 255, 0.05);
                transition: all 0.3s ease;
            }

            .sidebar-stat:hover {
                transform: translateX(4px);
                border-color: rgba(192, 132, 252, 0.3);
            }

            /* Inputs & selects */
            .stTextInput > div > div > input,
            .stSelectbox > div > div,
            .stMultiSelect > div > div,
            .stNumberInput > div > div > input {
                background: var(--bg-secondary) !important;
                border: 1px solid rgba(255, 255, 255, 0.1) !important;
                border-radius: 12px !important;
                color: var(--text-primary) !important;
            }

            input::placeholder { color: rgba(255, 255, 255, 0.4) !important; }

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

            /* Tabs */
            .stTabs [data-baseweb="tab-list"] {
                background: var(--bg-secondary);
                border-radius: 12px;
                padding: 4px;
                gap: 4px;
            }

            .stTabs [data-baseweb="tab"] {
                border-radius: 10px;
                color: var(--text-muted) !important;
                font-weight: 600;
                padding: 0.6rem 1.25rem;
            }

            .stTabs [aria-selected="true"] {
                background: var(--gradient-purple) !important;
                color: white !important;
            }

            /* Streamlit metric override */
            [data-testid="stMetricValue"] { color: var(--text-primary) !important; }
            [data-testid="stMetricLabel"] { color: var(--text-secondary) !important; }

            /* Info/Warning/Success boxes */
            .stAlert {
                border-radius: 16px;
                border: none;
                box-shadow: var(--shadow-card);
                background: var(--card-bg) !important;
                border: 1px solid rgba(255, 255, 255, 0.05);
            }

            /* DataFrames */
            .dataframe {
                border-radius: 16px !important;
                overflow: hidden !important;
                box-shadow: var(--shadow-card);
                background: var(--card-bg) !important;
                border: 1px solid rgba(255, 255, 255, 0.05) !important;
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

            /* Caption text */
            .stCaption { color: var(--text-muted) !important; }

            /* Text styling */
            h1, h2, h3, h4, h5, h6 { color: var(--text-primary) !important; }
            p, span, div { color: var(--text-secondary); }

            /* Markdown text */
            .stMarkdown { color: var(--text-secondary); }

            /* Strong/bold text */
            strong { color: var(--text-primary); }

            /* Links */
            a {
                color: var(--accent-cyan);
                text-decoration: none;
                transition: all 0.2s ease;
            }

            a:hover { color: var(--accent-purple); }

            /* Column alignment */
            [data-testid="column"] {
                display: flex !important;
                flex-direction: column !important;
            }

            [data-testid="column"] > div {
                display: flex !important;
                flex-direction: column !important;
            }

            /* Dividers */
            hr {
                border: none;
                height: 1px;
                background: rgba(255, 255, 255, 0.08);
                margin: 2rem 0;
            }

            /* Remove default streamlit branding colors */
            .stApp header { background: transparent !important; }
        </style>
    """, unsafe_allow_html=True)


def page_header(title: str, subtitle: str = ""):
    """
    Render a consistent hero-style page header matching home.py.

    Args:
        title: Main page title
        subtitle: Optional subtitle/description
    """
    subtitle_html = f"<p>{subtitle}</p>" if subtitle else ""
    st.markdown(f"""
        <div class="page-header">
            <h1>{title}</h1>
            {subtitle_html}
        </div>
    """, unsafe_allow_html=True)


def section_header(title: str):
    """
    Render a consistent section header matching home.py's section-title style.

    Args:
        title: Section title
    """
    st.markdown(f"""
        <div class="section-header">
            <h3>{title}</h3>
        </div>
    """, unsafe_allow_html=True)
