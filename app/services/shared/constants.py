"""
services/shared/constants.py
------------------------------
All enums live in app/models/enums.py.
This file only contains data constants: weights, mappings, rubric keywords.

Used by:
    services/integration/cs2_client.py
    services/integration/cs3_client.py
    services/retrieval/dimension_mapper.py
    services/justification/generator.py
    services/workflows/ic_prep.py
"""

from decimal import Decimal
from typing import Dict, List, Tuple
from app.models.enums import Dimension, ScoreLevel, SignalCategory, SignalSource
from app.models.scoring import DimensionMapping, RubricCriteria 

SECTOR_WEIGHTS: Dict[str, Dict[str, Decimal]] = {
    "technology": {
        "data_infrastructure": Decimal("0.25"),
        "ai_governance":       Decimal("0.15"),
        "technology_stack":    Decimal("0.20"),
        "talent_skills":       Decimal("0.20"),
        "leadership_vision":   Decimal("0.10"),
        "use_case_portfolio":  Decimal("0.05"),
        "culture":      Decimal("0.05"),
    },
    "financial_services": {
        "data_infrastructure": Decimal("0.25"),
        "ai_governance":       Decimal("0.25"),
        "technology_stack":    Decimal("0.15"),
        "talent_skills":       Decimal("0.15"),
        "leadership_vision":   Decimal("0.10"),
        "use_case_portfolio":  Decimal("0.05"),
        "culture":      Decimal("0.05"),
    },
    "healthcare": {
        "data_infrastructure": Decimal("0.25"),
        "ai_governance":       Decimal("0.25"),
        "technology_stack":    Decimal("0.15"),
        "talent_skills":       Decimal("0.15"),
        "leadership_vision":   Decimal("0.10"),
        "use_case_portfolio":  Decimal("0.05"),
        "culture":      Decimal("0.05"),
    },
    "retail": {
        "data_infrastructure": Decimal("0.25"),
        "ai_governance":       Decimal("0.15"),
        "technology_stack":    Decimal("0.15"),
        "talent_skills":       Decimal("0.15"),
        "leadership_vision":   Decimal("0.10"),
        "use_case_portfolio":  Decimal("0.15"),
        "culture":      Decimal("0.05"),
    },
    "manufacturing": {
        "data_infrastructure": Decimal("0.25"),
        "ai_governance":       Decimal("0.20"),
        "technology_stack":    Decimal("0.15"),
        "talent_skills":       Decimal("0.15"),
        "leadership_vision":   Decimal("0.10"),
        "use_case_portfolio":  Decimal("0.10"),
        "culture":      Decimal("0.05"),
    },
    "business_services": {
        "data_infrastructure": Decimal("0.25"),
        "ai_governance":       Decimal("0.20"),
        "technology_stack":    Decimal("0.15"),
        "talent_skills":       Decimal("0.15"),
        "leadership_vision":   Decimal("0.10"),
        "use_case_portfolio":  Decimal("0.10"),
        "culture":      Decimal("0.05"),
    },
}

# Sector name aliases — mirrors VRCalculator._get_sector_weights() mapping
SECTOR_ALIASES: Dict[str, str] = {
    "financial":           "financial_services",
    "financials":          "financial_services",
    "industrials":         "manufacturing",
    "healthcare services": "healthcare",
    "services":            "business_services",
    "business services":   "business_services",
    "consumer":            "retail",
    "tech":                "technology",
}

DEFAULT_WEIGHTS: Dict[str, Decimal] = {
    "data_infrastructure": Decimal("0.25"),
    "ai_governance":       Decimal("0.20"),
    "technology_stack":    Decimal("0.15"),
    "talent_skills":       Decimal("0.15"),
    "leadership_vision":   Decimal("0.10"),
    "use_case_portfolio":  Decimal("0.10"),
    "culture":      Decimal("0.05"),
}


def get_sector_weights(sector: str) -> Dict[str, Decimal]:
    """Resolve sector name (with aliases) to dimension weights."""
    key = SECTOR_ALIASES.get(sector.lower().strip(), sector.lower().strip())
    return SECTOR_WEIGHTS.get(key, DEFAULT_WEIGHTS)


HR_BASE_BY_SECTOR: Dict[str, float] = {
    "technology":            75.0,
    "financial_services":    65.0,
    "financial":             65.0,
    "healthcare":            55.0,
    "retail":                50.0,
    "business_services":     48.0,
    "professional_services": 48.0,
    "manufacturing":         45.0,
    "energy":                40.0,
}


SIGNAL_MAPPINGS: Dict[SignalCategory, DimensionMapping] = {

    SignalCategory.SEC_ITEM_1: DimensionMapping(
        source=SignalCategory.SEC_ITEM_1,
        primary_dimension=Dimension.USE_CASE_PORTFOLIO,  
        primary_weight=Decimal("0.70"),
        secondary_mappings={
            Dimension.TECHNOLOGY_STACK: Decimal("0.30"),
        },
        reliability=Decimal("0.90"),
    ),
    SignalCategory.SEC_ITEM_1A: DimensionMapping(
        source=SignalCategory.SEC_ITEM_1A,
        primary_dimension=Dimension.AI_GOVERNANCE,  
        primary_weight=Decimal("0.80"),
        secondary_mappings={
            Dimension.DATA_INFRASTRUCTURE: Decimal("0.20"),
        },
        reliability=Decimal("0.90"),
    ),
    SignalCategory.SEC_ITEM_7: DimensionMapping(
        source=SignalCategory.SEC_ITEM_7,
        primary_dimension=Dimension.LEADERSHIP,  
        primary_weight=Decimal("0.50"),
        secondary_mappings={
            Dimension.USE_CASE_PORTFOLIO: Decimal("0.30"),
            Dimension.DATA_INFRASTRUCTURE: Decimal("0.20"),
        },
        reliability=Decimal("0.85"),
    ),
    SignalCategory.GLASSDOOR_REVIEWS: DimensionMapping(
        source=SignalCategory.GLASSDOOR_REVIEWS,
        primary_dimension=Dimension.CULTURE,  
        primary_weight=Decimal("0.80"),
        secondary_mappings={
            Dimension.TALENT: Decimal("0.10"),
            Dimension.LEADERSHIP: Decimal("0.10"),
        },
        reliability=Decimal("0.70"),
    ),
    SignalCategory.BOARD_COMPOSITION: DimensionMapping(
        source=SignalCategory.BOARD_COMPOSITION,
        primary_dimension=Dimension.AI_GOVERNANCE,
        primary_weight=Decimal("0.70"),
        secondary_mappings={
            Dimension.LEADERSHIP: Decimal("0.30"),
        },
        reliability=Decimal("0.85"),
    ),
    SignalCategory.AI_GOVERNANCE: DimensionMapping(
        source=SignalCategory.AI_GOVERNANCE,
        primary_dimension=Dimension.AI_GOVERNANCE,
        primary_weight=Decimal("0.70"),
        secondary_mappings={
            Dimension.LEADERSHIP: Decimal("0.20"),
            Dimension.CULTURE: Decimal("0.10"),
        },
        reliability=Decimal("0.85"),
    ),
    SignalCategory.USE_CASE_PORTFOLIO: DimensionMapping(
        source=SignalCategory.USE_CASE_PORTFOLIO,
        primary_dimension=Dimension.USE_CASE_PORTFOLIO,
        primary_weight=Decimal("0.70"),
        secondary_mappings={
            Dimension.TECHNOLOGY_STACK: Decimal("0.20"),
            Dimension.DATA_INFRASTRUCTURE: Decimal("0.10"),
        },
        reliability=Decimal("0.85"),
    ),

    # CS4 - Added missing category mappings
    SignalCategory.TECHNOLOGY_HIRING: DimensionMapping(
        source=SignalCategory.TECHNOLOGY_HIRING,
        primary_dimension=Dimension.TALENT,
        primary_weight=Decimal("0.80"),
        secondary_mappings={
            Dimension.CULTURE: Decimal("0.20"),
        },
        reliability=Decimal("0.85"),
    ),
    SignalCategory.INNOVATION_ACTIVITY: DimensionMapping(
        source=SignalCategory.INNOVATION_ACTIVITY,
        primary_dimension=Dimension.USE_CASE_PORTFOLIO,
        primary_weight=Decimal("0.50"),
        secondary_mappings={
            Dimension.TECHNOLOGY_STACK: Decimal("0.30"),
            Dimension.DATA_INFRASTRUCTURE: Decimal("0.20"),
        },
        reliability=Decimal("0.85"),
    ),
    SignalCategory.LEADERSHIP_SIGNALS: DimensionMapping(
        source=SignalCategory.LEADERSHIP_SIGNALS,
        primary_dimension=Dimension.LEADERSHIP,
        primary_weight=Decimal("0.90"),
        secondary_mappings={
            Dimension.CULTURE: Decimal("0.10"),
        },
        reliability=Decimal("0.90"),
    ),
    SignalCategory.CULTURE: DimensionMapping(
        source=SignalCategory.CULTURE,
        primary_dimension=Dimension.CULTURE,
        primary_weight=Decimal("0.90"),
        secondary_mappings={
            Dimension.TALENT: Decimal("0.10"),
        },
        reliability=Decimal("0.85"),
    ),
    SignalCategory.DIGITAL_PRESENCE: DimensionMapping(
        source=SignalCategory.DIGITAL_PRESENCE,
        primary_dimension=Dimension.TECHNOLOGY_STACK,
        primary_weight=Decimal("0.60"),
        secondary_mappings={
            Dimension.USE_CASE_PORTFOLIO: Decimal("0.40"),
        },
        reliability=Decimal("0.80"),
    ),
}

# Source string → SignalSource enum — used by CS4 when parsing CS2 evidence metadata
SOURCE_TO_SIGNAL: Dict[str, SignalSource] = {
    "sec_item_1_business":      SignalSource.SEC_ITEM_1_BUSINESS,
    "sec_item_1a_risk_factors": SignalSource.SEC_ITEM_1A_RISK,
    "sec_item_7_mda":           SignalSource.SEC_ITEM_7_MDA,
    "linkedin":                 SignalSource.LINKEDIN,
    "indeed":                   SignalSource.INDEED,
    "LinkedIn_Indeed":          SignalSource.MULTIPLE,
    "google_patents":           SignalSource.GOOGLE_PATENTS,
    "tech_stack_scrape":        SignalSource.TECH_STACK_SCRAPE,
    "glassdoor":                SignalSource.GLASSDOOR,
    "glassdoor_reviews":        SignalSource.GLASSDOOR_REVIEWS,
    "board_composition":        SignalSource.BOARD_COMPOSITION,
    "company_website":          SignalSource.COMPANY_WEBSITE,
}


RUBRIC_KEYWORDS: Dict[str, Dict[int, List[str]]] = {
    "data_infrastructure": {
        5: [
            "snowflake", "databricks", "lakehouse", "real-time",
            "api-first", "modern cloud", "data mesh", "streaming",
            "event-driven", "microservices", "data platform",
            "cloud-native", "serverless"
        ],
        4: [
            "azure", "aws", "gcp", "warehouse", "etl",
            "batch pipelines", "hybrid cloud", "data catalog",
            "cloud data", "data lake", "redshift", "bigquery",
            "s3", "azure data lake", "mlops", "airflow",
            "kafka", "postgresql", "mongodb", "nosql"
        ],
        3: [
            "migration", "hybrid", "modernizing", "cloud adoption",
            "roadmap", "transitioning", "upgrading", "pilot",
            "cloud strategy", "apache spark", "spark", "hadoop",
            "data processing", "docker", "kubernetes",
            "sql", "cloud", "vertex ai"
        ],
        2: [
            "legacy", "silos", "on-premise", "siloed",
            "traditional infrastructure", "limited integration",
            "on-prem", "fragmented"
        ],
        1: [
            "mainframe", "spreadsheets", "manual", "no infrastructure",
            "fragmented", "outdated systems", "no platform",
            "paper-based", "unstructured", "excel-based", "manual processes"
        ],
    },
    "ai_governance": {
        5: [
            "caio", "cdo", "board committee", "model risk",
            "chief ai officer", "chief data officer",
            "ai governance framework", "board ai committee",
            "comprehensive framework", "model risk management",
            "ai ethics board", "responsible ai",
            "technology committee", "ai expertise"
        ],
        4: [
            "vp data", "ai policy", "risk framework",
            "documented policies", "risk assessment",
            "vp ai", "ai governance", "model governance",
            "data governance", "compliance framework",
            "board governance", "tech committee", "chief data"
        ],
        3: [
            "director", "guidelines", "it governance",
            "basic policies", "director level ownership",
            "policy exists", "it-led governance",
            "governance", "committee"
        ],
        2: ["informal", "no policy", "ad-hoc", "informal governance", "ad-hoc oversight", "no documented"],
        1: ["none", "no oversight", "unmanaged", "no governance", "no ai oversight", "unmanaged risk"],
    },
    "technology_stack": {
        5: [
            "sagemaker", "mlops", "feature store",
            "vertex ai", "model registry", "automated pipelines",
            "kubeflow", "mlflow", "full mlops platform",
            "ci/cd ml", "model monitoring", "ml platform"
        ],
        4: [
            "mlflow", "kubeflow", "databricks ml",
            "experiment tracking", "partial automation",
            "model tracking", "azure ml", "ml platform adopted",
            "wandb", "weights and biases"
        ],
        3: [
            "jupyter", "notebooks", "manual deploy",
            "basic ml tools", "python", "scikit-learn",
            "tensorflow", "pytorch", "notebook-based",
            "machine learning", "deep learning"
        ],
        2: ["excel", "tableau only", "no ml", "spreadsheet analytics", "basic bi", "no ml tooling", "manual analysis"],
        1: ["manual", "no tools", "no analytics", "no capability", "manual reporting"],
    },
    "talent": {
        # Note: stored as 'talent_skills' in rubric_scorer.py but normalised to 'talent' here
        5: [
            "ml platform", "ai research", "large team",
            ">20 specialists", "ai leadership", "principal ml",
            "staff ml", "research capability", "ml platform team",
            "internal research", "principal engineer", "staff engineer",
            "low turnover", "ml research",
            "pytorch", "tensorflow", "computer vision", "nlp",
            "langchain", "rag", "transformers", "openai"
        ],
        4: [
            "data science team", "ml engineers", "10-20 professionals",
            "active hiring", "retention programs", "established team",
            "senior ml", "lead data scientist", "growing team",
            "hiring pipeline", "senior data scientist",
            "python", "mlops", "kubernetes", "docker",
            "spark", "gcp", "vertex ai", "natural language processing"
        ],
        3: [
            "data scientist", "growing team", "small team",
            "3-10 data scientists", "building capability",
            "some turnover", "developing team", "ml engineer",
            "sql", "aws", "azure", "cloud", "airflow", "scala"
        ],
        2: ["junior", "contractor", "turnover", "1-2 data scientists", "high turnover", "limited depth", "contract workers"],
        1: ["no data scientist", "vendor only", "outsourced", "no ai talent", "consultants only"],
    },
    "leadership": {
        # Stored as 'leadership_vision' in rubric_scorer.py
        5: [
            "ceo ai", "board committee", "ai strategy",
            "ceo publicly champions", "board ai committee",
            "multi-year ai strategic plan", "chief executive ai",
            "ceo commitment", "board oversight", "strategic plan",
            "board ai expertise", "chief of operations"
        ],
        4: [
            "cto ai", "strategic priority", "c-suite sponsor",
            "cdo", "chief technology officer", "chief information officer",
            "ai in strategy documents", "executive engagement",
            "cio", "technology strategy",
            "executive vice president", "chief", "president and ceo"
        ],
        3: [
            "vp sponsor", "department initiative", "vp-level sponsorship",
            "departmental ai initiatives", "vice president",
            "vp data", "vp technology",
            "corporate vice president", "president", "innovation"
        ],
        2: ["it led", "limited awareness", "limited executive awareness", "it-driven initiatives", "technology department only"],
        1: ["no sponsor", "not discussed", "no executive sponsorship", "ai not discussed", "no leadership", "no commitment"],
    },
    "use_case_portfolio": {
        5: [
            "production ai", "3x roi", "ai product",
            "5+ use cases", "revenue-generating",
            "documented roi", "production deployments",
            "ai products", "measurable roi", "deployed models"
        ],
        4: [
            "production", "measured roi", "scaling",
            "2-4 use cases", "positive roi", "scaling plans",
            "in production", "deployed models", "use cases",
            "ai-enabled", "automation", "predictive", "use case"
        ],
        3: [
            "pilot", "early production", "1-2 pilots",
            "early roi", "pilot to production",
            "roi tracking underway", "use case",
            "automated", "intelligent", "smart", "analytics", "machine learning"
        ],
        2: ["poc", "proof of concept", "no production", "pocs only", "experiments", "prototype"],
        1: ["exploring", "no use cases", "exploration phase", "no ai projects", "planning only"],
    },
    "culture": {
        5: [
            "innovative", "data-driven", "fail-fast",
            "innovation celebrated", "experimentation culture",
            "rewarded", "embedded decisions", "data culture",
            "agile", "iterative", "cutting-edge"
        ],
        4: [
            "experimental", "learning culture", "encouraged",
            "experimentation encouraged", "data literacy",
            "growing culture", "open to innovation",
            "innovation", "product", "global", "data science"
        ],
        3: [
            "open to change", "some resistance",
            "mixed adoption", "middle management resistance",
            "gradual change", "executive", "senior"
        ],
        2: ["bureaucratic", "resistant", "slow", "change resistant", "hierarchical", "intuition over data", "traditional"],
        1: ["hostile", "siloed", "no data culture", "hostile to change", "rigid organization", "no innovation"],
    },
}