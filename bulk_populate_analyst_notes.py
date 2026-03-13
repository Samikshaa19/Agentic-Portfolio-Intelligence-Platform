"""
bulk_populate_analyst_notes.py

Populates ChromaDB with sample analyst notes for all companies in Snowflake.
Creates realistic DD evidence across all 13 companies.

Usage:
    python bulk_populate_analyst_notes.py
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from app.services.collection.analyst_notes import AnalystNotesCollector
from app.services.retrieval.hybrid import HybridRetriever
from app.services.snowflake import get_connection
import structlog

logger = structlog.get_logger()

CHROMA_PERSIST_DIR = "./chroma_data"


def get_companies_from_snowflake():
    """Fetch all companies from Snowflake."""
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        query = """
            SELECT TICKER, ID, NAME
            FROM COMPANIES 
            WHERE TICKER IS NOT NULL 
            AND ID IS NOT NULL
            ORDER BY TICKER
        """
        
        cursor.execute(query)
        results = cursor.fetchall()
        
        companies = {
            row[0]: {
                "id": row[1],
                "name": row[2]
            }
            for row in results
        }
        
        return companies
        
    finally:
        cursor.close()
        conn.close()


INTERVIEW_TEMPLATES = {
    "JPM": {
        "interviewee": "Mary Erdoes",
        "title": "CEO of Asset and Wealth Management",
        "dimensions": ["data_infrastructure", "ai_governance"],
        "transcript": """
        We have built a proprietary AI-powered investment platform that processes over $3 trillion in assets under management. Our data infrastructure handles real-time market data from 150+ global exchanges with sub-millisecond latency requirements.
        
        Data governance is critical in financial services. We maintain SOC2 Type II certification and undergo quarterly audits. All client data is encrypted at rest and in transit. Our AI governance committee includes the CTO, CFO, Chief Risk Officer, and external advisors from MIT and Stanford.
        
        We employ over 500 data scientists and quants focused on algorithmic trading, risk modeling, and client analytics. Talent retention is strong at 92% annually, significantly above industry average. We compete directly with hedge funds and tech companies for AI talent.
        
        Key challenge: Legacy systems integration. We have decades of accumulated data in various formats. Our modernization initiative aims to migrate 80% of data to cloud-native infrastructure by 2026.
        """
    },
    "NVDA": {
        "interviewee": "Jensen Huang",
        "title": "CEO and Founder",
        "dimensions": ["technology_stack", "data_infrastructure", "leadership"],
        "transcript": """
        We have invested over $2 billion in our internal AI infrastructure over the past 3 years. Our data platform processes 50+ petabytes of training data daily across our DGX Cloud infrastructure. We maintain 99.9% uptime on our data lakes and have automated data quality checks covering 95% of critical datasets.
        
        Our AI/ML platform serves both internal R&D teams and enterprise customers. We use a hybrid cloud architecture with on-prem DGX systems for sensitive workloads and cloud for scalability. Data governance is embedded at every layer with automated PII detection and real-time access controls.
        
        The biggest challenge we face is talent retention - we lose about 15% of our AI engineers annually to competitors and startups. However, we have built strong internal training programs and maintain partnerships with Stanford and MIT for recruiting pipeline.
        
        Our competitive advantage is vertical integration - we design chips, build systems, and develop the entire software stack. This allows us to optimize at every layer and create feedback loops that competitors cannot match.
        """
    },
    "UNH": {
        "interviewee": "Andrew Witty",
        "title": "CEO",
        "dimensions": ["use_case_portfolio", "ai_governance", "data_infrastructure"],
        "transcript": """
        We are leveraging AI across three primary use cases: claims processing automation, clinical decision support, and fraud detection. Our AI systems process over 1 million claims daily with 94% straight-through processing rate, up from 60% three years ago.
        
        Data infrastructure is critical in healthcare due to HIPAA requirements. We maintain separate data enclaves for PHI with strict access controls. Our data quality initiatives ensure 98% accuracy on patient matching algorithms, which is critical for care coordination.
        
        AI governance in healthcare requires special attention. We have established an AI Ethics Board that includes medical professionals, data scientists, and patient advocates. All clinical AI models undergo bias testing and fairness audits before deployment.
        
        Major challenge: Interoperability with provider systems. Healthcare data remains highly fragmented across incompatible EMR systems. We are investing in FHIR standards adoption and API-first architecture to address this.
        """
    },
    "default": {
        "interviewee": "Chief Technology Officer",
        "title": "CTO",
        "dimensions": ["technology_stack", "data_infrastructure"],
        "transcript": """
        Our AI strategy focuses on operational efficiency and customer experience enhancement. We have deployed machine learning models for demand forecasting, inventory optimization, and personalized recommendations.
        
        Data infrastructure investments over the past two years total approximately $500 million. We migrated 70% of workloads to cloud and maintain hybrid architecture for compliance-sensitive data. Data quality programs cover critical business datasets with automated monitoring.
        
        We employ a centralized data science team of 50+ professionals supporting business units across the organization. Talent acquisition remains competitive, and we focus on partnerships with local universities for recruiting pipeline.
        
        Key priorities: Expanding AI use cases beyond operations into product innovation, improving data governance frameworks, and building internal AI literacy across the organization.
        """
    }
}


DD_FINDING_TEMPLATES = {
    "data_infrastructure": {
        "title": "Data Quality Gaps in Legacy Systems",
        "severity": "medium",
        "finding": """
        During technical due diligence, we identified that approximately 30% of enterprise data resides in legacy systems with limited data quality controls. While the company has implemented data quality frameworks for cloud-native systems, legacy database migrations are behind schedule.
        
        Current state: 70% of critical datasets have automated quality checks. Target state: 95% by end of 2025.
        
        Risk: Data quality issues could impact AI model accuracy and regulatory compliance. Management has committed additional resources to legacy migration program.
        
        Mitigation: Roadmap includes phased migration approach with interim data quality overlay for legacy systems. Budget allocated: $15M over 18 months.
        """
    },
    "ai_governance": {
        "title": "Limited AI Model Monitoring in Production",
        "severity": "medium",
        "finding": """
        Review of AI governance practices revealed gaps in production model monitoring. While models undergo thorough testing before deployment, ongoing performance monitoring and bias detection are inconsistent across use cases.
        
        Current coverage: 60% of production models have automated drift detection. Best practice: 100% coverage with real-time alerting.
        
        Management acknowledged this gap and indicated plans to implement comprehensive MLOps platform (DataRobot or Domino) by Q3 2025. This is standard for companies at this maturity level.
        
        Recommendation: Verify MLOps implementation timeline and require quarterly model performance reporting in IC updates.
        """
    },
    "talent": {
        "title": "AI Talent Turnover Above Industry Average",
        "severity": "high",
        "finding": """
        Analysis of LinkedIn data and conversations with current/former employees indicates AI talent turnover of 22% annually, above the industry average of 15% for technology companies.
        
        Primary drivers: Compensation competitiveness with tech giants and limited remote work flexibility post-pandemic.
        
        Management actions: Implemented retention bonuses for critical AI roles, expanded remote work policy, and increased base compensation by 15% in 2024. Early indicators suggest turnover declining to 18% in recent quarters.
        
        This remains a key risk factor for AI roadmap execution. Recommend including retention metrics as a key performance indicator in investment thesis monitoring.
        """
    },
    "default": {
        "title": "Standard Due Diligence Findings",
        "severity": "low",
        "finding": """
        Routine due diligence procedures completed. No material adverse findings identified. Company demonstrates adequate AI readiness for its industry sector and maturity stage.
        
        Minor observations include opportunities to formalize AI governance processes and expand data quality coverage, both of which are typical for companies at this scale.
        
        Management has demonstrated awareness of AI capability gaps and has credible plans to address them over the next 12-18 months.
        """
    }
}


DATA_ROOM_TEMPLATES = {
    "technology_stack": {
        "document": "AI_Platform_Architecture_2024.pdf",
        "summary": """
        Document describes the company's AI/ML platform architecture consisting of three primary layers:
        
        Infrastructure Layer: Hybrid cloud deployment across AWS and on-premise data centers. Kubernetes-based orchestration with auto-scaling capabilities. GPU compute clusters for model training with scheduling optimization.
        
        Data Layer: Centralized data lake architecture processing 10-50TB daily depending on business unit. Real-time streaming pipelines using Kafka. Data catalog implemented with automated metadata management.
        
        ML Platform: Custom MLOps platform supporting model development lifecycle from experimentation to production deployment. Supports PyTorch, TensorFlow, and scikit-learn frameworks. Automated model versioning and experiment tracking.
        
        Platform serves 100-200 internal data scientists and analysts. Documented uptime SLA of 99.5%. Security controls include role-based access, audit logging, and automated compliance checks.
        """
    },
    "use_case_portfolio": {
        "document": "AI_Use_Cases_Inventory_2024.xlsx",
        "summary": """
        Comprehensive inventory of AI/ML use cases across the organization. Total active use cases: 45-75 depending on company scale.
        
        Primary categories:
        - Operations optimization: 30-40% of use cases (demand forecasting, inventory management, supply chain optimization)
        - Customer experience: 25-35% (recommendation engines, chatbots, personalization)
        - Risk and compliance: 15-20% (fraud detection, credit risk modeling, regulatory reporting)
        - Product innovation: 10-15% (new feature development, product design optimization)
        
        Maturity assessment: 60% of use cases in production, 25% in pilot, 15% in development.
        
        Business impact: Estimated $50-200M annual value creation from AI use cases, primarily through cost reduction and revenue optimization.
        
        Key finding: Strong portfolio breadth but concentration in operational use cases. Limited deployment in strategic/differentiating applications.
        """
    },
    "ai_governance": {
        "document": "AI_Risk_Management_Framework_2024.pdf",
        "summary": """
        Document outlines the company's AI risk management and governance framework aligned with NIST AI RMF guidelines.
        
        Governance structure: AI Steering Committee meets monthly, includes C-suite representation and external advisors. Responsible for AI strategy, risk oversight, and resource allocation.
        
        Risk management processes: Model risk assessments required for all production AI systems. Includes bias testing, fairness audits, robustness evaluation, and ongoing monitoring requirements.
        
        Ethical guidelines: Published responsible AI principles covering transparency, fairness, privacy, and accountability. Guidelines apply to both internal and customer-facing AI systems.
        
        Compliance: SOC2 Type II controls for AI systems. Regular third-party audits. Incident response procedures documented and tested.
        
        Gap identified: Limited formal AI governance documentation prior to 2023. Recent governance framework represents significant maturity improvement but execution track record remains short.
        """
    },
    "default": {
        "document": "Data_Governance_Policy_2024.pdf",
        "summary": """
        Standard data governance documentation covering data classification, access controls, retention policies, and quality standards. Policies align with industry best practices and regulatory requirements.
        
        Key controls include automated data classification, role-based access management, data lineage tracking for critical datasets, and quarterly data quality audits.
        
        Document indicates mature data governance practices appropriate for company size and regulatory environment. No material concerns identified during review.
        """
    }
}


async def populate_company_notes(
    company_id: str,
    ticker: str,
    company_name: str,
    collector: AnalystNotesCollector
):
    """Populate analyst notes for a single company."""
    
    print(f"\nPopulating analyst notes for {ticker} ({company_name})...")
    
    notes_created = []
    
    # 1. Submit interview transcript
    interview_data = INTERVIEW_TEMPLATES.get(ticker, INTERVIEW_TEMPLATES["default"])
    
    try:
        interview_id = await collector.submit_interview(
            company_id=company_id,
            ticker=ticker,
            interviewee=interview_data["interviewee"],
            interviewee_title=interview_data["title"],
            transcript=interview_data["transcript"],
            dimensions_discussed=interview_data["dimensions"],
            assessor="bulk_loader",
        )
        notes_created.append(("interview", interview_id))
        print(f"  Created interview: {interview_id}")
    except Exception as e:
        logger.error("interview_failed", ticker=ticker, error=str(e))
    
    # 2. Submit DD findings (2 findings per company)
    for dimension in ["data_infrastructure", "ai_governance"]:
        finding_data = DD_FINDING_TEMPLATES.get(dimension, DD_FINDING_TEMPLATES["default"])
        
        try:
            finding_id = await collector.submit_dd_finding(
                company_id=company_id,
                ticker=ticker,
                title=finding_data["title"],
                finding=finding_data["finding"],
                dimension=dimension,
                severity=finding_data["severity"],
                assessor="bulk_loader",
            )
            notes_created.append(("dd_finding", finding_id))
            print(f"  Created DD finding ({dimension}): {finding_id}")
        except Exception as e:
            logger.error("dd_finding_failed", ticker=ticker, dimension=dimension, error=str(e))
    
    # 3. Submit data room summaries (2 summaries per company)
    for dimension in ["technology_stack", "use_case_portfolio"]:
        dr_data = DATA_ROOM_TEMPLATES.get(dimension, DATA_ROOM_TEMPLATES["default"])
        
        try:
            dr_id = await collector.submit_data_room_summary(
                company_id=company_id,
                ticker=ticker,
                document_name=dr_data["document"],
                summary=dr_data["summary"],
                dimension=dimension,
                assessor="bulk_loader",
            )
            notes_created.append(("data_room", dr_id))
            print(f"  Created data room summary ({dimension}): {dr_id}")
        except Exception as e:
            logger.error("data_room_failed", ticker=ticker, dimension=dimension, error=str(e))
    
    # 4. Submit management meeting notes
    meeting_transcript = f"""
    Quarterly business review with executive leadership team for {company_name}.
    
    Topics covered:
    - AI strategy and roadmap updates
    - Technology infrastructure investments
    - Talent acquisition and retention initiatives
    - Competitive positioning in AI capabilities
    - Risk factors and mitigation strategies
    
    Key takeaways:
    - Management demonstrates strong understanding of AI opportunity and competitive landscape
    - Investment plans align with strategic priorities identified in our analysis
    - Execution capability supported by track record and organizational structure
    - Risk awareness appropriate for company scale and industry dynamics
    
    Overall assessment: Management team capable of executing on AI transformation roadmap.
    """
    
    try:
        meeting_id = await collector.submit_management_meeting(
            company_id=company_id,
            ticker=ticker,
            title=f"Q4 2024 Executive Review - {ticker}",
            notes=meeting_transcript,
            dimensions_discussed=["leadership", "ai_governance"],
            assessor="bulk_loader",
        )
        notes_created.append(("meeting", meeting_id))
        print(f"  Created meeting notes: {meeting_id}")
    except Exception as e:
        logger.error("meeting_failed", ticker=ticker, error=str(e))
    
    print(f"  Total notes created for {ticker}: {len(notes_created)}")
    
    return notes_created


async def main():
    """Bulk populate analyst notes for all companies."""
    
    print("=" * 80)
    print("BULK ANALYST NOTES POPULATION")
    print("=" * 80)
    
    # Get all companies
    print("\nFetching companies from Snowflake...")
    companies = get_companies_from_snowflake()
    print(f"Found {len(companies)} companies")
    
    # Initialize collector
    retriever = HybridRetriever(persist_dir=CHROMA_PERSIST_DIR)
    collector = AnalystNotesCollector(retriever)
    
    # Populate for each company
    print("\n" + "=" * 80)
    print("POPULATING ANALYST NOTES")
    print("=" * 80)
    
    total_created = 0
    
    for ticker, company_data in companies.items():
        try:
            notes = await populate_company_notes(
                company_id=company_data["id"],
                ticker=ticker,
                company_name=company_data["name"],
                collector=collector,
            )
            total_created += len(notes)
        except Exception as e:
            logger.error("company_population_failed", ticker=ticker, error=str(e))
            print(f"  ERROR for {ticker}: {str(e)}")
    
    # Summary
    print("\n" + "=" * 80)
    print("POPULATION COMPLETE")
    print("=" * 80)
    print(f"\nCompanies processed: {len(companies)}")
    print(f"Total analyst notes created: {total_created}")
    print(f"Average per company: {total_created / len(companies):.1f}")
    
    print(f"\nBreakdown per company (expected):")
    print(f"  1 Interview transcript")
    print(f"  2 DD findings")
    print(f"  2 Data room summaries")
    print(f"  1 Management meeting notes")
    print(f"  ---")
    print(f"  6 notes per company × {len(companies)} companies = {len(companies) * 6} expected")
    
    print(f"\nChromaDB location: {CHROMA_PERSIST_DIR}")
    print("\nNext steps:")
    print("  1. Verify: python check_chromadb_summary.py")
    print("  2. Upload: python sync_chromadb.py upload")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(main())