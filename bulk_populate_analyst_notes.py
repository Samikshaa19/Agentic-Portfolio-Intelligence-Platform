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
    # ========== BANKING / FINANCIAL SERVICES ==========
    "JPM": {
        "interviewee": "Mary Erdoes",
        "title": "CEO of Asset and Wealth Management",
        "dimensions": ["data_infrastructure", "ai_governance", "talent"],
        "transcript": """
        We have built a proprietary AI-powered investment platform that processes over $3 trillion in assets under management. Our data infrastructure handles real-time market data from 150+ global exchanges with sub-millisecond latency requirements.

        Data governance is critical in financial services. We maintain SOC2 Type II certification and undergo quarterly audits. All client data is encrypted at rest and in transit. Our AI governance committee includes the CTO, CFO, Chief Risk Officer, and external advisors from MIT and Stanford.

        We employ over 500 data scientists and quants focused on algorithmic trading, risk modeling, and client analytics. Talent retention is strong at 92% annually, significantly above industry average. We compete directly with hedge funds and tech companies for AI talent.

        Key challenge: Legacy systems integration. We have decades of accumulated data in various formats. Our modernization initiative aims to migrate 80% of data to cloud-native infrastructure by 2026.
        """
    },
    "GS": {
        "interviewee": "Marco Argenti",
        "title": "Chief Information Officer",
        "dimensions": ["technology_stack", "ai_governance", "use_case_portfolio"],
        "transcript": """
        Goldman Sachs has transformed into a technology company that does banking. We have 12,000 engineers and 40% of our workforce is in technology. Our Marcus platform processes millions of transactions daily using ML-powered fraud detection and credit risk models.

        We built our own quant platform that runs thousands of trading algorithms simultaneously. Data latency is measured in microseconds. Our AI models analyze market sentiment from news, social media, and alternative data sources in real-time to inform trading strategies.

        AI governance is embedded in our risk management framework. Every trading algorithm undergoes model risk review. We have dedicated teams for bias testing, particularly for consumer lending models to ensure fair lending practices.

        Our competitive advantage is data - decades of proprietary trading data, client interactions, and market intelligence. We're now packaging our technology platform as a service for other financial institutions through our Platform Solutions group.
        """
    },
    "BAC": {
        "interviewee": "Cathy Bessant",
        "title": "Chief Operations and Technology Officer",
        "dimensions": ["data_infrastructure", "use_case_portfolio", "culture"],
        "transcript": """
        Bank of America serves 68 million consumers and small businesses. Our AI assistant Erica has handled over 1.5 billion client requests. We process 7 billion transactions monthly, and AI is central to fraud detection, risk assessment, and customer service.

        Data infrastructure is our foundation - we maintain one of the largest private clouds in banking with 200+ petabytes of data. Migration from legacy mainframes to cloud-native architecture is 75% complete. Data quality is monitored in real-time across 3,000+ critical data elements.

        We've invested heavily in AI education across the organization. Over 20,000 employees have completed AI literacy training. Our culture emphasizes responsible AI - we published AI principles focused on fairness, transparency, and accountability.

        Key focus area: Expanding AI use cases from operational efficiency to revenue generation. Current pilots include AI-powered investment advisory and small business cash flow forecasting.
        """
    },

    # ========== TECHNOLOGY ==========
    "NVDA": {
        "interviewee": "Jensen Huang",
        "title": "CEO and Founder",
        "dimensions": ["technology_stack", "leadership", "use_case_portfolio"],
        "transcript": """
        We have invested over $2 billion in our internal AI infrastructure over the past 3 years. Our data platform processes 50+ petabytes of training data daily across our DGX Cloud infrastructure. We maintain 99.9% uptime on our data lakes and have automated data quality checks covering 95% of critical datasets.

        Our AI/ML platform serves both internal R&D teams and enterprise customers. We use a hybrid cloud architecture with on-prem DGX systems for sensitive workloads and cloud for scalability. Data governance is embedded at every layer with automated PII detection and real-time access controls.

        The biggest challenge we face is talent retention - we lose about 15% of our AI engineers annually to competitors and startups. However, we have built strong internal training programs and maintain partnerships with Stanford and MIT for recruiting pipeline.

        Our competitive advantage is vertical integration - we design chips, build systems, and develop the entire software stack. This allows us to optimize at every layer and create feedback loops that competitors cannot match.
        """
    },
    "GOOGL": {
        "interviewee": "Sundar Pichai",
        "title": "CEO",
        "dimensions": ["technology_stack", "use_case_portfolio", "talent"],
        "transcript": """
        AI is foundational to Google - from Search to YouTube recommendations to Cloud AI services. We process over 8.5 billion searches daily, all powered by our AI systems. Our infrastructure includes proprietary TPUs optimized for neural network workloads at massive scale.

        Google Brain and DeepMind teams have published over 1,000 AI research papers. We open-source key technologies like TensorFlow to advance the field while maintaining competitive advantages in proprietary models and training data. Our Gemini models represent the next generation of multimodal AI.

        Talent density is critical - we have 30,000+ engineers working on AI across the company. Retention is strong due to research culture, computational resources, and ability to work on problems at unprecedented scale. Competition from startups is increasing, but our research reputation remains a key differentiator.

        AI governance challenges center on responsible deployment at global scale. We've established AI principles and review processes, but rapid innovation pace creates ongoing governance challenges.
        """
    },
    "MSFT": {
        "interviewee": "Satya Nadella",
        "title": "CEO",
        "dimensions": ["use_case_portfolio", "ai_governance", "technology_stack"],
        "transcript": """
        Microsoft is infusing AI across every product - from Copilot in Microsoft 365 to Azure AI services. Our partnership with OpenAI gives us unique positioning in generative AI. We're seeing AI adoption accelerate faster than any technology in our history.

        Azure AI is growing 100%+ year-over-year. We serve customers across every industry with pre-built AI services, ML platform capabilities, and infrastructure for training and deploying models. Our responsible AI framework guides development across all products.

        We've invested $13 billion in OpenAI and are building supercomputer infrastructure specifically for AI workloads. Our competitive advantage is integration - AI embedded in products used by billions, combined with enterprise cloud infrastructure.

        Key challenge is responsible AI at scale. We've established a 350-person Office of Responsible AI, developed fairness tools, and implemented review processes. But deploying generative AI responsibly remains an evolving challenge requiring ongoing governance innovation.
        """
    },
    "META": {
        "interviewee": "Yann LeCun",
        "title": "Chief AI Scientist",
        "dimensions": ["technology_stack", "use_case_portfolio", "talent"],
        "transcript": """
        Meta's AI research spans computer vision, NLP, and recommendation systems serving 3+ billion users. Our feeds are powered by AI ranking models that process trillions of data points daily. We've built custom silicon (MTIA chips) optimized for inference workloads.

        Our approach emphasizes open research - we've open-sourced LLaMA models, PyTorch, and numerous AI tools. This accelerates ecosystem development while letting us attract top research talent. Our AI research teams publish extensively and compete for talent with academia.

        Infrastructure scale is unique - we train models on clusters of 10,000+ GPUs. Data includes user interactions, content, and engagement patterns across Facebook, Instagram, WhatsApp. Privacy-preserving ML is critical given regulatory scrutiny.

        Key focus is expanding AI capabilities from content recommendation to content creation, AR/VR experiences, and ultimately the metaverse vision. Technical challenges include real-time multimodal AI and on-device intelligence.
        """
    },

    # ========== HEALTHCARE ==========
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
    "JNJ": {
        "interviewee": "Dr. Paul Stoffels",
        "title": "Vice Chairman of the Executive Committee and Chief Scientific Officer",
        "dimensions": ["use_case_portfolio", "technology_stack", "ai_governance"],
        "transcript": """
        Johnson & Johnson leverages AI across drug discovery, clinical trials, and surgical robotics. Our pharmaceutical division uses ML to identify drug candidates and predict clinical trial outcomes. We've reduced drug discovery timelines by 30% through AI-assisted compound screening.

        Our surgical robotics platform generates massive amounts of data from procedures. Computer vision and ML analyze surgical technique, outcomes, and complications to improve training and patient safety. We're building the world's largest repository of surgical procedure data.

        Data governance is paramount given FDA oversight and patient safety implications. All AI models used in medical devices undergo rigorous validation. We maintain separate development and production environments with strict change control.

        R&D productivity is our key metric - we're investing $15 billion annually in innovation. AI is amplifying researcher productivity by 20-30% through automated literature review, experiment design, and data analysis. Our challenge is integrating AI tools into existing research workflows.
        """
    },

    # ========== RETAIL ==========
    "WMT": {
        "interviewee": "Suresh Kumar",
        "title": "Global Chief Technology Officer and Chief Development Officer",
        "dimensions": ["use_case_portfolio", "data_infrastructure", "technology_stack"],
        "transcript": """
        Walmart operates at unprecedented scale - 10,500 stores globally, 220 million customer transactions weekly. AI powers our supply chain, pricing, assortment planning, and customer experience. Our data infrastructure processes 2.5 petabytes of data hourly from point-of-sale, sensors, and mobile apps.

        We've built one of the world's largest item catalogs - 800 million products across markets. Computer vision and NLP classify products, detect quality issues, and power search and recommendations. Our autonomous inventory management reduces out-of-stocks by 30%.

        Technology stack combines cloud, edge computing, and IoT. We deployed computer vision cameras in stores for shelf analytics and checkout-free shopping experiences. Our supply chain uses ML for demand forecasting, route optimization, and warehouse automation.

        Cultural transformation is ongoing - we've hired 3,000 technologists from Silicon Valley and acquired startups to build modern engineering culture. Key challenge is legacy systems integration while maintaining operational continuity across global footprint.
        """
    },
    "COST": {
        "interviewee": "Ron Vachris",
        "title": "President and COO",
        "dimensions": ["use_case_portfolio", "culture", "data_infrastructure"],
        "transcript": """
        Costco's AI strategy emphasizes operational excellence and member experience. We leverage ML for demand forecasting, which is critical for our limited-SKU, high-volume model. Inventory turns are 12x annually, requiring precise forecasting to minimize waste and stockouts.

        Our membership model generates rich transaction data. We analyze purchasing patterns to optimize product mix, pricing, and merchandising. AI powers our private label development - identifying product opportunities based on member purchasing behavior and market gaps.

        Culture is our competitive advantage. We invest heavily in employee training and retention, with 94% employee satisfaction. Technology augments rather than replaces workers. Self-checkout and inventory robots are deployed to improve member experience while maintaining our high-touch service model.

        Data infrastructure is pragmatic - we don't over-invest in bleeding edge technology. Cloud migration is gradual and measured. Our focus is reliable, scalable systems that support business operations without disrupting our proven model.
        """
    },

    # ========== INDUSTRIAL ==========
    "CAT": {
        "interviewee": "Jim Umpleby",
        "title": "CEO",
        "dimensions": ["use_case_portfolio", "technology_stack", "data_infrastructure"],
        "transcript": """
        Caterpillar is transforming from equipment manufacturer to technology company. Our connected machines transmit terabytes of operational data daily - engine performance, fuel consumption, operator behavior. This powers predictive maintenance, autonomous operations, and customer productivity optimization.

        We've deployed AI across manufacturing - computer vision for quality control, ML for production scheduling, and robotics for welding and assembly. Our factories achieve 99.7% uptime through predictive maintenance. Yield improvements from AI-optimized processes save $200M annually.

        Product innovation leverages AI - autonomous mining trucks, grade control systems, and remote operation capabilities. Our mining customers achieve 20-30% productivity gains through AI-powered fleet management. We're positioning as a solutions provider, not just equipment seller.

        Data infrastructure challenges include connecting legacy equipment, standardizing data formats across product lines, and building analytics infrastructure. We're migrating from on-prem to hybrid cloud, with edge computing for real-time equipment control.
        """
    },
    "HON": {
        "interviewee": "Darius Adamczyk",
        "title": "Chairman and CEO",
        "dimensions": ["technology_stack", "use_case_portfolio", "ai_governance"],
        "transcript": """
        Honeywell operates across aerospace, building technologies, industrial automation, and safety. AI is central to our transformation into a software-industrial company. Our Forge platform connects industrial assets, applies AI analytics, and delivers operational improvements to customers.

        Aerospace leverages AI for predictive maintenance - analyzing sensor data from aircraft engines and components to predict failures before they occur. This reduces unplanned maintenance by 35% and saves airlines billions. Our quantum computing research explores optimization problems for logistics and manufacturing.

        Building automation uses AI for energy optimization - our systems manage climate control, lighting, and security for 10 million buildings. ML algorithms reduce energy consumption by 20% while improving occupant comfort. Integration of IoT sensors with AI drives our growth in smart buildings.

        Cybersecurity is critical given OT/IT convergence. Our industrial control systems require real-time performance with increasing connectivity. We've established dedicated cybersecurity teams and implement defense-in-depth architecture across all connected products.
        """
    },

    # ========== DEFAULT TEMPLATE ==========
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
    "technology_stack": {
        "title": "Technical Debt in ML Infrastructure",
        "severity": "medium",
        "finding": """
        Analysis of the company's ML infrastructure revealed accumulation of technical debt from rapid AI adoption. Multiple teams built custom ML pipelines independently, leading to fragmentation and operational complexity.

        Current state: 8 different ML platforms across business units, limited standardization of model development and deployment practices. This increases operational costs by estimated 30% and slows time-to-production for new models.

        Management has initiated MLOps standardization program targeting consolidation to 2-3 platforms aligned to use case categories. Timeline: 18-24 months.

        Recommendation: Monitor consolidation progress quarterly. Technical debt typical for fast-growing AI programs but must be addressed to scale efficiently.
        """
    },
    "use_case_portfolio": {
        "title": "Limited Strategic AI Use Cases",
        "severity": "medium",
        "finding": """
        Portfolio analysis shows concentration of AI investments in operational efficiency use cases (75%) with limited deployment in strategic/differentiating applications (25%).

        While operational AI delivers measurable ROI, the company's competitive positioning depends on AI-powered product innovation. Current pipeline shows only 3-4 strategic use cases in development.

        Management acknowledged this gap and indicated strategic shift toward customer-facing AI. New Chief AI Officer hired with mandate to accelerate product innovation. Budget reallocation planned for FY2025.

        Risk: Competitors may establish AI-powered product advantages while company focuses on operational optimization. Recommend tracking strategic use case pipeline development quarterly.
        """
    },
    "leadership": {
        "title": "AI Leadership Capacity Constraints",
        "severity": "medium",
        "finding": """
        Interviews with executives revealed limited AI literacy at senior leadership level outside of technology organization. Only 40% of C-suite has participated in AI training programs.

        This creates bottleneck in AI strategy development and resource allocation. Business unit leaders struggle to identify AI opportunities and evaluate proposals from technology teams.

        Management committed to executive AI education program starting Q1 2025. Board has added technology advisor with AI expertise. These are positive steps but execution will take 12-18 months.

        Recommendation: Include AI literacy metrics in IC monitoring. Leadership capability is often the limiting factor in AI transformation success.
        """
    },
    "culture": {
        "title": "Cultural Resistance to AI-Driven Change",
        "severity": "medium",
        "finding": """
        Employee surveys and interviews indicate cultural resistance to AI adoption in certain business units. Concerns include job displacement, loss of autonomy in decision-making, and skepticism about AI accuracy.

        Current state: 35% of employees express concerns about AI impact on their roles. Change management resources are limited relative to scale of AI transformation planned.

        Management is implementing comprehensive change management program including AI literacy training (10,000+ employees targeted), transparent communication about workforce impacts, and re-skilling initiatives.

        Risk: Cultural resistance can slow AI adoption and reduce value capture. Recommend monitoring employee sentiment and adoption metrics quarterly.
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
    "data_infrastructure": {
        "document": "Data_Infrastructure_Assessment_2024.pdf",
        "summary": """
        Comprehensive assessment of data infrastructure across storage, processing, and governance layers.

        Storage architecture: Multi-tier storage strategy with hot data in cloud object stores (S3/Azure Blob), warm data in columnar databases (Snowflake/BigQuery), and cold data in archival storage. Total data under management: 50-500 petabytes depending on company scale.

        Processing capabilities: Distributed compute using Spark/Databricks for batch analytics, Kafka/Flink for stream processing. Data pipeline orchestration via Airflow with 500-2000 active DAGs. Processing latency: batch (hourly), streaming (sub-second).

        Data quality: Automated data quality framework monitoring 1000+ critical data elements. Quality scores average 92-96% across key datasets. Data lineage tracked for regulatory and audit purposes.

        Cloud migration status: 60-80% of workloads migrated to cloud. Hybrid architecture maintained for latency-sensitive and compliance-restricted workloads. Migration target: 90% by 2026.
        """
    },
    "leadership": {
        "document": "Executive_Team_Profiles_2024.pdf",
        "summary": """
        Detailed profiles of executive leadership team including backgrounds, relevant experience, and AI readiness assessment.

        C-Suite composition: CEO with 15+ years industry experience, CFO with technology company background, CTO/CIO with AI/ML expertise. Average tenure: 6-8 years indicating stability.

        AI literacy assessment: 60% of executives have completed formal AI training. Board includes technology advisor with AI expertise. Quarterly AI strategy sessions conducted at executive level.

        Key hires: Chief AI Officer or equivalent role established in past 2 years, reporting to CEO or CTO. Data science and ML leadership team averaging 10+ years experience in relevant domains.

        Succession planning: Documented for critical AI leadership roles. Talent pipeline identified for key positions. Risk: Heavy dependence on 2-3 key AI leaders without sufficient bench strength.

        Compensation: AI leadership compensation competitive with market (75th-90th percentile) including significant equity component aligned to long-term value creation.
        """
    },
    "talent": {
        "document": "AI_Talent_Strategy_2024.pdf",
        "summary": """
        Organization-wide AI talent strategy covering recruiting, development, and retention.

        Current headcount: 200-1000 data scientists and ML engineers depending on company scale. 80% located in major tech hubs, 20% distributed/remote. Hiring targets: 20-30% annual growth over next 3 years.

        Recruiting strategy: University partnerships (MIT, Stanford, CMU), industry hiring from tech companies, acquisition of AI startups. Time-to-hire averages 60-90 days for specialized AI roles.

        Development programs: Internal AI academy providing training to 5000+ employees annually. Rotation programs for technical talent across business units. Annual training budget: $1000-2000 per employee.

        Retention metrics: AI talent retention 82-88% annually, slightly below industry benchmark of 85-90%. Exit interviews indicate compensation and career growth as primary attrition drivers.

        Compensation: Total compensation at 60-75th percentile of technology companies. Equity component 20-30% of total comp. Special retention packages for critical roles.
        """
    },
    "culture": {
        "document": "AI_Transformation_Change_Management_Plan_2024.pdf",
        "summary": """
        Change management strategy for AI transformation across organization.

        Current state assessment: Employee AI literacy survey shows 40% have basic understanding, 10% are power users. Cultural readiness score: 6.5/10 indicating moderate readiness with pockets of resistance.

        Communication strategy: Quarterly town halls on AI strategy, monthly newsletters highlighting AI success stories, dedicated Slack/Teams channels for AI collaboration. Executive sponsorship from CEO and business unit leaders.

        Training programs: Mandatory AI literacy for all employees (8 hours online), role-specific AI skills training (40-80 hours), certification programs for technical roles. Budget: $5-10M annually.

        Workforce impact: Detailed analysis of role impacts from AI automation. 15-20% of roles expected to change significantly. Re-skilling programs and transition support established. Commitment to redeploy rather than reduce workforce where feasible.

        Success metrics: Employee sentiment surveys (quarterly), AI tool adoption rates, productivity metrics, innovation metrics. Targets established with executive KPIs aligned to cultural transformation.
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
    """Populate analyst notes for a single company with industry-specific content."""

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
        print(f"  ✓ Interview: {interview_data['interviewee']}")
    except Exception as e:
        logger.error("interview_failed", ticker=ticker, error=str(e))

    # 2. Submit DD findings - use dimensions from interview for relevance
    relevant_dimensions = interview_data["dimensions"][:2]  # Take first 2 dimensions
    for dimension in relevant_dimensions:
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
            print(f"  ✓ DD Finding: {dimension}")
        except Exception as e:
            logger.error("dd_finding_failed", ticker=ticker, dimension=dimension, error=str(e))

    # 3. Submit data room summaries - company-specific dimensions
    # Pick relevant data room docs based on company focus
    if ticker in ["JPM", "GS", "BAC"]:  # Financial
        dr_dimensions = ["ai_governance", "data_infrastructure"]
    elif ticker in ["NVDA", "GOOGL", "MSFT", "META"]:  # Tech
        dr_dimensions = ["technology_stack", "use_case_portfolio"]
    elif ticker in ["UNH", "JNJ"]:  # Healthcare
        dr_dimensions = ["ai_governance", "data_infrastructure"]
    elif ticker in ["WMT", "COST"]:  # Retail
        dr_dimensions = ["use_case_portfolio", "culture"]
    elif ticker in ["CAT", "HON"]:  # Industrial
        dr_dimensions = ["technology_stack", "use_case_portfolio"]
    else:
        dr_dimensions = ["technology_stack", "data_infrastructure"]

    for dimension in dr_dimensions:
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
            print(f"  ✓ Data Room: {dimension}")
        except Exception as e:
            logger.error("data_room_failed", ticker=ticker, dimension=dimension, error=str(e))

    # 4. Submit management meeting notes
    meeting_transcript = f"""
    Quarterly business review with executive leadership team for {company_name}.

    Topics covered:
    - AI strategy and roadmap updates for {ticker}
    - Technology infrastructure investments and modernization initiatives
    - Talent acquisition and retention in competitive AI labor market
    - Competitive positioning in AI capabilities relative to industry peers
    - Risk factors and mitigation strategies specific to {company_name}'s business model

    Key takeaways:
    - Management demonstrates strong understanding of AI opportunity and competitive landscape
    - Investment plans align with strategic priorities identified in our due diligence
    - Execution capability supported by track record and organizational structure
    - Risk awareness appropriate for company scale and industry dynamics
    - Clear KPIs established for monitoring AI transformation progress

    Overall assessment: Management team capable of executing on AI transformation roadmap. Recommend investment subject to standard IC approval and negotiation of terms.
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
        print(f"  ✓ Management Meeting")
    except Exception as e:
        logger.error("meeting_failed", ticker=ticker, error=str(e))

    # 5. Submit additional leadership-focused data room doc
    try:
        leadership_dr = DATA_ROOM_TEMPLATES["leadership"]
        dr_id = await collector.submit_data_room_summary(
            company_id=company_id,
            ticker=ticker,
            document_name=leadership_dr["document"],
            summary=leadership_dr["summary"],
            dimension="leadership",
            assessor="bulk_loader",
        )
        notes_created.append(("data_room", dr_id))
        print(f"  ✓ Data Room: leadership")
    except Exception as e:
        logger.error("leadership_dataroom_failed", ticker=ticker, error=str(e))

    print(f"  → Total notes: {len(notes_created)} for {ticker}")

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
    print(f"  2 DD findings (dimension-specific)")
    print(f"  3 Data room summaries (industry-specific)")
    print(f"  1 Management meeting notes")
    print(f"  ---")
    print(f"  7 notes per company × {len(companies)} companies = {len(companies) * 7} expected")
    
    print(f"\nChromaDB location: {CHROMA_PERSIST_DIR}")
    print("\nNext steps:")
    print("  1. Verify: python check_chromadb_summary.py")
    print("  2. Upload: python sync_chromadb.py upload")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(main())