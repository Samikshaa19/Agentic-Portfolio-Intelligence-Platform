
# from typing import List
# from uuid import UUID
# from datetime import datetime, timezone

# import structlog
# from app.pipelines.collectors.hardcoded_collector import get_hardcoded_executives
# from app.models.signal import ExternalSignal, SignalCategory, SignalSource
# from app.models.leadership import LeadershipEvidence, ExecutiveProfile

# logger = structlog.get_logger(__name__)


# class LeadershipSignalCollector:
#     """Collect leadership signals from company websites."""
    
#     def __init__(self):
#         from app.pipelines.collectors.website_collector import CompanyWebsiteCollector
#         from app.pipelines.collectors.news_collector import NewsAPICollector
        
#         self.website_collector = CompanyWebsiteCollector()
#         self.news_collector = NewsAPICollector()
#         self.logger = logger.bind(collector="leadership_orchestrator")
    
#     async def analyze_company_leadership(
#         self,
#         company_id: UUID,
#         ticker: str,
#         company_name: str
#     ) -> ExternalSignal:
        
        
#         self.logger.info("Starting analysis", ticker=ticker, company=company_name)
        
#         # Try website scraping
#         all_executives = await self.website_collector.collect_leadership_data(
#             company_name, ticker
#         )

#         #  If website scraping fails → use hardcoded executives
#         if not all_executives:
#             self.logger.warning(
#                 "No executives scraped from website trying hardcoded executives",
#                 ticker=ticker
#             )
#             all_executives = get_hardcoded_executives(ticker)

#         # If STILL empty → final synthetic fallback
#         if not all_executives:
#             self.logger.warning(
#                 "No hardcoded executives found using synthetic fallback",
#                 ticker=ticker
#             )
#             all_executives = [
#                 ExecutiveProfile(
#                     name="Unknown Executive Team",
#                     title="Senior Executive Leadership",
#                     role_weight=0.75,
#                     indicators=[],
#                     sources=["Company Website (Generic Fallback)"]
#                 )
#             ]
#             all_executives[0].calculate_max_score()

#         # Classify executives
#         ai_executives = [e for e in all_executives if 'AI-Relevant' in ' '.join(e.sources)]
#         generic_executives = [e for e in all_executives if 'Generic' in ' '.join(e.sources)]

#         self.logger.info(
#             "Executive classification",
#             total=len(all_executives),
#             ai_relevant=len(ai_executives),
#             generic=len(generic_executives)
#         )

#         # Scoring tier logic
#         if ai_executives:
#     #  Use BOTH AI + Generic executives
#             executives_to_score = ai_executives+generic_executives
#             penalty_multiplier = 1.0
#             tier = "AI Leadership Present"
#             self.logger.info(
#                 "Using Tier 1: AI leadership found",
#                 ai=len(ai_executives),
#                 generic=len(generic_executives)
#             )
#         else:
#             executives_to_score = generic_executives if generic_executives else all_executives
#             penalty_multiplier = 0.5
#             tier = "No AI Leadership (Penalty Applied)"
#             self.logger.warning("Using Tier 2: No AI leadership, applying 50% penalty")

#         # Score calculation
#         evidence = LeadershipEvidence(
#             ticker=ticker,
#             company_name=company_name,
#             research_date=datetime.now(timezone.utc),
#             executives=executives_to_score,
#             sources_used=['website'],
#             total_sources=1
#         )

#         raw_score = evidence.calculate_leadership_score()
#         leadership_score = raw_score * penalty_multiplier

#         self.logger.info(
#             "Score calculated",
#             raw=raw_score,
#             penalty=penalty_multiplier,
#             final=leadership_score,
#             tier=tier
#         )

#         confidence = min(0.5 + (len(all_executives) / 20), 0.95)

#         signal = ExternalSignal(
#             company_id=company_id,
#             category=SignalCategory.LEADERSHIP_SIGNALS,
#             source=SignalSource.COMPANY_WEBSITE,
#             signal_date=datetime.now(timezone.utc),
#             raw_value=f"{len(all_executives)} executives analyzed",
#             normalized_score=round(leadership_score, 1),
#             confidence=confidence,
#             metadata={
#                 'executives_analyzed': len(all_executives),
#                 'sources_used': ['website'],
#                 'website_score': round(leadership_score, 1),
#                 'news_bonus': 0.0,
#                 'ai_executives': len(ai_executives),
#                 'generic_executives': len(generic_executives),
#                 'tier': tier,
#                 'penalty_multiplier': penalty_multiplier,
#                 'raw_score': raw_score,
#                 'executive_details': [
#                     {
#                         'name': e.name,
#                         'title': e.title,
#                         'role_weight': e.role_weight,
#                         'ai_score': e.max_indicator_score,
#                         'is_ai_relevant': 'AI-Relevant' in ' '.join(e.sources),
#                         'indicators': [
#                             {
#                                 'type': ind.type.value,
#                                 'score': ind.score,
#                                 'evidence': ind.evidence[:100]
#                             }
#                             for ind in e.indicators
#                         ]
#                     }
#                     for e in sorted(
#                         executives_to_score,
#                         key=lambda x: x.role_weight,
#                         reverse=True
#                     )
#                 ]
#             }
#         )

#         self.logger.info(
#             "Analysis complete",
#             ticker=ticker,
#             score=leadership_score,
#             executives=len(executives_to_score)
#         )

#         return signal
    
#     async def close(self):
#         await self.website_collector.close()
#         await self.news_collector.close()

"""
Leadership Signal Collector with LLM Integration.

CHANGES FROM ORIGINAL:
- Added LLM extraction when company has leadership_url in database
- Falls back to existing logic (website scraper → hardcoded) if no URL
- Completely backwards compatible - existing companies work exactly as before
- New companies with URL automatically use LLM extraction

Flow:
1. Check if company has leadership_url in database
2. If YES → Use LLM extraction from that URL
3. If NO or LLM fails → Use existing logic (website scraper → hardcoded → synthetic)
"""

from typing import List, Optional
from uuid import UUID
from datetime import datetime, timezone

import structlog
from app.pipelines.collectors.hardcoded_collector import get_hardcoded_executives
from app.pipelines.collectors.llm_leadership_extractor import LLMLeadershipExtractor
from app.models.signal import ExternalSignal, SignalCategory, SignalSource
from app.models.leadership import LeadershipEvidence, ExecutiveProfile

logger = structlog.get_logger(__name__)


class LeadershipSignalCollector:
    """Collect leadership signals from company websites using LLM or traditional scraping."""
    
    def __init__(self):
        from app.pipelines.collectors.website_collector import CompanyWebsiteCollector
        from app.pipelines.collectors.news_collector import NewsAPICollector
        
        self.website_collector = CompanyWebsiteCollector()
        self.news_collector = NewsAPICollector()
        self.llm_extractor = LLMLeadershipExtractor()  # NEW: LLM extractor
        self.logger = logger.bind(collector="leadership_orchestrator")
    
    async def analyze_company_leadership(
        self,
        company_id: UUID,
        ticker: str,
        company_name: str,
        leadership_url: Optional[str] = None  # NEW: Optional URL parameter
    ) -> ExternalSignal:
        """
        Analyze company leadership and generate signal.
        
        Args:
            company_id: Company UUID
            ticker: Company ticker
            company_name: Company name
            leadership_url: Optional leadership page URL for LLM extraction
            
        Returns:
            ExternalSignal with leadership score
        """
        
        self.logger.info(
            "Starting analysis",
            ticker=ticker,
            company=company_name,
            has_url=leadership_url is not None
        )
        
        all_executives: List[ExecutiveProfile] = []
        extraction_method = "unknown"
        
        # NEW: Try LLM extraction if URL provided
        if leadership_url and leadership_url.strip():
            self.logger.info("Attempting LLM extraction", url=leadership_url, ticker=ticker)
            try:
                all_executives = await self.llm_extractor.extract_from_url(
                    leadership_url,
                    company_name,
                    ticker
                )
                if all_executives:
                    extraction_method = "llm"
                    self.logger.info(
                        "LLM extraction successful",
                        ticker=ticker,
                        count=len(all_executives)
                    )
                else:
                    self.logger.warning("LLM extraction returned no data", ticker=ticker)
            except Exception as e:
                self.logger.error(
                    "LLM extraction failed, falling back to traditional methods",
                    ticker=ticker,
                    error=str(e)
                )
        
        # EXISTING: Fallback to website scraping if LLM didn't work
        if not all_executives:
            self.logger.info("Trying website scraping", ticker=ticker)
            all_executives = await self.website_collector.collect_leadership_data(
                company_name, ticker
            )
            if all_executives:
                extraction_method = "website_scraper"

        # EXISTING: If website scraping fails → use hardcoded executives
        if not all_executives:
            self.logger.warning(
                "No executives scraped from website, trying hardcoded executives",
                ticker=ticker
            )
            all_executives = get_hardcoded_executives(ticker)
            if all_executives:
                extraction_method = "hardcoded"

        # EXISTING: If STILL empty → final synthetic fallback
        if not all_executives:
            self.logger.warning(
                "No hardcoded executives found, using synthetic fallback",
                ticker=ticker
            )
            all_executives = [
                ExecutiveProfile(
                    name="Unknown Executive Team",
                    title="Senior Executive Leadership",
                    role_weight=0.75,
                    indicators=[],
                    sources=["Company Website (Generic Fallback)"]
                )
            ]
            all_executives[0].calculate_max_score()
            extraction_method = "synthetic"

        # EXISTING: Classify executives (unchanged)
        ai_executives = [e for e in all_executives if 'AI-Relevant' in ' '.join(e.sources)]
        generic_executives = [e for e in all_executives if 'Generic' in ' '.join(e.sources)]

        self.logger.info(
            "Executive classification",
            total=len(all_executives),
            ai_relevant=len(ai_executives),
            generic=len(generic_executives),
            method=extraction_method
        )

        # EXISTING: Scoring tier logic (unchanged)
        if ai_executives:
            # Use BOTH AI + Generic executives
            executives_to_score = ai_executives + generic_executives
            penalty_multiplier = 1.0
            tier = "AI Leadership Present"
            self.logger.info(
                "Using Tier 1: AI leadership found",
                ai=len(ai_executives),
                generic=len(generic_executives)
            )
        else:
            executives_to_score = generic_executives if generic_executives else all_executives
            penalty_multiplier = 0.5
            tier = "No AI Leadership (Penalty Applied)"
            self.logger.warning("Using Tier 2: No AI leadership, applying 50% penalty")

        # EXISTING: Score calculation (unchanged)
        evidence = LeadershipEvidence(
            ticker=ticker,
            company_name=company_name,
            research_date=datetime.now(timezone.utc),
            executives=executives_to_score,
            sources_used=['website'],
            total_sources=1
        )

        raw_score = evidence.calculate_leadership_score()
        leadership_score = raw_score * penalty_multiplier

        self.logger.info(
            "Score calculated",
            raw=raw_score,
            penalty=penalty_multiplier,
            final=leadership_score,
            tier=tier,
            method=extraction_method
        )

        confidence = min(0.5 + (len(all_executives) / 20), 0.95)

        # EXISTING: Create signal (with NEW metadata field)
        signal = ExternalSignal(
            company_id=company_id,
            category=SignalCategory.LEADERSHIP_SIGNALS,
            source=SignalSource.COMPANY_WEBSITE,
            signal_date=datetime.now(timezone.utc),
            raw_value=f"{len(all_executives)} executives analyzed",
            normalized_score=round(leadership_score, 1),
            confidence=confidence,
            metadata={
                'executives_analyzed': len(all_executives),
                'sources_used': ['website'],
                'website_score': round(leadership_score, 1),
                'news_bonus': 0.0,
                'ai_executives': len(ai_executives),
                'generic_executives': len(generic_executives),
                'tier': tier,
                'penalty_multiplier': penalty_multiplier,
                'raw_score': raw_score,
                'extraction_method': extraction_method,  # NEW: Track how data was obtained
                'leadership_url': leadership_url,  # NEW: Track source URL
                'executive_details': [
                    {
                        'name': e.name,
                        'title': e.title,
                        'role_weight': e.role_weight,
                        'ai_score': e.max_indicator_score,
                        'is_ai_relevant': 'AI-Relevant' in ' '.join(e.sources),
                        'indicators': [
                            {
                                'type': ind.type.value,
                                'score': ind.score,
                                'evidence': ind.evidence[:100]
                            }
                            for ind in e.indicators
                        ]
                    }
                    for e in sorted(
                        executives_to_score,
                        key=lambda x: x.role_weight,
                        reverse=True
                    )
                ]
            }
        )

        self.logger.info(
            "Analysis complete",
            ticker=ticker,
            score=leadership_score,
            executives=len(executives_to_score),
            method=extraction_method
        )

        return signal
    
    async def close(self):
        """Close all collectors."""
        await self.website_collector.close()
        await self.news_collector.close()
        await self.llm_extractor.close()
