"""
LLM Leadership Extractor - Uses Claude API to extract executive data from any URL.

This module fetches content from a leadership URL and uses Claude to parse it into
structured ExecutiveProfile objects, regardless of the HTML structure.

Key Features:
- Works with any website structure (no CSS selectors needed)
- Extracts executives + titles from unstructured content
- Identifies AI-relevant roles automatically
- Returns same ExecutiveProfile format as existing collectors

FIXES APPLIED:
- Added _extract_text_from_html method
- Added robust JSON parsing with regex fallback
- Improved error handling for malformed LLM responses
- Better User-Agent headers to avoid bot detection
"""

from typing import List, Optional
import httpx
import anthropic
import structlog
from bs4 import BeautifulSoup

from app.models.leadership import ExecutiveProfile, AIIndicator, AIIndicatorType
from app.config import get_settings

logger = structlog.get_logger(__name__)


class LLMLeadershipExtractor:
    """Extract executive leadership data using Claude LLM."""
    
    # AI-related keywords for detection
    AI_KEYWORDS = [
        "artificial intelligence", "AI", "machine learning", "ML",
        "data science", "deep learning", "neural network",
        "computer vision", "natural language", "NLP",
        "generative AI", "large language model", "LLM"
    ]
    
    def __init__(self, anthropic_api_key: Optional[str] = None):
        """
        Initialize the LLM extractor.
        
        Args:
            anthropic_api_key: Optional API key. If not provided, uses env var.
        """
        settings = get_settings()
        self.api_key = anthropic_api_key or settings.ANTHROPIC_API_KEY
        self.client = anthropic.Anthropic(api_key=self.api_key)
        self.http_client = httpx.AsyncClient(timeout=30.0)
        self.logger = logger.bind(extractor="llm_leadership")
    
    async def extract_from_url(
        self,
        url: str,
        company_name: str,
        ticker: str
    ) -> List[ExecutiveProfile]:
        """
        Extract executive data from a URL using Claude LLM.
        
        Args:
            url: Leadership page URL
            company_name: Company name for context
            ticker: Company ticker for logging
            
        Returns:
            List of ExecutiveProfile objects
        """
        self.logger.info("Starting LLM extraction", url=url, ticker=ticker)
        
        # Step 1: Fetch page content
        try:
            content = await self._fetch_page_content(url)
            if not content:
                self.logger.error("Failed to fetch content", url=url)
                return []
        except Exception as e:
            self.logger.error("Error fetching content", url=url, error=str(e))
            return []
        
        # Step 2: Extract text from HTML
        text_content = self._extract_text_from_html(content)
        
        if not text_content or len(text_content.strip()) < 100:
            self.logger.warning("Insufficient content", url=url, length=len(text_content))
            return []
        
        # Step 3: Use Claude to extract executives
        try:
            executives_data = await self._extract_with_llm(
                text_content,
                company_name,
                ticker
            )
            
            if not executives_data:
                self.logger.warning("LLM returned no executives", ticker=ticker)
                return []
            
        except Exception as e:
            self.logger.error("LLM extraction failed", ticker=ticker, error=str(e))
            return []
        
        # Step 4: Convert to ExecutiveProfile objects
        executives = self._convert_to_profiles(executives_data, url)
        
        self.logger.info(
            "LLM extraction complete",
            ticker=ticker,
            count=len(executives),
            ai_relevant=sum(1 for e in executives if self._is_ai_relevant_profile(e))
        )
        
        return executives
    
    async def _fetch_page_content(self, url: str) -> str:
        """Fetch HTML content from URL with improved headers."""
        try:
            response = await self.http_client.get(
                url,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "en-US,en;q=0.9",
                    "Accept-Encoding": "gzip, deflate, br",
                    "DNT": "1",
                    "Connection": "keep-alive",
                    "Upgrade-Insecure-Requests": "1"
                },
                follow_redirects=True
            )
            response.raise_for_status()
            return response.text
        except httpx.HTTPError as e:
            self.logger.error("HTTP error", url=url, error=str(e))
            return ""
    
    def _extract_text_from_html(self, html: str) -> str:
        """Extract clean text from HTML using BeautifulSoup."""
        soup = BeautifulSoup(html, 'html.parser')
        
        # Remove script and style elements
        for script in soup(["script", "style", "nav", "footer", "header"]):
            script.decompose()
        
        # Get text
        text = soup.get_text(separator='\n', strip=True)
        
        # Clean up whitespace
        lines = (line.strip() for line in text.splitlines())
        chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
        text = '\n'.join(chunk for chunk in chunks if chunk)
        
        # Limit to reasonable size (Claude has token limits)
        max_chars = 50000  # ~12k tokens
        if len(text) > max_chars:
            text = text[:max_chars] + "\n... [content truncated]"
        
        return text
    
    async def _extract_with_llm(
        self,
        content: str,
        company_name: str,
        ticker: str
    ) -> List[dict]:
        """
        Use Claude to extract structured executive data from text content.
        
        Returns a list of dicts with: name, title, ai_relevant, ai_mentions
        """
        prompt = f"""You are analyzing a company's leadership page to extract executive information.

Company: {company_name} ({ticker})

Content from their leadership page:
---
{content}
---

Your task:
1. Extract ALL executives/leaders mentioned with their titles
2. For each executive, determine if their role is AI-relevant based on their title or description
3. Extract any AI-related mentions from their bio/description

AI-relevant roles include titles like:
- Chief AI Officer, Chief Data Officer, Chief Technology Officer
- VP/Head/Director of AI, ML, Data Science, Analytics
- Any role explicitly mentioning: artificial intelligence, machine learning, data science, AI, ML
- CEO/Founder of AI/GPU/chip companies (NVIDIA, AMD, Intel, etc.)
- Technical founders and CTOs at tech companies

Return ONLY a JSON array with this exact structure (no markdown, no explanation):
[
  {{
    "name": "Full Name",
    "title": "Official Title",
    "ai_relevant": true/false,
    "ai_mentions": ["quote 1", "quote 2"]
  }}
]

If no executives found, return: []

IMPORTANT: Return ONLY the JSON array, nothing else."""

        try:
            message = self.client.messages.create(
                model="claude-sonnet-4-20250514",  # Latest Sonnet
                max_tokens=2000,
                temperature=0.2,  # Low temperature for factual extraction
                messages=[
                    {"role": "user", "content": prompt}
                ]
            )
            
            # Extract text from response
            response_text = message.content[0].text.strip()
            
            # Remove markdown code blocks if present
            if response_text.startswith("```"):
                lines = response_text.split("\n")
                response_text = "\n".join(lines[1:-1])
            
            # Parse JSON with robust error handling
            import json
            import re
            
            try:
                # Try direct parse first
                executives = json.loads(response_text)
            except json.JSONDecodeError as e:
                self.logger.warning("JSON parse failed, trying regex extraction", error=str(e))
                # Try to extract JSON array from response
                match = re.search(r'\[.*\]', response_text, re.DOTALL)
                if match:
                    try:
                        executives = json.loads(match.group(0))
                    except json.JSONDecodeError as e2:
                        self.logger.error("Regex extraction also failed", error=str(e2))
                        # Last resort: try to fix common JSON issues
                        try:
                            # Replace single quotes with double quotes
                            fixed_text = match.group(0).replace("'", '"')
                            executives = json.loads(fixed_text)
                        except:
                            self.logger.error("All JSON parsing attempts failed")
                            return []
                else:
                    self.logger.error("No JSON array pattern found in response")
                    return []
            
            return executives if isinstance(executives, list) else []
            
        except anthropic.APIError as e:
            self.logger.error("Anthropic API error", error=str(e))
            return []
        except Exception as e:
            self.logger.error("Unexpected error in LLM extraction", error=str(e))
            return []
    
    def _convert_to_profiles(
        self,
        executives_data: List[dict],
        source_url: str
    ) -> List[ExecutiveProfile]:
        """Convert LLM-extracted data to ExecutiveProfile objects."""
        profiles = []
        
        for exec_data in executives_data:
            name = exec_data.get("name", "").strip()
            title = exec_data.get("title", "").strip()
            ai_relevant = exec_data.get("ai_relevant", False)
            ai_mentions = exec_data.get("ai_mentions", [])
            
            if not name or not title:
                continue
            
            # Create AI indicators from mentions
            indicators = []
            for mention in ai_mentions[:3]:  # Limit to 3
                indicators.append(AIIndicator(
                    type=AIIndicatorType.AI_KEYWORDS_ONLY,
                    score=0.7,  # Moderate confidence from LLM extraction
                    evidence=mention[:200],
                    source="LLM Extraction"  # Truncate long mentions
                ))
            
            # Determine role weight (same logic as website collector)
            role_weight = self._calculate_role_weight(title)
            
            # Create profile
            profile = ExecutiveProfile(
                name=name,
                title=title,
                role_weight=role_weight,
                indicators=indicators,
                sources=[
                    f"LLM Extraction ({source_url}) - AI-Relevant" if ai_relevant
                    else f"LLM Extraction ({source_url}) - Generic"
                ]
            )
            
            # Calculate max score
            profile.calculate_max_score()
            
            profiles.append(profile)
        
        return profiles
    
    def _calculate_role_weight(self, title: str) -> float:
        """
        Calculate role importance weight based on title.
        
        Same logic as CompanyWebsiteCollector for consistency.
        """
        title_lower = title.lower()
        
        # C-Suite
        if any(c in title_lower for c in ["chief", "ceo", "cto", "cio", "cdo", "president"]):
            return 1.0
        
        # VP/EVP level
        if "vp" in title_lower or "vice president" in title_lower:
            return 0.8
        
        # Director/Head level
        if any(d in title_lower for d in ["director", "head of", "lead"]):
            return 0.6
        
        # Manager/Senior level
        if any(m in title_lower for m in ["manager", "senior", "principal"]):
            return 0.4
        
        # Default
        return 0.3
    
    def _is_ai_relevant_profile(self, profile: ExecutiveProfile) -> bool:
        """Check if profile is AI-relevant based on sources."""
        return "AI-Relevant" in " ".join(profile.sources)
    
    async def close(self):
        """Close HTTP client."""
        await self.http_client.aclose()


# Factory function for easy instantiation
def create_llm_extractor() -> LLMLeadershipExtractor:
    """Create and return an LLM leadership extractor instance."""
    return LLMLeadershipExtractor()