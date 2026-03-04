from enum import Enum
from typing import Tuple

class AssessmentType(str, Enum):
    SCREENING = "screening"
    DUE_DILIGENCE = "due_diligence"
    QUARTERLY = "quarterly"
    EXIT_PREP = "exit_prep"

class AssessmentStatus(str, Enum):
    DRAFT = "draft"
    IN_PROGRESS = "in_progress"
    SUBMITTED = "submitted"
    APPROVED = "approved"
    SUPERSEDED = "superseded"

class Dimension(str, Enum):
    DATA_INFRASTRUCTURE = "data_infrastructure"
    AI_GOVERNANCE = "ai_governance"
    TECHNOLOGY_STACK = "technology_stack"
    TALENT = "talent"
    LEADERSHIP = "leadership"
    USE_CASE_PORTFOLIO = "use_case_portfolio"
    CULTURE = "culture"

class Sector(str, Enum):
    HEALTHCARE = "Healthcare"
    FINANCIAL = "Financial"
    TECHNOLOGY = "Technology"
    ENERGY = "Energy"
    RETAIL = "Retail"
    PROFESSIONAL_SERVICES = "Professional Services"
    MANUFACTURING = "Manufacturing"
    INDUSTRIALS = "Industrials"
    SERVICES = "Services"

class DocumentStatus(str, Enum):
    PENDING = "pending"
    DOWNLOADED = "downloaded"
    PARSED = "parsed"
    CHUNKED = "chunked"
    INDEXED = "indexed"
    FAILED = "failed"

class SignalCategory(str, Enum):
    TECHNOLOGY_HIRING = "technology_hiring"
    INNOVATION_ACTIVITY = "innovation_activity"
    DIGITAL_PRESENCE = "digital_presence"
    LEADERSHIP_SIGNALS = "leadership_signals"
    AI_GOVERNANCE = "ai_governance"
    USE_CASE_PORTFOLIO = "use_case_portfolio"
    CULTURE = "culture"
    SEC_ITEM_1 = "sec_item_1_business"
    SEC_ITEM_1A = "sec_item_1a_risk_factors"
    SEC_ITEM_7 = "sec_item_7_mda"
    GLASSDOOR_REVIEWS = "glassdoor_reviews"
    BOARD_COMPOSITION = "board_composition"

class SignalSource(str, Enum):
    LINKEDIN = "linkedin"
    INDEED = "indeed"
    GLASSDOOR = "glassdoor"
    COMPANY_WEBSITE = "company_website"
    MULTIPLE = "LinkedIn_Indeed"
    TECH_STACK_SCRAPE="tech_stack_scrape"
    GOOGLE_PATENTS = "google_patents"
    SEC_ITEM_1_BUSINESS = "sec_item_1_business"
    SEC_ITEM_1A_RISK = "sec_item_1a_risk_factors"
    SEC_ITEM_7_MDA = "sec_item_7_mda"
    BOARD_COMPOSITION = "board_composition" 
    GLASSDOOR_REVIEWS = "glassdoor_reviews"

# Five scoring levels used by the CS3 rubric scorer and CS4 justification engine.
class ScoreLevel(int, Enum):

    LEVEL_5 = 5   # 80–100: Excellent
    LEVEL_4 = 4   # 60–79:  Good
    LEVEL_3 = 3   # 40–59:  Adequate
    LEVEL_2 = 2   # 20–39:  Developing
    LEVEL_1 = 1   # 0–19:   Nascent

    @property
    def name_label(self) -> str:
        return {5: "Excellent", 4: "Good", 3: "Adequate", 2: "Developing", 1: "Nascent"}[self.value]

    @property
    def score_range(self) -> Tuple[int, int]:
        return {5: (80, 100), 4: (60, 79), 3: (40, 59), 2: (20, 39), 1: (0, 19)}[self.value]

    @classmethod
    def from_score(cls, score: float) -> "ScoreLevel":
        if score >= 80: return cls.LEVEL_5
        elif score >= 60: return cls.LEVEL_4
        elif score >= 40: return cls.LEVEL_3
        elif score >= 20: return cls.LEVEL_2
        else: return cls.LEVEL_1