"""
streamlit_ui/pages/analyst_notes.py

UI for analysts to submit DD notes, interviews, and findings.
"""

import streamlit as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from streamlit_ui.utils.api_client import APIClient

st.set_page_config(page_title="Analyst Notes | Org-AI-R", page_icon="📝", layout="wide")

api = APIClient()

st.title("📝 Analyst Notes Submission")
st.caption("Submit due diligence findings, interview transcripts, and data room summaries")

# ── Company Selection ──────────────────────────────────────────────────────
st.subheader("Select Company")

col1, col2 = st.columns([1, 3])
with col1:
    ticker = st.text_input("Ticker", placeholder="JPM", key="ticker").upper()

if not ticker:
    st.info("👆 Enter a company ticker to begin")
    st.stop()

# Fetch company
company = api.get_company_by_ticker(ticker)
if not company:
    st.error(f"❌ Company {ticker} not found")
    st.stop()

with col2:
    st.success(f"✅ {company['name']} ({ticker})")

st.divider()

# ── Note Type Tabs ─────────────────────────────────────────────────────────
tab1, tab2, tab3, tab4 = st.tabs([
    "🎤 Interview", 
    "🚩 DD Finding", 
    "📁 Data Room", 
    "👔 Meeting Notes"
])

# Get current user
assessor = st.session_state.get("user_email", "analyst@firm.com")

# ══════════════════════════════════════════════════════════════════════════
# TAB 1: INTERVIEW TRANSCRIPT
# ══════════════════════════════════════════════════════════════════════════

with tab1:
    st.subheader("Submit Interview Transcript")
    
    with st.form("interview_form"):
        interviewee = st.text_input(
            "Interviewee Name *",
            placeholder="Jane Smith"
        )
        
        interviewee_title = st.text_input(
            "Interviewee Title *",
            placeholder="Chief Data Officer"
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
            placeholder="Enter the interview transcript here...",
            height=300,
            help="Paste or type the full interview transcript"
        )
        
        submitted = st.form_submit_button("📝 Submit Interview", type="primary")
        
        if submitted:
            if not all([interviewee, interviewee_title, dimensions, transcript]):
                st.error("❌ Please fill all required fields")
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
                        
                        st.success(f"✅ Interview indexed successfully!")
                        st.info(f"Note ID: {result['note_id']}")
                        st.balloons()
                        
                    except Exception as e:
                        st.error(f"❌ Failed to index interview: {str(e)}")


# ══════════════════════════════════════════════════════════════════════════
# TAB 2: DD FINDING
# ══════════════════════════════════════════════════════════════════════════

with tab2:
    st.subheader("Submit DD Finding / Red Flag")
    
    with st.form("dd_finding_form"):
        finding_title = st.text_input(
            "Finding Title *",
            placeholder="Data Quality Gap Identified"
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
            placeholder="Describe the finding, gap, or risk...",
            height=250,
            help="Be specific about what was observed and why it matters"
        )
        
        submitted = st.form_submit_button("🚩 Submit Finding", type="primary")
        
        if submitted:
            if not all([finding_title, finding_text]):
                st.error("❌ Please fill all required fields")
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
                        
                        st.success(f"✅ Finding indexed successfully! {severity_color[severity]} {severity.upper()}")
                        st.info(f"Note ID: {result['note_id']}")
                        
                    except Exception as e:
                        st.error(f"❌ Failed to index finding: {str(e)}")


# ══════════════════════════════════════════════════════════════════════════
# TAB 3: DATA ROOM DOCUMENT
# ══════════════════════════════════════════════════════════════════════════

with tab3:
    st.subheader("Submit Data Room Document Summary")
    
    with st.form("data_room_form"):
        doc_name = st.text_input(
            "Document Name *",
            placeholder="ML_Platform_Architecture_2024.pdf"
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
            placeholder="Summarize the key findings from this data room document...",
            height=250,
            help="Focus on evidence relevant to AI readiness"
        )
        
        submitted = st.form_submit_button("📁 Submit Summary", type="primary")
        
        if submitted:
            if not all([doc_name, summary]):
                st.error("❌ Please fill all required fields")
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
                        
                        st.success(f"✅ Data room summary indexed successfully!")
                        st.info(f"Note ID: {result['note_id']}")
                        
                    except Exception as e:
                        st.error(f"❌ Failed to index summary: {str(e)}")


# ══════════════════════════════════════════════════════════════════════════
# TAB 4: MANAGEMENT MEETING
# ══════════════════════════════════════════════════════════════════════════

with tab4:
    st.subheader("Submit Management Meeting Notes")
    
    with st.form("meeting_form"):
        meeting_title = st.text_input(
            "Meeting Title *",
            placeholder="Q4 2024 Management Presentation"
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
            placeholder="Key points from the management meeting...",
            height=300,
            help="Document key takeaways, commitments, and observations"
        )
        
        submitted = st.form_submit_button("👔 Submit Notes", type="primary")
        
        if submitted:
            if not all([meeting_title, dimensions, notes]):
                st.error("❌ Please fill all required fields")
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
                        
                        st.success(f"✅ Meeting notes indexed successfully!")
                        st.info(f"Note ID: {result['note_id']}")
                        
                    except Exception as e:
                        st.error(f"❌ Failed to index notes: {str(e)}")


# ══════════════════════════════════════════════════════════════════════════
# VIEW EXISTING NOTES
# ══════════════════════════════════════════════════════════════════════════

st.divider()
st.subheader("📋 Existing Analyst Notes")

if st.button("Load Notes for This Company"):
    with st.spinner("Loading notes..."):
        try:
            notes_data = api.get_analyst_notes(company["id"])
            
            if notes_data["total_notes"] == 0:
                st.info("No analyst notes submitted yet for this company.")
            else:
                st.success(f"Found {notes_data['total_notes']} notes")
                
                for note in notes_data["notes"]:
                    source_icon = {
                        "interview_transcript": "🎤",
                        "dd_finding": "🚩",
                        "data_room_summary": "📁",
                        "management_meeting": "👔"
                    }.get(note["source_type"], "📝")
                    
                    with st.expander(f"{source_icon} {note['source_type']} - {note['dimension']}"):
                        st.markdown(f"**Note ID:** `{note['note_id']}`")
                        st.markdown(f"**Assessor:** {note['assessor']}")
                        st.markdown(f"**Created:** {note['created_at']}")
                        st.markdown(f"**Confidence:** {note['confidence']}")
                        
                        if note.get("interviewee"):
                            st.markdown(f"**Interviewee:** {note['interviewee']}")
                        
                        if note.get("severity"):
                            severity_color = {"high": "🔴", "medium": "🟡", "low": "🟢"}
                            st.markdown(f"**Severity:** {severity_color.get(note['severity'], '')} {note['severity']}")
                        
                        st.markdown("**Content:**")
                        st.text(note["content"])
                        
        except Exception as e:
            st.error(f"Failed to load notes: {str(e)}")