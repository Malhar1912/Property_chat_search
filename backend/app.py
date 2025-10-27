from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
import pandas as pd
import re
import os
from typing import List, Optional, Dict, Any
import uvicorn
import logging
from datetime import datetime

# LangChain Imports
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_google_genai import ChatGoogleGenerativeAI

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Configuration
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
ENV = os.getenv("ENV", "production")
PORT = int(os.getenv("PORT", 8000))

# CORS Configuration
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "*").split(",")

if not GOOGLE_API_KEY:
    logger.warning("GOOGLE_API_KEY not set. LLM features will be disabled.")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_DIR = os.path.join(BASE_DIR, "data")

# Define CSV paths
PROJECT_CSV = os.path.join(CSV_DIR, "project.csv")
CONFIG_CSV = os.path.join(CSV_DIR, "ProjectConfiguration.csv")
VARIANT_CSV = os.path.join(CSV_DIR, "ProjectConfigurationVariant.csv")

# Initialize FastAPI
app = FastAPI(
    title='Property Search API',
    description='AI-powered property search with natural language queries',
    version='1.0.0',
    docs_url='/api/docs' if ENV == 'development' else None,
    redoc_url='/api/redoc' if ENV == 'development' else None
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Internal server error",
            "message": str(exc) if ENV == 'development' else "An error occurred processing your request"
        }
    )

# Request/Response Models
class QueryIn(BaseModel):
    query: str = Field(..., min_length=1, max_length=500, description="Search query")
    top_k: Optional[int] = Field(10, ge=1, le=50, description="Number of results to return")

class Card(BaseModel):
    title: str
    city_locality: str
    bhk: str
    price: str
    project_name: str
    possession_status: str
    amenities: List[str]
    cta: str

class SearchResponse(BaseModel):
    summary: str
    cards: List[Card]
    filters: Dict[str, Optional[Any]]
    llm_response: Optional[str] = None
    response_type: str
    timestamp: str = Field(default_factory=lambda: datetime.utcnow().isoformat())

class HealthResponse(BaseModel):
    status: str
    message: str
    data_loaded: bool
    total_records: int
    llm_enabled: bool
    timestamp: str

# Global data store
DATA = pd.DataFrame()

def load_data() -> pd.DataFrame:
    """Loads and merges data from CSV files with error handling."""
    try:
        logger.info(f"Loading data from: {CSV_DIR}")
        
        # Check if files exist
        for csv_file, name in [(PROJECT_CSV, "Project"), (CONFIG_CSV, "Config"), (VARIANT_CSV, "Variant")]:
            if not os.path.exists(csv_file):
                raise FileNotFoundError(f"{name} CSV not found at: {csv_file}")
        
        proj = pd.read_csv(PROJECT_CSV, low_memory=False)
        config = pd.read_csv(CONFIG_CSV, low_memory=False)
        variant = pd.read_csv(VARIANT_CSV, low_memory=False)
        
        logger.info(f"Loaded {len(proj)} projects, {len(config)} configs, {len(variant)} variants")
        
        # Clean column names
        proj.columns = [c.strip() for c in proj.columns]
        config.columns = [c.strip() for c in config.columns]
        variant.columns = [c.strip() for c in variant.columns]

        # Merge dataframes
        merged = variant.merge(config, left_on='configurationId', right_on='id', how='left', suffixes=('_var','_conf'))
        enriched = merged.merge(proj, left_on='projectId', right_on='id', how='left', suffixes=('_var','_proj'))

        # City extraction
        def extract_city(slug: Optional[str]) -> Optional[str]:
            if pd.isna(slug) or not isinstance(slug, str): 
                return None
            parts = slug.split('-')
            for p in reversed(parts[-5:]):
                if p.isalpha() and len(p) > 1:
                    return p.title()
            return None

        enriched['slug'] = enriched['slug'].fillna('')
        enriched['parsed_city'] = enriched['slug'].apply(extract_city)

        # Locality extraction
        def extract_locality(slug: Optional[str], city: Optional[str]) -> Optional[str]:
            if pd.isna(slug) or not isinstance(slug, str) or not city: 
                return None
            parts = slug.split('-')
            city_lower = city.lower()
            for i in range(len(parts)-1, -1, -1):
                if parts[i] == city_lower and i - 1 >= 0:
                    locality_part = parts[i-1].replace('_',' ').title()
                    if locality_part.lower() not in [city_lower, 'sector', 'road', 'extension']:
                        return locality_part
            if len(parts) >= 3:
                return parts[-3].replace('_',' ').title()
            return None

        enriched['parsed_locality'] = enriched.apply(
            lambda r: extract_locality(str(r['slug']), r['parsed_city']), 
            axis=1
        )

        # Price conversion
        def to_price_num(x: Any) -> Optional[float]:
            try:
                if pd.isna(x): 
                    return None
                if isinstance(x, (int, float)): 
                    return float(x)
                s = str(x).lower().replace(',', '').strip()
                m = re.search(r'([\d\.]+)', s)
                if m:
                    return float(m.group(1))
            except (ValueError, TypeError):
                return None
            return None

        enriched['price_num'] = enriched.get('price', pd.Series([None]*len(enriched))).apply(to_price_num)

        # Possession status
        def possession_status(row: pd.Series) -> str:
            st = str(row.get('status','')).lower()
            pd_date = row.get('possessionDate', None)
            
            if pd_date and pd.notna(pd_date) and str(pd_date).strip():
                return 'Ready'
            
            if 'ready' in st or 'completed' in st:
                return 'Ready'
            if 'under' in st or 'ongoing' in st or 'offplan' in st:
                return 'Under Construction'
            return 'Unknown'

        enriched['possession_status'] = enriched.apply(possession_status, axis=1)
        enriched['customBHK'] = enriched.get('customBHK', pd.Series([''] * len(enriched))).fillna('')
        enriched['type'] = enriched.get('type', pd.Series([''] * len(enriched))).fillna('')
        enriched['projectName'] = enriched.get('projectName', pd.Series([''] * len(enriched))).fillna('')

        logger.info(f"Data enrichment complete: {len(enriched)} total records")
        return enriched
        
    except FileNotFoundError as e:
        logger.error(f"CSV file not found: {e}")
        raise
    except Exception as e:
        logger.error(f"Error loading data: {e}", exc_info=True)
        raise

# Filter parsing functions
def parse_budget(q: str) -> Optional[int]:
    """Extract budget from query string."""
    s = q.replace(',', '')
    m = re.search(r'under\s*₹?\s*([\d\.]+)\s*(cr|crore|l|lak|lakh|lacs|k)?', s, flags=re.I)
    if m:
        val = float(m.group(1))
        unit = (m.group(2) or '').lower()
        if unit.startswith('c'):
            return int(val * 10_000_000)
        if unit.startswith('l'):
            return int(val * 100_000)
        if unit.startswith('k'):
            return int(val * 1_000)
        return int(val)
    
    m2 = re.search(r'([\d\.]+)\s*(cr|crore|l|lak|lakh|lacs)', s, flags=re.I)
    if m2:
        val = float(m2.group(1))
        unit = m2.group(2).lower()
        if unit.startswith('c'):
            return int(val * 10_000_000)
        return int(val * 100_000)
    return None

def parse_bhk(q: str) -> Optional[str]:
    """Extract BHK configuration from query."""
    m = re.search(r'(\d)\s*-?\s*bhk', q, flags=re.I)
    if m: 
        return f"{m.group(1)}BHK"
    m2 = re.search(r'\b(1|2|3|4|5|6)\s+(?:bed|bedroom)', q, flags=re.I)
    if m2: 
        return f"{m2.group(1)}BHK"
    return None

def parse_possession(q: str) -> Optional[str]:
    """Extract possession status from query."""
    if re.search(r'ready|ready to move|rtm|possession:\s*now', q, flags=re.I):
        return 'Ready'
    if re.search(r'under construction|under-construction|off\s*plan|ongoing', q, flags=re.I):
        return 'Under Construction'
    return None

def parse_filters_from_text(q: str) -> Dict[str, Optional[Any]]:
    """Parse all filters from natural language query."""
    city: Optional[str] = None
    bhk: Optional[str] = None
    budget: Optional[int] = None
    possession: Optional[str] = None
    locality: Optional[str] = None
    project_name: Optional[str] = None

    if DATA.empty:
        return dict(city=city, bhk=bhk, budget=budget, possession=possession, 
                   locality=locality, project_name=project_name)

    token_pattern = re.findall(r"[A-Za-z0-9\.]+", q)
    token_lower = [t.lower() for t in token_pattern]

    cities_set = set(DATA['parsed_city'].dropna().str.lower().unique())
    localities_set = set(DATA['parsed_locality'].dropna().str.lower().unique())
    project_names_set = set(DATA['projectName'].dropna().str.lower().unique())

    # Extract city
    for t in token_lower[::-1]:
        if t in cities_set:
            city = t.title()
            break
    
    # Extract locality
    q_lower = q.lower()
    sorted_localities = sorted(list(localities_set), key=len, reverse=True)
    for loc in sorted_localities:
        if re.search(r'\b' + re.escape(loc) + r'\b', q_lower):
            locality = loc.title()
            break
    
    budget = parse_budget(q)
    bhk = parse_bhk(q)
    possession = parse_possession(q)

    # Extract project name
    sorted_project_names = sorted(list(project_names_set), key=len, reverse=True)
    for p_name in sorted_project_names:
        if re.search(r'\b' + re.escape(p_name) + r'\b', q_lower):
            project_name = p_name.title()
            break

    return dict(city=city, bhk=bhk, budget=budget, possession=possession, 
               locality=locality, project_name=project_name)

def build_cards(df: pd.DataFrame, top_k: int = 10) -> List[Card]:
    """Build property cards from DataFrame."""
    cards = []
    for _, r in df.head(top_k).iterrows():
        title = r.get('projectName','') or r.get('projectName_proj','') or 'Property'
        
        city_locality_parts = []
        if r.get('parsed_city'):
            city_locality_parts.append(str(r['parsed_city']))
        if r.get('parsed_locality'):
            city_locality_parts.append(str(r['parsed_locality']))
        city_local = ' • '.join(city_locality_parts) if city_locality_parts else 'Location not specified'
        
        bhk = r.get('customBHK') or r.get('type') or 'N/A'
        price_num = r.get('price_num')
        price_fmt = 'Price not listed'
        
        if pd.notna(price_num) and price_num is not None:
            try:
                if price_num >= 10_000_000:
                    price_fmt = f"₹{price_num/10_000_000:.2f} Cr"
                elif price_num >= 100_000:
                    price_fmt = f"₹{price_num/100_000:.2f} L"
                else:
                    price_fmt = f"₹{price_num:,.0f}"
            except (ValueError, TypeError):
                pass
        
        amenities = r.get('amenities') if 'amenities' in r.index else r.get('aboutProperty','')
        amenities_list = []
        if isinstance(amenities, str) and amenities:
            tok = [w.title() for w in re.findall(r"[A-Za-z]+", amenities) if len(w) > 2]
            amenities_list = list(dict.fromkeys(tok))[:3]

        slug = r.get('slug') or ''
        
        card = Card(
            title=title,
            city_locality=city_local,
            bhk=bhk,
            price=price_fmt,
            project_name=r.get('projectName',''),
            possession_status=r.get('possession_status','Unknown'),
            amenities=amenities_list,
            cta=f"/project/{slug}" if slug else "#"
        )
        cards.append(card)
    return cards

def summarize_results(df: pd.DataFrame, filters: Dict[str, Optional[Any]], expanded: bool = False) -> str:
    """Generate summary text for search results."""
    n = len(df)
    parts: List[str] = []

    if n == 0:
        parts.append("No properties matched your search criteria.")
        if any(filters.values()):
            parts.append("Try adjusting your filters for more results.")
        return ' '.join(parts)

    parts.append(f"Found {n} {'property' if n == 1 else 'properties'}.")

    applied_filters = [f"{k.replace('_', ' ').title()}: {v}" for k, v in filters.items() if v is not None]
    if applied_filters:
        parts.append(f"Filters: {', '.join(applied_filters)}.")

    if 'possession_status' in df.columns:
        counts = df['possession_status'].value_counts().to_dict()
        ready = counts.get('Ready', 0)
        uc = counts.get('Under Construction', 0)
        if ready:
            parts.append(f"{ready} ready-to-move.")
        if uc:
            parts.append(f"{uc} under construction.")
    
    if 'parsed_locality' in df.columns and not df['parsed_locality'].empty:
        top_local = df['parsed_locality'].dropna().value_counts().head(3).index.tolist()
        if top_local:
            parts.append(f"Top areas: {', '.join(top_local)}.")
    
    if 'price_num' in df.columns and df['price_num'].notna().any():
        pr = df['price_num'].dropna()
        mn = pr.min()
        mx = pr.max()
        
        def format_price(value):
            if value >= 10_000_000:
                return f"₹{value/10_000_000:.2f} Cr"
            elif value >= 100_000:
                return f"₹{value/100_000:.2f} L"
            else:
                return f"₹{value:,.0f}"

        parts.append(f"Price range: {format_price(mn)} – {format_price(mx)}.")

    if expanded:
        parts.append("Expanded search to show more results.")
        
    return ' '.join(parts)

# Initialize LLM
llm = None
llm_chat_chain = None

if GOOGLE_API_KEY:
    try:
        llm = ChatGoogleGenerativeAI(
            model="gemini-1.5-flash", 
            temperature=0.3, 
            google_api_key=GOOGLE_API_KEY
        )
        llm_chat_prompt = ChatPromptTemplate.from_messages([
            ("system", """You are a helpful property search assistant.
            For specific property searches, help users refine their query.
            For general real estate questions, provide concise, helpful information.
            Keep responses brief and actionable.
            """),
            ("human", "{query}")
        ])
        llm_chat_chain = llm_chat_prompt | llm | StrOutputParser()
        logger.info("LLM initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize LLM: {e}")

# API Endpoints
@app.get("/", response_model=HealthResponse)
async def health_check():
    """Health check endpoint."""
    return HealthResponse(
        status="healthy",
        message="Property Search API is running",
        data_loaded=not DATA.empty,
        total_records=len(DATA),
        llm_enabled=llm is not None,
        timestamp=datetime.utcnow().isoformat()
    )

@app.post('/search', response_model=SearchResponse)
async def search(query_in: QueryIn):
    """Search for properties based on natural language query."""
    try:
        logger.info(f"Search query: {query_in.query}")
        
        if DATA.empty:
            if not llm_chat_chain:
                raise HTTPException(
                    status_code=503, 
                    detail="Service temporarily unavailable. Data not loaded."
                )
            
            llm_response = await llm_chat_chain.ainvoke({
                "query": query_in.query + " (Note: Property data is currently unavailable.)"
            })
            return SearchResponse(
                summary="Property listings are currently unavailable.",
                cards=[],
                filters={},
                llm_response=llm_response,
                response_type='llm_chat'
            )

        filters = parse_filters_from_text(query_in.query)
        logger.info(f"Extracted filters: {filters}")

        df = DATA.copy()
        initial_filters_applied = False

        # Apply filters
        if filters.get('city') and 'parsed_city' in df.columns:
            df = df[df['parsed_city'].str.contains(filters['city'], case=False, na=False)]
            initial_filters_applied = True
        if filters.get('locality') and 'parsed_locality' in df.columns:
            df = df[df['parsed_locality'].str.contains(filters['locality'], case=False, na=False)]
            initial_filters_applied = True
        if filters.get('bhk') and 'customBHK' in df.columns:
            df = df[df['customBHK'].str.contains(filters['bhk'], case=False, na=False)]
            initial_filters_applied = True
        if filters.get('budget') and 'price_num' in df.columns:
            df = df[df['price_num'].notna() & (df['price_num'] <= filters['budget'])]
            initial_filters_applied = True
        if filters.get('possession') and 'possession_status' in df.columns:
            df = df[df['possession_status'].str.contains(filters['possession'], case=False, na=False)]
            initial_filters_applied = True
        if filters.get('project_name') and 'projectName' in df.columns:
            df = df[df['projectName'].str.contains(filters['project_name'], case=False, na=False)]
            initial_filters_applied = True

        logger.info(f"Filtered results: {len(df)} properties")

        # Expand search if no results
        expanded = False
        if df.shape[0] == 0 and initial_filters_applied:
            expanded = True
            df = DATA.copy()
            
            # Apply only broad filters
            if filters.get('city') and 'parsed_city' in df.columns:
                df = df[df['parsed_city'].str.contains(filters['city'], case=False, na=False)]
            if filters.get('bhk') and 'customBHK' in df.columns:
                df = df[df['customBHK'].str.contains(filters['bhk'], case=False, na=False)]

        # Return results or LLM response
        if df.shape[0] > 0 and (initial_filters_applied or expanded):
            summary = summarize_results(df, filters, expanded=expanded)
            cards = build_cards(df, top_k=query_in.top_k)
            return SearchResponse(
                summary=summary, 
                cards=cards, 
                filters=filters, 
                response_type='search_results'
            )
        else:
            if not llm_chat_chain:
                return SearchResponse(
                    summary=f"No properties found matching '{query_in.query}'.",
                    cards=[],
                    filters=filters,
                    response_type='no_results'
                )

            llm_response = await llm_chat_chain.ainvoke({"query": query_in.query})
            return SearchResponse(
                summary=f"No properties found matching your criteria.",
                cards=[],
                filters=filters,
                llm_response=llm_response,
                response_type='llm_chat'
            )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Search error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Search failed. Please try again.")

# Startup event
@app.on_event("startup")
async def startup_event():
    """Load data on startup."""
    global DATA
    try:
        DATA = load_data()
        logger.info("Application startup complete")
    except Exception as e:
        logger.error(f"Failed to load data on startup: {e}")
        # Don't fail startup, allow app to run with empty data

# Main entry point
if __name__ == '__main__':
    uvicorn.run(
        "app:app",
        host='0.0.0.0',
        port=PORT,
        log_level="info",
        access_log=True
    )