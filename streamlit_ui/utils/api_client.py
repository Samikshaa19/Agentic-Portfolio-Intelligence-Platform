import os
from urllib import response

from fastapi import params
from litellm import query
import requests
from typing import Dict, Any, Optional, List
import streamlit as st
from datetime import datetime

from app.models import dimension

class APIClient:
    
    def __init__(self, base_url: str = None):
        self.base_url = base_url or st.session_state.get("api_base", "http://127.0.0.1:8000/api/v1")
    
    def _handle_response(self, response: requests.Response) -> Dict[str, Any]:
        try:
            response.raise_for_status()
            return response.json()
        except requests.exceptions.HTTPError as e:
            if response.status_code == 404:
                return {}  # silent — missing data is expected for some endpoints
            if response.status_code == 404:
                return {}  # silent — missing data is expected for some endpoints
            st.error(f"API Error ({response.status_code}): {response.text}")
            return {}
        except requests.exceptions.RequestException as e:
            st.error(f"Connection Error: {str(e)}")
            return {}
    # def _handle_response(self, response: requests.Response) -> Dict[str, Any]:
    #     try:
    #         response.raise_for_status()
    #         return response.json()
    #     except requests.exceptions.HTTPError as e:
    #         st.error(f"API Error ({response.status_code}): {response.text}")
    #         return {}
    #     except requests.exceptions.RequestException as e:
    #         st.error(f"Connection Error: {str(e)}")
    #         return {}
    
    def health_check(self) -> Dict[str, Any]:
        """Check API health status"""
        try:
            response = requests.get(f"{self.base_url}/health", timeout=5)
            return self._handle_response(response)
        except:
            return {"status": "offline"}
    
    def get_companies(self, page: int = 1, page_size: int = 100, industry_id: str = None) -> Dict[str, Any]:
        """Get all companies with pagination"""
        params = {"page": page, "page_size": page_size}
        if industry_id:
            params["industry_id"] = industry_id
        
        response = requests.get(f"{self.base_url}/companies", params=params, timeout=120)
        return self._handle_response(response)
    
    def get_company(self, company_id: str) -> Dict[str, Any]:
        """Get a specific company by ID"""
        response = requests.get(f"{self.base_url}/companies/{company_id}", timeout=120)
        return self._handle_response(response)
    
    def create_company(self, name: str, ticker: str, industry_id: str, position_factor: float = 0.0, leadership_url: str = None) -> Dict[str, Any]:
        """Create a new company"""
        # CRITICAL FIX: Convert empty string to None
        # if leadership_url is not None and isinstance(leadership_url, str) and leadership_url.strip() == "":
        #     leadership_url = None

        data = {
            "name": name,
            "ticker": ticker,
            "industry_id": industry_id,
            "position_factor": position_factor,
            "leadership_url": leadership_url
        }
        print(f"\n{'='*60}")
        print(f"API CLIENT - create_company()")
        print(f"  name: {name}")
        print(f"  ticker: {ticker}")
        print(f"  leadership_url RECEIVED: '{leadership_url}'")
        print(f"  leadership_url IN JSON: {data['leadership_url']}")
        print(f"  Posting to: {self.base_url}/companies")
        print(f"{'='*60}\n")

        response = requests.post(f"{self.base_url}/companies", json=data, timeout=120)
        result = self._handle_response(response)

        if result:
            print(f"API RESPONSE leadership_url: '{result.get('leadership_url')}'")

        return result
    
    def get_industries(self, page: int = 1, page_size: int = 100) -> Dict[str, Any]:
        """Get all industries"""
        params = {"page": page, "page_size": page_size}
        response = requests.get(f"{self.base_url}/industries", params=params, timeout=120)
        return self._handle_response(response)
    
    def get_company_signals(self, company_id: str, category: str = None, page: int = 1, page_size: int = 20) -> Dict[str, Any]:
        """Get signals for a specific company"""
        params = {"page": page, "page_size": page_size}
        if category:
            params["category"] = category
        
        response = requests.get(
            f"{self.base_url}/signals/companies/{company_id}",
            params=params,
            timeout=120
        )
        return self._handle_response(response)
    
    def get_signal_summary(self, company_id: str) -> Dict[str, Any]:
        """Get aggregated signal summary for a company"""
        response = requests.get(
            f"{self.base_url}/signals/companies/{company_id}/summary",
            timeout=120
        )
        return self._handle_response(response)
    
    
    
    def refresh_signal_summary(self, company_id: str) -> Dict[str, Any]:
        """Recalculate signal summary for a company"""
        response = requests.post(
            f"{self.base_url}/signals/companies/{company_id}/summary/refresh",
            timeout=120
        )
        return self._handle_response(response)
    
    def get_assessments(
        self, 
        company_id: str = None,
        page: int = 1, 
        page_size: int = 20,
        status: str = None,
        assessment_type: str = None
    ) -> Dict[str, Any]:
        """Get assessments with filters"""
        params = {"page": page, "page_size": page_size}
        if company_id:
            params["company_id"] = company_id
        if status:
            params["status"] = status
        if assessment_type:
            params["assessment_type"] = assessment_type
        
        response = requests.get(f"{self.base_url}/assessments", params=params, timeout=120)
        return self._handle_response(response)
    
    def get_assessment(self, assessment_id: str) -> Dict[str, Any]:
        """Get assessment with dimension scores"""
        response = requests.get(f"{self.base_url}/assessments/{assessment_id}", timeout=120)
        return self._handle_response(response)
    
    def get_company_by_ticker(self, ticker: str) -> Optional[Dict[str, Any]]:
        """Find company by ticker symbol"""
        companies_data = self.get_companies(page_size=100)
        if companies_data and "items" in companies_data:
            for company in companies_data["items"]:
                if company.get("ticker", "").upper() == ticker.upper():
                    return company
        return None
    
    def get_or_create_company(
        self,
        ticker: str,
        name: str,
        sector: str = "Manufacturing",
        leadership_url: str = None
    ) -> Optional[str]:
        """Get existing company or create new one, returns company_id"""
        # Try to find existing company
        existing = self.get_company_by_ticker(ticker)
        if existing:
            return existing.get("id")
        
        # Get industry ID for sector
        industries = self.get_industries()
        if not industries or "items" not in industries:
            st.error(f"Failed to get industries")
            return None
        
        industry_id = None
        for industry in industries["items"]:
            if industry.get("sector", "").lower() == sector.lower():
                industry_id = industry.get("id")
                break
        
        if not industry_id:
            st.error(f"No industry found for sector: {sector}")
            return None
        
        # Create new company
        result = self.create_company(
            name=name,
            ticker=ticker,
            industry_id=industry_id,
            position_factor=0.0,
            leadership_url=leadership_url
        )
        
        if result and "id" in result:
            return result["id"]
        
        return None
    
    def collect_job_signals(
        self, 
        company_id: str, 
        company_name: str, 
        max_results: int = 20
    ) -> Dict[str, Any]:
        """Trigger job signal collection for a company"""
        params = {
            "company_id": company_id,
            "company_name": company_name,
            "max_results": max_results
        }
        response = requests.post(
            f"{self.base_url}/signals/collect-job-signals",
            params=params,
            timeout=300  # 5 minutes - job scraping can be slow
        )
        return self._handle_response(response)
    
    def collect_tech_signals(
        self,
        company_id: str,
        company_name: str,
        ticker: str
    ) -> Dict[str, Any]:
        """Trigger tech stack signal collection"""
        params = {
            "company_id": company_id,
            "company_name": company_name,
            "ticker": ticker
        }
        response = requests.post(
            f"{self.base_url}/signals/collect-tech-signals",
            params=params,
            timeout=120  # 2 minutes
        )
        return self._handle_response(response)
    
    def collect_patent_signals(
        self,
        company_id: str,
        assignee: str,
        years: int = 5
    ) -> Dict[str, Any]:
        """Trigger patent signal collection (queued as background task)"""
        params = {
            "company_id": company_id,
            "assignee": assignee,
            "years": years
        }
        response = requests.post(
            f"{self.base_url}/signals/collect-patent-signals",
            params=params,
            timeout=60  # Quick response (queued)
        )
        return self._handle_response(response)
    
    def collect_leadership_signals(
        self,
        company_id: str,
        ticker: str,
        company_name: str
    ) -> Dict[str, Any]:
        """Trigger leadership signal collection"""
        params = {
            "company_id": company_id,
            "ticker": ticker,
            "company_name": company_name
        }
        response = requests.post(
            f"{self.base_url}/signals/collect-leadership-signals",
            params=params,
            timeout=120  # 2 minutes
        )
        return self._handle_response(response)

    # ── Scoring endpoints ──

    def get_vr_score(self, company_id: str) -> Dict[str, Any]:
        """Calculate V^R score for a company"""
        response = requests.get(
            f"{self.base_url}/scoring/companies/{company_id}/vr",
            timeout=30
        )
        return self._handle_response(response)

    def get_dimension_scores(self, company_id: str) -> Dict[str, Any]:
        """Calculate all 7 dimension scores for a company"""
        response = requests.get(
            f"{self.base_url}/scoring/companies/{company_id}/dimensions",
            params={"include_audit_trail": True},
            timeout=300
        )
        return self._handle_response(response)

    def get_org_air_score(self, company_id: str) -> Dict[str, Any]:
        """Calculate full Org-AI-R score for a company"""
        response = requests.get(
            f"{self.base_url}/scoring/companies/{company_id}/org-air",
            timeout=300
        )
        return self._handle_response(response)

    def get_cached_memo(self, ticker: str, company_id: str) -> Optional[Dict[str, Any]]:
        """Fetch the most recent memo from S3 if it exists. Returns None if not found."""
        try:
            from app.services.s3_storage import get_memo_from_s3
            return get_memo_from_s3(ticker=ticker, company_id=company_id)
        except Exception:
            return None

    def generate_memo(self, company_id: str) -> Dict[str, Any]:
        """Generate PE-style investment memo for a company (Claude API call)"""
        response = requests.post(
            f"{self.base_url}/scoring/companies/{company_id}/memo",
            timeout=120  # Claude generation can be slow
        )
        return self._handle_response(response)

    def compare_vr_scores(self, company_ids: List[str]) -> Dict[str, Any]:
        """Compare V^R scores across multiple companies"""
        response = requests.post(
            f"{self.base_url}/scoring/companies/vr/compare",
            json=company_ids,
            timeout=60
        )
        return self._handle_response(response)

    def update_company(self, company_id: str, name: str, ticker: str, industry_id: str, position_factor: float, leadership_url: str = None) -> Dict[str, Any]:
        # CRITICAL FIX: Convert empty string to None
        if leadership_url is not None and isinstance(leadership_url, str) and leadership_url.strip() == "":
            leadership_url = None

        data = {
            "name": name,
            "ticker": ticker,
            "industry_id": industry_id,
            "position_factor": position_factor,
            "leadership_url": leadership_url
        }

        print(f"\nAPI CLIENT - update_company({company_id})")
        print(f"  leadership_url: '{leadership_url}'")

        response = requests.put(f"{self.base_url}/companies/{company_id}", json=data, timeout=120)
        result = self._handle_response(response)

        if result:
            print(f"  Updated leadership_url: '{result.get('leadership_url')}'")

        return result

    def delete_company(self, company_id: str) -> bool:
        response = requests.delete(f"{self.base_url}/companies/{company_id}", timeout=120)
        return response.status_code == 204

    def hard_delete_company(self, company_id: str) -> bool:
        response = requests.delete(f"{self.base_url}/companies/{company_id}/hard", timeout=120)
        return response.status_code == 204

    def create_industry(self, name: str, sector: str, h_r_base: float) -> Dict[str, Any]:
        data = {"name": name, "sector": sector, "h_r_base": h_r_base}
        response = requests.post(f"{self.base_url}/industries", json=data, timeout=120)
        return self._handle_response(response)

    def delete_industry(self, industry_id: str) -> bool:
        response = requests.delete(f"{self.base_url}/industries/{industry_id}", timeout=120)
        return response.status_code == 204

    def get_sectors(self) -> list:
        response = requests.get(f"{self.base_url}/sectors", timeout=120)
        result = self._handle_response(response)
        return result if isinstance(result, list) else []


    def get_justification(self, company_id: str, dimension: str,
                          score: float, level: int, level_name: str,
                          rubric_criteria: str, rubric_keywords: list,
                          top_k: int = 15) -> Dict[str, Any]:
        """POST /api/v1/justify — full payload required by JustifyRequest."""
        response = requests.post(
            f"{self.base_url}/justify",
            json={
                "company_id":      company_id,
                "dimension":       dimension,
                "score":           score,
                "level":           level,
                "level_name":      level_name,
                "rubric_criteria": rubric_criteria,
                "rubric_keywords": rubric_keywords,
                "top_k":           top_k,
            },
            timeout=120,
        )
        return self._handle_response(response)

    def get_justification_stream(self, company_id: str, dimension: str,
                                 score: float, level: int, level_name: str,
                                 rubric_criteria: str, rubric_keywords: list,
                                 top_k: int = 15):
        """
        POST /api/v1/justify/stream — SSE streaming version.

        Yields tuples of (event_type, data) for each SSE event.
        """
        import json

        response = requests.post(
            f"{self.base_url}/justify/stream",
            json={
                "company_id":      company_id,
                "dimension":       dimension,
                "score":           score,
                "level":           level,
                "level_name":      level_name,
                "rubric_criteria": rubric_criteria,
                "rubric_keywords": rubric_keywords,
                "top_k":           top_k,
            },
            stream=True,
            timeout=120,
        )

        for line in response.iter_lines():
            if not line:
                continue

            line = line.decode('utf-8')

            # Parse SSE format: "event: xyz" or "data: {...}"
            if line.startswith('event:'):
                event_type = line.split(':', 1)[1].strip()
            elif line.startswith('data:'):
                data_str = line.split(':', 1)[1].strip()
                try:
                    data = json.loads(data_str)
                    yield (event_type if 'event_type' in locals() else 'message', data)
                except json.JSONDecodeError:
                    continue

    def get_ic_prep(self, ticker: str, dimensions: list = None) -> Dict[str, Any]:
        """POST /api/v1/rag/ic-prep — company_id field accepts ticker directly."""
        body = {"company_id": ticker}
        if dimensions:
            body["focus_dimensions"] = dimensions  # ← matches ICPrepRequest field name
        response = requests.post(
            f"{self.base_url}/rag/ic-prep",
            json=body,
            timeout=300,
        )
        return self._handle_response(response)

    # ══════════════════════════════════════════════════════════════════════════
    # ANALYST NOTES METHODS
    # ══════════════════════════════════════════════════════════════════════════

    def submit_interview_note(
        self,
        company_id: str,
        ticker: str,
        interviewee: str,
        interviewee_title: str,
        transcript: str,
        dimensions_discussed: list,
        assessor: str
    ):
        """Submit interview transcript."""
        response = requests.post(
            f"{self.base_url}/analyst-notes/interview",
            json={
                "company_id": company_id,
                "ticker": ticker,
                "interviewee": interviewee,
                "interviewee_title": interviewee_title,
                "transcript": transcript,
                "dimensions_discussed": dimensions_discussed,
                "assessor": assessor
            },
            timeout=30
        )
        return self._handle_response(response)

    def submit_dd_finding(
        self,
        company_id: str,
        ticker: str,
        title: str,
        finding: str,
        dimension: str,
        severity: str,
        assessor: str
    ):
        """Submit DD finding."""
        response = requests.post(
            f"{self.base_url}/analyst-notes/dd-finding",
            json={
                "company_id": company_id,
                "ticker": ticker,
                "title": title,
                "finding": finding,
                "dimension": dimension,
                "severity": severity,
                "assessor": assessor
            },
            timeout=30
        )
        return self._handle_response(response)

    def submit_data_room_summary(
        self,
        company_id: str,
        ticker: str,
        document_name: str,
        summary: str,
        dimension: str,
        assessor: str
    ):
        """Submit data room document summary."""
        response = requests.post(
            f"{self.base_url}/analyst-notes/data-room",
            json={
                "company_id": company_id,
                "ticker": ticker,
                "document_name": document_name,
                "summary": summary,
                "dimension": dimension,
                "assessor": assessor
            },
            timeout=30
        )
        return self._handle_response(response)

    def submit_meeting_notes(
        self,
        company_id: str,
        ticker: str,
        title: str,
        notes: str,
        dimensions_discussed: list,
        assessor: str
    ):
        """Submit management meeting notes."""
        response = requests.post(
            f"{self.base_url}/analyst-notes/meeting",
            json={
                "company_id": company_id,
                "ticker": ticker,
                "title": title,
                "notes": notes,
                "dimensions_discussed": dimensions_discussed,
                "assessor": assessor
            },
            timeout=30
        )
        return self._handle_response(response)

    def get_analyst_notes(
        self,
        company_id: str,
        note_type: str = None,
        dimension: str = None
    ):
        """Get all analyst notes for a company."""
        params = {}
        if note_type:
            params["note_type"] = note_type
        if dimension:
            params["dimension"] = dimension

        response = requests.get(
            f"{self.base_url}/analyst-notes/company/{company_id}",
            params=params,
            timeout=30
        )
        return self._handle_response(response)

    # ══════════════════════════════════════════════════════════════════════════
    # SEARCH METHODS
    # ══════════════════════════════════════════════════════════════════════════

    def search_evidence(
        self,
        query: str,
        company_id: str = "",
        dimension: str = None,
        top_k: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Search evidence chunks in ChromaDB.
        GET /api/v1/search
        """
        params = {
            "query": query,
            "company_id": company_id,
            "top_k": top_k
        }
        if dimension:
            params["dimension"] = dimension

        response = requests.get(
            f"{self.base_url}/search",
            params=params,
            timeout=120
        )
        return self._handle_response(response)

    def search_evidence_by_dimensions(
        self,
        query: str,
        company_id: str,
        top_k: int = 5
    ) -> Dict[str, List[Dict[str, Any]]]:
        """
        Search evidence across all 7 dimensions at once.
        GET /api/v1/search/dimensions
        """
        params = {
            "query": query,
            "company_id": company_id,
            "top_k": top_k
        }

        response = requests.get(
            f"{self.base_url}/search/dimensions",
            params=params,
            timeout=120
        )
        return self._handle_response(response)
    
    def trigger_dag(self, dag_id: str) -> Dict[str, Any]:
        """POST to Airflow API to trigger a DAG run."""
        airflow_base = os.getenv("AIRFLOW_API_BASE", "http://localhost:8080/api/v1")
        airflow_user = os.getenv("AIRFLOW_USERNAME", "admin")
        airflow_pass = os.getenv("AIRFLOW_PASSWORD", "admin123")
        try:
            resp = requests.post(
                f"{airflow_base}/dags/{dag_id}/dagRuns",
                json={"conf": {}},
                auth=(airflow_user, airflow_pass),
                timeout=10,
            )
            return self._handle_response(resp)
        except Exception as e:
            return {"error": str(e)}

    def get_dag_status(self, dag_id: str) -> Dict[str, Any]:
        """GET latest DAG run status from Airflow."""
        airflow_base = os.getenv("AIRFLOW_API_BASE", "http://localhost:8080/api/v1")
        airflow_user = os.getenv("AIRFLOW_USERNAME", "admin")
        airflow_pass = os.getenv("AIRFLOW_PASSWORD", "admin123")
        try:
            resp = requests.get(
                f"{airflow_base}/dags/{dag_id}/dagRuns?limit=1&order_by=-start_date",
                auth=(airflow_user, airflow_pass),
                timeout=10,
            )
            data = self._handle_response(resp)
            runs = data.get("dag_runs", [])
            return runs[0] if runs else {}
        except Exception as e:
            return {"error": str(e)}