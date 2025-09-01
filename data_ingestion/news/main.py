#!/usr/bin/env python3
"""
AI-Powered Trending Products Intelligence Scraper
Detects products likely to trend based on external factors and market drivers
"""

import asyncio
import aiohttp
import json
import logging
import re
import hashlib
import random
import time
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Set, Tuple
from dataclasses import dataclass, asdict
from urllib.parse import urljoin, urlparse, urlencode
import requests
from collections import defaultdict
import xml.etree.ElementTree as ET
import torch

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.common.exceptions import TimeoutException, WebDriverException
from webdriver_manager.chrome import ChromeDriverManager

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


@dataclass
class TrendingProductIntel:
    """Intelligence data for trending products and categories"""
    trend_id: str
    product_category: str
    product_subcategory: str
    trend_driver: str  # What's causing the trend
    trend_description: str
    affected_products: List[str]  # General product types that will trend
    trend_triggers: List[str]  # Specific events/factors causing trend
    market_impact_score: float  # 0-10 predicted market impact
    trend_velocity: str  # slow, medium, fast, viral
    target_demographics: List[str]
    seasonal_factor: str
    regulatory_impact: str
    celebrity_influence: str
    social_media_buzz: str
    supply_chain_factor: str
    innovation_factor: str
    economic_factor: str
    predicted_trend_start: str
    predicted_trend_peak: str
    predicted_trend_duration: str  # short, medium, long
    confidence_score: float  # 0-1 how confident we are this will trend
    source_article_url: str
    source_article_title: str
    article_snippet: str
    scraped_timestamp: str
    geographical_scope: str  # local, national, global
    price_impact: str  # increase, decrease, stable
    market_opportunity: str  # small, medium, large, massive


class TrendingProductsAI:
    """AI-powered trending products detection using LLM intelligence"""

    def __init__(self, ollama_url: str = "http://localhost:11434", model: str = "gpt-oss:20b"):
        self.ollama_url = ollama_url
        self.model = model
        try:
            self.device = self._setup_device()
        except Exception as e:
            logger.error(f"Error setting up device: {e}")
            self.device = torch.device("cpu")

        # Check if LLM is available
        self.available = self._check_availability()
        if not self.available:
            logger.warning("LLM not available - falling back to pattern-based detection")


        # Enhanced trend driver patterns
        self.trend_drivers = {
            'regulatory_change': {
                'patterns': [
                    r'\b(?:new law|regulation|government ban|policy change|legal requirement)',
                    r'\b(?:brexit impact|uk law|eu regulation|compliance required|regulatory update)',
                    r'\b(?:safety standard|new standard|mandatory|required by law|legal compliance)',
                    r'\b(?:ban on|restriction on|new rules|government mandate|regulatory approval)',
                    r'\b(?:environmental regulation|sustainability requirement|carbon tax)',
                    r'\b(?:data protection|gdpr|privacy law|consumer protection)'
                ],
                'impact_score': 8.5,
                'velocity': 'medium'
            },
            'celebrity_endorsement': {
                'patterns': [
                    r'\b(?:celebrity|star|influencer|tiktoker|youtuber)\s+(?:uses|loves|recommends|endorses|spotted with)',
                    r'\b(?:kim kardashian|kylie jenner|rihanna|selena gomez|taylor swift|beyonce|ariana grande)',
                    r'\b(?:recommended by|used by|endorsed by|created by|founded by)\s+[\w\s]{2,20}',
                    r'\b(?:a-list|hollywood|celebrity makeup artist|celebrity stylist)',
                    r'\b(?:red carpet|award show|premiere|fashion week)'
                ],
                'impact_score': 9.0,
                'velocity': 'fast'
            },
            'viral_social_trend': {
                'patterns': [
                    r'\b(?:viral|trending|tiktok famous|instagram viral|youtube viral)',
                    r'\b(?:everyone\'s talking about|all over social media|social media sensation)',
                    r'\b(?:hashtag|went viral|blowing up|internet obsessed|social media craze)',
                    r'\b(?:million views|viral video|trending hashtag|social buzz)',
                    r'\b(?:challenge|trend|meme|viral moment)'
                ],
                'impact_score': 8.0,
                'velocity': 'viral'
            },
            'supply_chain_disruption': {
                'patterns': [
                    r'\b(?:shortage|supply chain|manufacturing delays|production issues)',
                    r'\b(?:sold out|out of stock|limited supply|hard to find|unavailable)',
                    r'\b(?:back in stock|restocking|waitlist|allocation|rationing)',
                    r'\b(?:import restrictions|trade war|shipping delays|port congestion)',
                    r'\b(?:raw material shortage|component shortage|chip shortage)'
                ],
                'impact_score': 7.5,
                'velocity': 'fast'
            },
            'technological_breakthrough': {
                'patterns': [
                    r'\b(?:breakthrough|revolutionary|innovative|cutting-edge|next-generation)',
                    r'\b(?:ai-powered|machine learning|artificial intelligence|smart|5g|wireless)',
                    r'\b(?:patent|patent-pending|first of its kind|game-changer|industry-first)',
                    r'\b(?:quantum|nanotechnology|biotech|genetic|stem cell)',
                    r'\b(?:sustainable technology|green tech|renewable|eco-friendly)'
                ],
                'impact_score': 8.5,
                'velocity': 'medium'
            },
            'health_crisis': {
                'patterns': [
                    r'\b(?:pandemic|epidemic|health crisis|disease outbreak|virus)',
                    r'\b(?:immunity|immune system|protection|prevention|sanitization)',
                    r'\b(?:mental health|wellness|self-care|stress|anxiety)',
                    r'\b(?:fitness|home workout|exercise|health monitoring)',
                    r'\b(?:air quality|pollution|allergen|asthma|respiratory)'
                ],
                'impact_score': 9.5,
                'velocity': 'fast'
            },
            'economic_shift': {
                'patterns': [
                    r'\b(?:inflation|recession|economic downturn|cost of living|budget)',
                    r'\b(?:affordable|budget-friendly|value for money|cheaper alternative)',
                    r'\b(?:luxury market|premium|high-end|disposable income)',
                    r'\b(?:investment|store of value|hedge against inflation)',
                    r'\b(?:subscription economy|rental|sharing economy|second-hand)'
                ],
                'impact_score': 7.0,
                'velocity': 'slow'
            },
            'seasonal_pattern': {
                'patterns': [
                    r'\b(?:back to school|school season|summer|winter|holiday|christmas)',
                    r'\b(?:spring cleaning|summer ready|winter prep|holiday shopping)',
                    r'\b(?:seasonal allergies|hay fever|sun protection|heating)',
                    r'\b(?:vacation|travel|staycation|outdoor activities)',
                    r'\b(?:new year resolution|fitness|diet|detox)'
                ],
                'impact_score': 6.0,
                'velocity': 'medium'
            },
            'cultural_shift': {
                'patterns': [
                    r'\b(?:sustainability|eco-conscious|environmental|green living)',
                    r'\b(?:minimalism|decluttering|marie kondo|organization)',
                    r'\b(?:remote work|work from home|digital nomad|hybrid)',
                    r'\b(?:self-care|mindfulness|meditation|mental wellness)',
                    r'\b(?:inclusivity|diversity|representation|body positive)'
                ],
                'impact_score': 7.5,
                'velocity': 'slow'
            }
        }

    def _setup_device(self) -> torch.device:
        """Setup the best available device (CUDA > MPS > CPU)"""
        if torch.cuda.is_available():
            try:
                device = torch.device("cuda")
            except Exception as e:
                logger.error(f"Error setting up CUDA device: {e}")
                device = torch.device("cpu")

            logger.info(f"Using CUDA GPU: {torch.cuda.get_device_name(0)}")
            logger.info(f"CUDA Memory: {torch.cuda.get_device_properties(0).total_memory / 1e9:.1f} GB")
        elif torch.backends.mps.is_available():
            device = torch.device("mps")
            logger.info("Using Apple Silicon GPU (MPS)")
        else:
            device = torch.device("cpu")
            logger.info("Using CPU (no GPU acceleration available)")
            
        return device

    def _check_availability(self) -> bool:
        """Check if LLM is available"""
        try:
            response = requests.get(f"{self.ollama_url}/api/tags", timeout=5)
            if response.status_code == 200:
                models = response.json().get('models', [])
                return any(self.model in model.get('name', '') for model in models)
            return False
        except:
            return False

    async def analyze_trending_products(self, text: str, article_title: str = "") -> List[Dict]:
        """Analyze text to identify trending products and their drivers"""

        if not self.available:
            return self._fallback_trend_analysis(text, article_title)

        # Prepare text for LLM analysis
        combined_text = f"{article_title}\n\n{text}"

        # Use LLM to detect trending products and their drivers
        trends = await self._llm_trend_analysis(combined_text)

        return trends

    async def _llm_trend_analysis(self, text: str) -> List[Dict]:
        """Use LLM to analyze trending products and market drivers"""

        # Truncate text to prevent overwhelming the model
        text = text[:6000]

        prompt = f"""
You are a market intelligence expert specializing in trending products analysis. Analyze this article to identify products or product categories that are likely to become trending based on external factors.

FOCUS ON TREND DRIVERS, NOT SPECIFIC PRODUCTS:
1. Look for factors that will make products trend (laws, celebrities, viral content, shortages, etc.)
2. Identify product categories/types that will be affected
3. Assess market impact and timeline
4. Consider demographics and market scope

ARTICLE TEXT:
{text}

Analyze and respond in this JSON format:
{{
  "trending_intelligence": [
    {{
      "product_category": "air purifiers",
      "product_subcategory": "HEPA air purifiers",
      "trend_driver": "health_crisis",
      "trend_description": "New study links air pollution to respiratory issues, driving demand for air purification",
      "affected_products": ["HEPA air purifiers", "air quality monitors", "indoor plants", "air filters"],
      "trend_triggers": ["health study publication", "media coverage", "doctor recommendations"],
      "market_impact_score": 8.5,
      "trend_velocity": "fast",
      "target_demographics": ["health-conscious adults", "families with children", "elderly"],
      "seasonal_factor": "year-round with winter peak",
      "regulatory_impact": "potential new air quality standards",
      "celebrity_influence": "none",
      "social_media_buzz": "high on health forums",
      "supply_chain_factor": "potential component shortages",
      "innovation_factor": "smart air purifiers with apps",
      "economic_factor": "premium pricing acceptable for health",
      "predicted_trend_duration": "long",
      "geographical_scope": "national",
      "price_impact": "increase",
      "market_opportunity": "large",
      "confidence_score": 0.85
    }},
    {{
      "product_category": "sustainable fashion",
      "product_subcategory": "recycled clothing",
      "trend_driver": "regulatory_change",
      "trend_description": "New EU regulation requires fashion brands to use 30% recycled materials",
      "affected_products": ["recycled polyester clothing", "upcycled accessories", "sustainable shoes", "eco-friendly bags"],
      "trend_triggers": ["EU regulation announcement", "compliance deadline", "brand adaptation"],
      "market_impact_score": 9.0,
      "trend_velocity": "medium",
      "target_demographics": ["millennials", "gen-z", "eco-conscious consumers"],
      "seasonal_factor": "spring launch season",
      "regulatory_impact": "mandatory compliance by 2025",
      "celebrity_influence": "growing endorsements",
      "social_media_buzz": "viral sustainability content",
      "supply_chain_factor": "limited recycled material supply",
      "innovation_factor": "new recycling technologies",
      "economic_factor": "initially higher costs",
      "predicted_trend_duration": "long",
      "geographical_scope": "global",
      "price_impact": "increase",
      "market_opportunity": "massive",
      "confidence_score": 0.92
    }}
  ]
}}

IMPORTANT:
- Only analyze trends with clear drivers mentioned in the article
- Focus on product categories, not specific brand names
- Consider market dynamics and consumer behavior
- Assess realistic timelines and impact
- If no clear trending products are identified, return empty array
"""

        try:
            async with aiohttp.ClientSession() as session:
                payload = {
                    "model": self.model,
                    "prompt": prompt,
                    "stream": False,
                    "options": {
                        "temperature": 0.2,
                        "top_p": 0.9,
                        "num_predict": 2000
                    }
                }

                async with session.post(f"{self.ollama_url}/api/generate", json=payload, timeout=120) as response:
                    if response.status == 200:
                        result = await response.json()
                        response_text = result.get('response', '')
                        return self._parse_llm_response(response_text)
                    else:
                        logger.error(f"LLM request failed: {response.status}")
                        return []

        except Exception as e:
            logger.error(f"LLM trend analysis error: {e}")
            return []

    def _parse_llm_response(self, response_text: str) -> List[Dict]:
        """Parse LLM's JSON response"""
        try:
            # Extract JSON from response
            json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
            if json_match:
                json_text = json_match.group()
                parsed_result = json.loads(json_text)

                trends = []
                for trend_data in parsed_result.get('trending_intelligence', []):
                    # Validate trend has required fields
                    if (trend_data.get('product_category') and
                            trend_data.get('trend_driver') and
                            trend_data.get('confidence_score', 0) > 0.3):
                        trend_data['extraction_method'] = 'llm_trend_analysis'
                        trends.append(trend_data)

                return trends
            else:
                logger.warning("No JSON found in LLM response")
                return []

        except Exception as e:
            logger.error(f"Failed to parse LLM response: {e}")
            return []

    def _fallback_trend_analysis(self, text: str, article_title: str) -> List[Dict]:
        """Fallback trend analysis when LLM unavailable"""
        trends = []
        combined_text = f"{article_title} {text}".lower()

        for driver_name, driver_data in self.trend_drivers.items():
            patterns = driver_data['patterns']

            # Check if any patterns match
            matches = []
            for pattern in patterns:
                if re.search(pattern, combined_text, re.IGNORECASE):
                    matches.append(pattern)

            if matches:
                # Determine product categories based on driver and context
                affected_categories = self._infer_product_categories(driver_name, combined_text)

                for category_data in affected_categories:
                    confidence = min(0.7, len(matches) * 0.15 + 0.3)

                    trend = {
                        'product_category': category_data['category'],
                        'product_subcategory': category_data['subcategory'],
                        'trend_driver': driver_name,
                        'trend_description': f"Market driver detected: {driver_name.replace('_', ' ')}",
                        'affected_products': category_data['products'],
                        'trend_triggers': [m.replace(r'\b(?:', '').replace(')', '') for m in matches[:3]],
                        'market_impact_score': driver_data['impact_score'],
                        'trend_velocity': driver_data['velocity'],
                        'target_demographics': category_data.get('demographics', ['general population']),
                        'predicted_trend_duration': self._predict_duration(driver_name),
                        'confidence_score': confidence,
                        'extraction_method': 'fallback_pattern_analysis'
                    }

                    trends.append(trend)

        return trends

    def _infer_product_categories(self, driver: str, text: str) -> List[Dict]:
        """Infer affected product categories based on trend driver and context"""

        category_mappings = {
            'regulatory_change': [
                {
                    'category': 'compliance products',
                    'subcategory': 'safety equipment',
                    'products': ['safety monitors', 'compliance software', 'certification services'],
                    'demographics': ['businesses', 'manufacturers']
                }
            ],
            'celebrity_endorsement': [
                {
                    'category': 'beauty products',
                    'subcategory': 'makeup',
                    'products': ['lipstick', 'foundation', 'skincare', 'beauty tools'],
                    'demographics': ['young women', 'beauty enthusiasts']
                },
                {
                    'category': 'fashion',
                    'subcategory': 'accessories',
                    'products': ['handbags', 'jewelry', 'shoes', 'clothing'],
                    'demographics': ['fashion followers', 'millennials']
                }
            ],
            'viral_social_trend': [
                {
                    'category': 'lifestyle products',
                    'subcategory': 'viral gadgets',
                    'products': ['phone accessories', 'home decor', 'fitness gear', 'DIY kits'],
                    'demographics': ['gen-z', 'social media users']
                }
            ],
            'supply_chain_disruption': [
                {
                    'category': 'alternative products',
                    'subcategory': 'substitutes',
                    'products': ['generic brands', 'local alternatives', 'DIY solutions'],
                    'demographics': ['price-conscious consumers']
                }
            ],
            'technological_breakthrough': [
                {
                    'category': 'tech products',
                    'subcategory': 'innovative devices',
                    'products': ['smart devices', 'AI products', 'automation tools'],
                    'demographics': ['tech enthusiasts', 'early adopters']
                }
            ],
            'health_crisis': [
                {
                    'category': 'health products',
                    'subcategory': 'protection equipment',
                    'products': ['sanitizers', 'masks', 'air purifiers', 'health monitors'],
                    'demographics': ['health-conscious', 'families']
                }
            ],
            'economic_shift': [
                {
                    'category': 'budget products',
                    'subcategory': 'value alternatives',
                    'products': ['generic brands', 'discount retailers', 'second-hand goods'],
                    'demographics': ['budget-conscious consumers']
                }
            ],
            'seasonal_pattern': [
                {
                    'category': 'seasonal products',
                    'subcategory': 'seasonal items',
                    'products': ['holiday decorations', 'seasonal clothing', 'outdoor gear'],
                    'demographics': ['general population']
                }
            ],
            'cultural_shift': [
                {
                    'category': 'lifestyle products',
                    'subcategory': 'conscious consumption',
                    'products': ['sustainable products', 'wellness items', 'organization tools'],
                    'demographics': ['millennials', 'conscious consumers']
                }
            ]
        }

        return category_mappings.get(driver, [
            {
                'category': 'general products',
                'subcategory': 'various',
                'products': ['consumer goods'],
                'demographics': ['general population']
            }
        ])

    def _predict_duration(self, driver: str) -> str:
        """Predict trend duration based on driver type"""
        duration_map = {
            'viral_social_trend': 'short',
            'celebrity_endorsement': 'medium',
            'supply_chain_disruption': 'medium',
            'seasonal_pattern': 'short',
            'regulatory_change': 'long',
            'technological_breakthrough': 'long',
            'health_crisis': 'medium',
            'economic_shift': 'long',
            'cultural_shift': 'long'
        }
        return duration_map.get(driver, 'medium')

    def predict_trend_timeline(self, driver: str, velocity: str) -> Tuple[str, str]:
        """Predict when trend will start and peak"""
        now = datetime.now()

        if velocity == 'viral':
            start_date = now
            peak_date = now + timedelta(days=random.randint(3, 14))
        elif velocity == 'fast':
            start_date = now + timedelta(days=random.randint(1, 7))
            peak_date = now + timedelta(days=random.randint(14, 45))
        elif velocity == 'medium':
            start_date = now + timedelta(days=random.randint(7, 30))
            peak_date = now + timedelta(days=random.randint(45, 120))
        else:  # slow
            start_date = now + timedelta(days=random.randint(30, 90))
            peak_date = now + timedelta(days=random.randint(120, 365))

        return start_date.isoformat(), peak_date.isoformat()


# Update the main scraper class to use AI trend analysis
class TrendingProductsIntelligenceScraper:
    """Production scraper class with AI-powered trend detection"""

    def __init__(self):
        self.trend_analyzer = TrendingProductsAI()
        self.scraped_urls = set()

        # Enhanced sources focusing on trend-driving content
        self.sources = {
            'technology_innovation': [
                'https://techcrunch.com',
                'https://www.theverge.com',
                'https://www.wired.com',
                'https://www.technologyreview.com',
                'https://venturebeat.com',
                'https://arstechnica.com',
                'https://www.fastcompany.com'
            ],
            'business_markets': [
                'https://www.bloomberg.com',
                'https://www.reuters.com/business',
                'https://www.wsj.com',
                'https://www.ft.com',
                'https://www.forbes.com',
                'https://www.cnbc.com',
                'https://www.marketwatch.com'
            ],
            'consumer_trends': [
                'https://www.trendwatching.com',
                'https://www.mintel.com',
                'https://www.euromonitor.com',
                'https://www.globaldata.com',
                'https://www.mckinsey.com'
            ],
            'social_cultural': [
                'https://www.buzzfeed.com',
                'https://www.vox.com',
                'https://www.mashable.com',
                'https://www.refinery29.com',
                'https://www.vice.com',
                'https://www.thecut.com'
            ],
            'health_wellness': [
                'https://www.healthline.com',
                'https://www.webmd.com',
                'https://www.medicalnewstoday.com',
                'https://www.wellnessmama.com',
                'https://www.mindbodygreen.com'
            ],
            'regulatory_legal': [
                'https://www.bbc.co.uk/news',
                'https://www.theguardian.com',
                'https://www.reuters.com/legal',
                'https://www.politico.com',
                'https://www.gov.uk',
                'https://ec.europa.eu'
            ],
            'retail_ecommerce': [
                'https://www.retaildive.com',
                'https://www.digitalcommerce360.com',
                'https://www.retailwire.com',
                'https://www.chainstoreage.com',
                'https://www.supermarketnews.com'
            ],
            'lifestyle_culture': [
                'https://www.cosmopolitan.com',
                'https://www.elle.com',
                'https://www.gq.com',
                'https://www.vogue.com',
                'https://www.harpersbazaar.com',
                'https://www.architectural-digest.com'
            ]
        }

        # Stats tracking
        self.stats = {
            'sources_processed': 0,
            'articles_discovered': 0,
            'articles_processed': 0,
            'trends_detected': 0,
            'high_impact_trends': 0,
            'failed_requests': 0,
            'successful_requests': 0,
            'llm_analyses': 0,
            'fallback_analyses': 0
        }

    def get_headers(self) -> Dict:
        """Get realistic headers with rotation"""
        user_agents = [
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Safari/605.1.15'
        ]

        return {
            'User-Agent': random.choice(user_agents),
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'en-GB,en-US;q=0.9,en;q=0.8',
            'Accept-Encoding': 'gzip, deflate, br',
            'DNT': '1',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1'
        }

    async def discover_trend_articles(self, source_urls: List[str], max_articles: int = 150) -> List[str]:
        """Discover articles focused on trends and market drivers"""
        discovered_urls = set()

        for source_url in source_urls:
            try:
                self.stats['sources_processed'] += 1
                logger.info(f"Discovering trend articles from: {source_url}")

                # Multi-method discovery
                rss_urls = await self._discover_via_rss(source_url)
                discovered_urls.update(rss_urls)

                html_urls = await self._discover_via_trend_scraping(source_url)
                discovered_urls.update(html_urls)

                await asyncio.sleep(random.uniform(2, 4))

                if len(discovered_urls) >= max_articles:
                    break

            except Exception as e:
                logger.debug(f"Error discovering from {source_url}: {e}")
                self.stats['failed_requests'] += 1
                continue

        final_urls = list(discovered_urls)[:max_articles]
        self.stats['articles_discovered'] += len(final_urls)
        logger.info(f"Discovered {len(final_urls)} trend-focused articles")

        return final_urls

    async def _discover_via_rss(self, source_url: str) -> List[str]:
        """Discover articles via RSS feeds"""
        urls = []
        rss_paths = ['/rss', '/feed', '/rss.xml', '/feed.xml', '/atom.xml']

        for rss_path in rss_paths:
            try:
                rss_url = source_url.rstrip('/') + rss_path
                headers = self.get_headers()

                async with aiohttp.ClientSession() as session:
                    async with session.get(rss_url, headers=headers, timeout=10) as response:
                        if response.status == 200:
                            xml_content = await response.text()

                            try:
                                root = ET.fromstring(xml_content)

                                # RSS format
                                for item in root.findall('.//item/link'):
                                    if item.text and item.text.startswith('http'):
                                        urls.append(item.text)

                                # Atom format
                                for item in root.findall('.//{http://www.w3.org/2005/Atom}link'):
                                    href = item.get('href')
                                    if href and href.startswith('http'):
                                        urls.append(href)

                            except ET.ParseError:
                                continue

                            if urls:
                                break

            except Exception:
                continue

        return urls[:40]

    async def _discover_via_trend_scraping(self, source_url: str) -> List[str]:
        """Discover trend-focused articles via HTML scraping"""
        urls = []

        try:
            headers = self.get_headers()

            async with aiohttp.ClientSession() as session:
                async with session.get(source_url, headers=headers, timeout=15) as response:
                    if response.status == 200:
                        html = await response.text()

                        from bs4 import BeautifulSoup
                        soup = BeautifulSoup(html, 'html.parser')

                        # Enhanced selectors for trend-focused content
                        trend_selectors = [
                            'a[href*="trend"]', 'a[href*="viral"]', 'a[href*="popular"]',
                            'a[href*="emerging"]', 'a[href*="breakthrough"]', 'a[href*="disruption"]',
                            'a[href*="regulation"]', 'a[href*="law"]', 'a[href*="policy"]',
                            'a[href*="celebrity"]', 'a[href*="influencer"]', 'a[href*="social"]',
                            'a[href*="shortage"]', 'a[href*="supply"]', 'a[href*="innovation"]',
                            'a[href*="market"]', 'a[href*="industry"]', 'a[href*="consumer"]',
                            '.headline a', '.title a', 'h2 a', 'h3 a'
                        ]

                        for selector in trend_selectors:
                            links = soup.select(selector)
                            for link in links:
                                href = link.get('href')
                                if href:
                                    if href.startswith('/'):
                                        href = source_url.rstrip('/') + href
                                    elif not href.startswith('http'):
                                        continue

                                    if self._is_trend_article(href, link.get_text('')):
                                        urls.append(href)

        except Exception as e:
            logger.debug(f"Trend scraping error for {source_url}: {e}")

        return list(set(urls))[:60]

    def _is_trend_article(self, url: str, link_text: str) -> bool:
        """Enhanced validation for trend-focused articles"""
        url_lower = url.lower()
        text_lower = link_text.lower()

        # Trend-focused patterns
        trend_patterns = [
            'trend', 'trending', 'viral', 'popular', 'emerging', 'breakthrough',
            'disruption', 'innovation', 'regulation', 'law', 'policy', 'ban',
            'celebrity', 'influencer', 'social media', 'tiktok', 'instagram',
            'shortage', 'supply chain', 'crisis', 'pandemic', 'economic',
            'market', 'industry', 'consumer behavior', 'lifestyle change',
            'sustainability', 'climate', 'wellness', 'technology',
            'ai', 'artificial intelligence', 'automation', 'future'
        ]

        # Avoid these patterns
        avoid_patterns = [
            'about', 'contact', 'privacy', 'terms', 'login', 'subscribe',
            'comment', 'advertisement', 'sponsored'
        ]

        has_trend = any(pattern in url_lower or pattern in text_lower for pattern in trend_patterns)
        has_avoid = any(pattern in url_lower for pattern in avoid_patterns)

        # Quality checks
        if len(link_text.strip()) < 15:
            return False

        return has_trend and not has_avoid

    async def analyze_article_for_trends(self, url: str) -> List[TrendingProductIntel]:
        """Analyze article for trending product intelligence"""
        if url in self.scraped_urls:
            return []

        max_retries = 3
        for attempt in range(max_retries):
            try:
                headers = self.get_headers()

                async with aiohttp.ClientSession() as session:
                    async with session.get(url, headers=headers, timeout=20) as response:
                        if response.status == 200:
                            html = await response.text()

                            from bs4 import BeautifulSoup
                            soup = BeautifulSoup(html, 'html.parser')

                            # Remove unwanted elements
                            for elem in soup.find_all(['script', 'style', 'nav', 'header', 'footer', '.ad']):
                                elem.decompose()

                            title = self._extract_title(soup)
                            content = self._extract_content(soup)

                            if not title or len(content) < 300:
                                return []

                            self.scraped_urls.add(url)
                            self.stats['articles_processed'] += 1
                            self.stats['successful_requests'] += 1

                            # Analyze trends using AI
                            trend_data = await self.trend_analyzer.analyze_trending_products(content, title)

                            if self.trend_analyzer.available:
                                self.stats['llm_analyses'] += 1
                            else:
                                self.stats['fallback_analyses'] += 1

                            trending_intelligence = []

                            for trend in trend_data:
                                # Enhanced trend processing
                                trend_id = hashlib.md5(f"{trend['product_category']}_{url}".encode()).hexdigest()[:16]

                                # Predict timeline
                                velocity = trend.get('trend_velocity', 'medium')
                                driver = trend.get('trend_driver', 'unknown')
                                predicted_start, predicted_peak = self.trend_analyzer.predict_trend_timeline(driver,
                                                                                                             velocity)

                                intel = TrendingProductIntel(
                                    trend_id=f"TREND_{trend_id}",
                                    product_category=trend.get('product_category', 'unknown'),
                                    product_subcategory=trend.get('product_subcategory', 'general'),
                                    trend_driver=trend.get('trend_driver', 'unknown'),
                                    trend_description=trend.get('trend_description', 'Trend detected'),
                                    affected_products=trend.get('affected_products', []),
                                    trend_triggers=trend.get('trend_triggers', []),
                                    market_impact_score=trend.get('market_impact_score', 5.0),
                                    trend_velocity=velocity,
                                    target_demographics=trend.get('target_demographics', ['general']),
                                    seasonal_factor=trend.get('seasonal_factor', 'none'),
                                    regulatory_impact=trend.get('regulatory_impact', 'none'),
                                    celebrity_influence=trend.get('celebrity_influence', 'none'),
                                    social_media_buzz=trend.get('social_media_buzz', 'medium'),
                                    supply_chain_factor=trend.get('supply_chain_factor', 'none'),
                                    innovation_factor=trend.get('innovation_factor', 'none'),
                                    economic_factor=trend.get('economic_factor', 'neutral'),
                                    predicted_trend_start=predicted_start,
                                    predicted_trend_peak=predicted_peak,
                                    predicted_trend_duration=trend.get('predicted_trend_duration', 'medium'),
                                    confidence_score=trend.get('confidence_score', 0.5),
                                    source_article_url=url,
                                    source_article_title=title,
                                    article_snippet=content[:600] + "...",
                                    scraped_timestamp=datetime.now().isoformat(),
                                    geographical_scope=trend.get('geographical_scope', 'national'),
                                    price_impact=trend.get('price_impact', 'stable'),
                                    market_opportunity=trend.get('market_opportunity', 'medium')
                                )

                                trending_intelligence.append(intel)
                                self.stats['trends_detected'] += 1

                                if intel.market_impact_score > 7.5:
                                    self.stats['high_impact_trends'] += 1

                            return trending_intelligence

                        elif response.status in [429, 503]:
                            await asyncio.sleep(random.uniform(5, 10))
                            continue
                        else:
                            self.stats['failed_requests'] += 1
                            return []

            except Exception as e:
                logger.debug(f"Error analyzing {url}, attempt {attempt + 1}: {e}")
                await asyncio.sleep(random.uniform(2, 5))
                continue

        self.stats['failed_requests'] += 1
        return []

    def _extract_title(self, soup) -> str:
        """Extract article title"""
        selectors = ['h1', '.title', '.headline', '.entry-title', '.article-title', 'title']
        for selector in selectors:
            element = soup.select_one(selector)
            if element:
                title = element.get_text(strip=True)
                if len(title) > 10:
                    return title
        return ""

    def _extract_content(self, soup) -> str:
        """Extract article content"""
        content_selectors = [
            '.article-content p', '.post-content p', '.entry-content p',
            'article p', '.story-body p', '.content p', 'main p'
        ]

        for selector in content_selectors:
            paragraphs = soup.select(selector)
            if paragraphs:
                content_parts = []
                for p in paragraphs:
                    text = p.get_text(strip=True)
                    if len(text) > 50:
                        content_parts.append(text)

                content = ' '.join(content_parts)
                if len(content) > 400:
                    return content

        return ""

    async def scrape_all_trends(self, max_articles_per_category: int = 100) -> List[TrendingProductIntel]:
        """Main trending products intelligence scraping"""
        logger.info("Starting AI-Powered Trending Products Intelligence Scraping...")
        logger.info(f"Target: {max_articles_per_category} articles per category")
        logger.info(f"LLM Analysis available: {self.trend_analyzer.available}")

        all_trends = []

        for category, sources in self.sources.items():
            try:
                category_start = time.time()
                logger.info(f"\n{'=' * 60}")
                logger.info(f"PROCESSING CATEGORY: {category.upper()}")
                logger.info(f"{'=' * 60}")

                category_trends = await self.scrape_category_trends(category, sources, max_articles_per_category)
                all_trends.extend(category_trends)

                category_time = time.time() - category_start
                logger.info(f"\n{category.title()} Results:")
                logger.info(f"   Processing time: {category_time / 60:.1f} minutes")
                logger.info(f"   Trends detected: {len(category_trends)}")
                logger.info(
                    f"   High impact trends: {len([t for t in category_trends if t.market_impact_score > 7.5])}")

                # Show sample trends
                high_impact = [t for t in category_trends if t.market_impact_score > 7.0]
                if high_impact:
                    logger.info(f"   Sample high-impact trends:")
                    for trend in high_impact[:3]:
                        logger.info(
                            f"      • {trend.product_category}: {trend.trend_driver} (Impact: {trend.market_impact_score:.1f})")

            except Exception as e:
                logger.error(f"Error processing category {category}: {e}")
                continue

        return all_trends

    async def scrape_category_trends(self, category: str, sources: List[str], max_articles: int) -> List[
        TrendingProductIntel]:
        """Scrape trends for specific category"""
        logger.info(f"Analyzing {category} trends from {len(sources)} sources...")

        # Discover articles
        article_urls = await self.discover_trend_articles(sources, max_articles)
        logger.info(f"Found {len(article_urls)} {category} articles to analyze")

        if not article_urls:
            return []

        all_trends = []

        # Process in batches
        batch_size = 3
        for i in range(0, len(article_urls), batch_size):
            batch_urls = article_urls[i:i + batch_size]
            logger.info(f"Processing batch {i // batch_size + 1}/{(len(article_urls) - 1) // batch_size + 1}")

            tasks = []
            for url in batch_urls:
                tasks.append(self.analyze_article_for_trends(url))

            try:
                batch_results = await asyncio.gather(*tasks, return_exceptions=True)

                for j, result in enumerate(batch_results):
                    if isinstance(result, list) and result:
                        all_trends.extend(result)
                        trend_categories = [t.product_category for t in result[:2]]
                        logger.info(f"Article {i + j + 1}: Found {len(result)} trends - {', '.join(trend_categories)}")

            except Exception as e:
                logger.error(f"Batch processing error: {e}")

            await asyncio.sleep(random.uniform(1, 3))

        return all_trends

    def save_trend_intelligence(self, trends: List[TrendingProductIntel], filename: str = None) -> str:
        """Save trending products intelligence"""
        if not filename:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"trending_products_deepseek_{timestamp}.json"

        # Calculate statistics
        driver_stats = defaultdict(int)
        category_stats = defaultdict(int)
        velocity_stats = defaultdict(int)
        impact_ranges = defaultdict(int)

        for trend in trends:
            driver_stats[trend.trend_driver] += 1
            category_stats[trend.product_category] += 1
            velocity_stats[trend.trend_velocity] += 1

            if trend.market_impact_score >= 8.0:
                impact_ranges['very_high'] += 1
            elif trend.market_impact_score >= 6.0:
                impact_ranges['high'] += 1
            elif trend.market_impact_score >= 4.0:
                impact_ranges['medium'] += 1
            else:
                impact_ranges['low'] += 1

        export_data = {
            "metadata": {
                "timestamp": datetime.now().isoformat(),
                "analysis_type": "trending_products_intelligence",
                "ai_powered": self.trend_analyzer.available,
                "total_trends": len(trends),
                "analysis_session": {
                    "sources_processed": self.stats['sources_processed'],
                    "articles_discovered": self.stats['articles_discovered'],
                    "articles_processed": self.stats['articles_processed'],
                    "llm_analyses": self.stats['llm_analyses'],
                    "fallback_analyses": self.stats['fallback_analyses']
                },
                "trend_intelligence": {
                    "avg_market_impact": f"{sum(t.market_impact_score for t in trends) / len(trends) if trends else 0:.2f}",
                    "avg_confidence": f"{sum(t.confidence_score for t in trends) / len(trends) if trends else 0:.3f}",
                    "impact_distribution": dict(impact_ranges)
                },
                "trend_drivers": dict(sorted(driver_stats.items(), key=lambda x: x[1], reverse=True)),
                "product_categories": dict(sorted(category_stats.items(), key=lambda x: x[1], reverse=True)),
                "trend_velocities": dict(velocity_stats),
                "business_intelligence": {
                    "high_opportunity_trends": len([t for t in trends if t.market_opportunity in ['large', 'massive']]),
                    "regulatory_driven_trends": len([t for t in trends if t.trend_driver == 'regulatory_change']),
                    "viral_potential_trends": len([t for t in trends if t.trend_velocity == 'viral']),
                    "market_readiness": "production_ready_trend_intelligence"
                }
            },
            "trending_product_intelligence": [asdict(trend) for trend in trends]
        }

        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(export_data, f, indent=2, ensure_ascii=False)

        logger.info(f"Saved {len(trends)} trending product intelligence reports to {filename}")
        return filename


async def main():
    """Main function for trending products intelligence"""
    scraper = TrendingProductsIntelligenceScraper()

    try:
        start_time = time.time()

        # Run intelligence gathering
        trending_intel = await scraper.scrape_all_trends(max_articles_per_category=60)

        if trending_intel:
            # Filter and analyze
            high_impact = [t for t in trending_intel if t.market_impact_score > 7.0]
            high_confidence = [t for t in trending_intel if t.confidence_score > 0.7]

            # Save intelligence
            filename = scraper.save_trend_intelligence(trending_intel)

            total_time = time.time() - start_time

            # Results summary
            print(f"\n{'=' * 80}")
            print("AI-POWERED TRENDING PRODUCTS INTELLIGENCE RESULTS")
            print(f"{'=' * 80}")
            print(f"Total processing time: {total_time / 60:.1f} minutes")
            print(f"Intelligence Summary:")
            print(f"   • Total trends detected: {len(trending_intel)}")
            print(f"   • High impact trends (>7.0): {len(high_impact)}")
            print(f"   • High confidence trends (>0.7): {len(high_confidence)}")
            print(
                f"   • Average market impact: {sum(t.market_impact_score for t in trending_intel) / len(trending_intel):.2f}")

            # Top trend drivers
            driver_counts = defaultdict(int)
            for trend in trending_intel:
                driver_counts[trend.trend_driver] += 1

            print(f"\nTop Trend Drivers:")
            for driver, count in sorted(driver_counts.items(), key=lambda x: x[1], reverse=True)[:5]:
                print(f"   • {driver.replace('_', ' ').title()}: {count} trends")

            # Sample high-impact trends
            print(f"\nSample High-Impact Trending Products:")
            for i, trend in enumerate(high_impact[:8], 1):
                print(f"   {i:2d}. Category: {trend.product_category.title()}")
                print(f"       Driver: {trend.trend_driver.replace('_', ' ').title()}")
                print(f"       Impact: {trend.market_impact_score:.1f} | Velocity: {trend.trend_velocity}")
                print(f"       Opportunity: {trend.market_opportunity}")
                print()

            print(f"TRENDING PRODUCTS INTELLIGENCE READY FOR BUSINESS STRATEGY!")
            print(f"File: {filename}")

        else:
            print("No trending product detected")

    except KeyboardInterrupt:
        print("\n gathering stopped by user")
    except Exception as e:
        print(f"Error: {e}")
        raise


if __name__ == "__main__":
    print(" Trending Products Intelligence Scraper")
    print("=" * 70)
    print("Focus: Market drivers and trend detection")
    print("Method: LLM analysis + pattern recognition")
    print("=" * 70)

    asyncio.run(main())