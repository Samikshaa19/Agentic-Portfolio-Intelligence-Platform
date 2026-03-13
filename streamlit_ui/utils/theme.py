"""
Reusable theme components for consistent styling across all pages.
"""
import streamlit as st


def apply_page_theme():
    """
    Apply consistent theme styling to any page.
    Call this at the top of each page after st.set_page_config().
    """
    st.markdown("""
        <style>
            /* Main theme colors */
            :root {
                --primary-blue: #1e3a8a;
                --accent-blue: #3b82f6;
                --light-blue: #eff6ff;
                --bg-main: #f1f5f9;
                --bg-card: #ffffff;
                --text-primary: #1e293b;
                --text-secondary: #64748b;
                --border-gray: #e2e8f0;
            }

            /* Main app background */
            .stApp {
                background-color: var(--bg-main);
            }

            /* Main content area */
            .main .block-container {
                background-color: var(--bg-main);
                padding-top: 2rem;
            }

            /* Page header styling */
            .page-header {
                background: linear-gradient(90deg, var(--primary-blue) 0%, var(--accent-blue) 100%);
                padding: 1.5rem 2rem;
                border-radius: 8px;
                margin-bottom: 2rem;
                box-shadow: 0 2px 8px rgba(30, 58, 138, 0.15);
            }

            .page-header h1 {
                color: white;
                font-size: 2rem;
                font-weight: 600;
                margin: 0;
            }

            .page-header p {
                color: #dbeafe;
                font-size: 0.95rem;
                margin: 0.5rem 0 0 0;
            }

            /* Section headers */
            .section-header {
                background: var(--bg-card);
                padding: 0.75rem 1rem;
                border-left: 4px solid var(--accent-blue);
                margin: 1.5rem 0 1rem 0;
                border-radius: 4px;
                box-shadow: 0 1px 3px rgba(0, 0, 0, 0.05);
            }

            .section-header h3 {
                margin: 0;
                color: var(--primary-blue);
                font-size: 1.1rem;
            }

            /* Card/Container styling */
            div[data-testid="stVerticalBlock"] > div {
                background-color: var(--bg-card);
                border-radius: 8px;
                padding: 1rem;
                box-shadow: 0 1px 3px rgba(0, 0, 0, 0.05);
            }

            /* Info/Warning/Success boxes */
            .stAlert {
                background-color: var(--bg-card);
                border-radius: 6px;
            }

            /* Button styling */
            .stButton > button {
                border-radius: 6px;
                font-weight: 500;
                background-color: var(--accent-blue);
                color: white;
                border: none;
            }

            .stButton > button:hover {
                background-color: var(--primary-blue);
                border: none;
            }

            /* Metric cards */
            [data-testid="stMetricValue"] {
                font-size: 1.8rem;
                font-weight: 600;
                color: var(--primary-blue);
            }

            /* Dividers - styled breaks between sections */
            hr {
                margin: 2.5rem 0;
                border: none;
                height: 2px;
                background: linear-gradient(90deg, transparent, var(--border-gray), transparent);
            }

            /* Subheaders - section titles */
            h2, h3 {
                color: var(--primary-blue);
                font-weight: 600;
                margin-top: 2rem;
                margin-bottom: 1rem;
                padding-bottom: 0.5rem;
                border-bottom: 2px solid var(--light-blue);
            }

            /* Text input */
            .stTextInput > div > div > input {
                background-color: var(--bg-card);
                border: 1px solid var(--border-gray);
                border-radius: 6px;
                color: var(--text-primary);
            }

            /* Selectbox */
            .stSelectbox > div > div > div {
                background-color: var(--bg-card);
                border: 1px solid var(--border-gray);
                border-radius: 6px;
            }

            /* Dataframe */
            .stDataFrame {
                background-color: var(--bg-card);
                border-radius: 8px;
            }

            /* Tabs */
            .stTabs [data-baseweb="tab-list"] {
                background-color: var(--bg-card);
                border-radius: 8px;
                padding: 0.5rem;
            }

            .stTabs [data-baseweb="tab"] {
                color: var(--text-secondary);
                border-radius: 6px;
            }

            .stTabs [aria-selected="true"] {
                background-color: var(--accent-blue);
                color: white;
            }

            /* Sidebar styling */
            [data-testid="stSidebar"] {
                background-color: var(--bg-card);
                border-right: 1px solid var(--border-gray);
            }

            /* Sidebar navigation links */
            [data-testid="stSidebarNav"] {
                background-color: var(--bg-card);
                padding-top: 1rem;
            }

            /* Sidebar navigation list */
            [data-testid="stSidebarNav"] ul {
                padding: 0.5rem;
            }

            /* Individual navigation items */
            [data-testid="stSidebarNav"] li {
                margin-bottom: 0.25rem;
            }

            /* Navigation links */
            [data-testid="stSidebarNav"] a {
                background-color: var(--light-blue);
                border-radius: 6px;
                padding: 0.75rem 1rem;
                text-decoration: none;
                color: var(--text-primary);
                display: block;
                transition: all 0.2s ease;
                border-left: 3px solid transparent;
            }

            /* Navigation link hover */
            [data-testid="stSidebarNav"] a:hover {
                background-color: var(--accent-blue);
                color: white;
                border-left: 3px solid var(--primary-blue);
                transform: translateX(2px);
            }

            /* Active navigation link */
            [data-testid="stSidebarNav"] a[aria-current="page"] {
                background: linear-gradient(90deg, var(--primary-blue) 0%, var(--accent-blue) 100%);
                color: white;
                font-weight: 600;
                border-left: 3px solid var(--primary-blue);
            }

            /* Sidebar title */
            [data-testid="stSidebar"] h1 {
                color: var(--primary-blue);
                font-size: 1.5rem;
                font-weight: 600;
                padding: 1rem;
                border-bottom: 2px solid var(--border-gray);
            }

            /* Sidebar content */
            [data-testid="stSidebar"] .element-container {
                padding: 0.5rem 1rem;
            }
        </style>
    """, unsafe_allow_html=True)


def page_header(title: str, subtitle: str = ""):
    """
    Render a consistent page header.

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
    Render a consistent section header.

    Args:
        title: Section title
    """
    st.markdown(f"""
        <div class="section-header">
            <h3>{title}</h3>
        </div>
    """, unsafe_allow_html=True)
