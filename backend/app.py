from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import pandas as pd
import re
import os
from typing import List, Optional, Dict, Any, Union
import uvicorn

# LangChain Imports
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.runnables import RunnablePassthrough

# --- Configuration for Gemini ---
# IMPORTANT: Set your Google API key as an environment variable
# For example, in your terminal before running the app:
# export GOOGLE_API_KEY="YOUR_API_KEY_HERE"
# Or, if you're using a .env file (needs `python-dotenv`):
# from dotenv import load_dotenv
# load_dotenv() # Call this at the very beginning
# GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
# If you don't set it, LangChain/Gemini will look for it in the environment
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")

if not GOOGLE_API_KEY:
    print("WARNING: GOOGLE_API_KEY environment variable not set. LLM features may not work.")
BASE_DIR = os.path.dirname(os.path.abspath(__file__))



app = FastAPI(title='Property Chat + Search')

class QueryIn(BaseModel):
    query: str
    top_k: Optional[int] = 10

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
    # Added for LLM responses
    llm_response: Optional[str] = None
    response_type: str # 'search_results' or 'llm_chat'
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_DIR = os.path.join(BASE_DIR, "data")

PROJECT_CSV = os.path.join(CSV_DIR, "projects.csv")
CONFIG_CSV = os.path.join(CSV_DIR, "ProjectConfiguration.csv")
VARIANT_CSV = os.path.join(CSV_DIR, "ProjectConfigurationVariant.csv")

def load_data() -> pd.DataFrame:
    """Loads and merges data from various CSVs, then enriches it."""
    # These variables (PROJECT_CSV, CONFIG_CSV, VARIANT_CSV) are already defined globally
    # and we are only *reading* them here in the try block, so no 'global' keyword needed initially.
    try:
        global CSV_DIR, PROJECT_CSV, CONFIG_CSV, VARIANT_CSV
        PROJECT_CSV = "data\projects.csv"
        CONFIG_CSV = "data\ProjectConfiguration.csv"
        VARIANT_CSV = "data\ProjectConfigurationVariant.csv"
        proj = pd.read_csv(PROJECT_CSV, low_memory=False)
        config = pd.read_csv(CONFIG_CSV, low_memory=False)
        variant = pd.read_csv(VARIANT_CSV, low_memory=False)
    except FileNotFoundError as e:
        # Check alternative path if initial fails
        # Assuming `BASE_DIR` is correct, and we're looking for 'data' inside 'backend'
        alt_csv_dir = os.path.join(BASE_DIR, 'data')
        project_csv_alt = os.path.join(alt_csv_dir, 'project.csv')
        
        if os.path.exists(project_csv_alt):
            # ONLY declare global here, right before re-assigning these global variables
            # This is where we want to change the module-level paths if the initial load failed.
            
            CSV_DIR = alt_csv_dir # Re-assign the global CSV_DIR
            PROJECT_CSV = project_csv_alt # Re-assign the global PROJECT_CSV
            CONFIG_CSV = os.path.join(CSV_DIR, 'ProjectConfiguration.csv') # Re-calculate using new global CSV_DIR
            VARIANT_CSV = os.path.join(CSV_DIR, 'ProjectConfigurationVariant.csv') # Re-calculate using new global CSV_DIR
            
            print(f"Attempting to load data from {CSV_DIR} due to initial failure.")
            proj = pd.read_csv(PROJECT_CSV, low_memory=False) # Now read with the new global paths
            config = pd.read_csv(CONFIG_CSV, low_memory=False)
            variant = pd.read_csv(VARIANT_CSV, low_memory=False)
        else:
            raise RuntimeError(f"Required CSV file not found: {e.filename}. Please ensure 'data' directory is correct and files exist in either parent/data or backend/data.") from e
    except Exception as e:
        raise RuntimeError(f"Error loading CSV files: {e}") from e

    # Clean column names by stripping whitespace
    proj.columns = [c.strip() for c in proj.columns]
    config.columns = [c.strip() for c in config.columns]
    variant.columns = [c.strip() for c in variant.columns]

    # Merge dataframes
    merged = variant.merge(config, left_on='configurationId', right_on='id', how='left', suffixes=('_var','_conf'))
    enriched = merged.merge(proj, left_on='projectId', right_on='id', how='left', suffixes=('_var','_proj'))

    def extract_city(slug: Optional[str]) -> Optional[str]:
        if pd.isna(slug) or not isinstance(slug, str): return None
        parts = slug.split('-')
        for p in reversed(parts[-5:]):
            if p.isalpha() and len(p) > 1:
                return p.title()
        for p in reversed(parts):
            if p.isalpha() and len(p) > 1:
                return p.title()
        return None

    enriched['slug'] = enriched['slug'].fillna('')
    enriched['parsed_city'] = enriched['slug'].apply(extract_city)

    def extract_locality(slug: Optional[str], city: Optional[str]) -> Optional[str]:
        if pd.isna(slug) or not isinstance(slug, str) or not city: return None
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

    enriched['parsed_locality'] = enriched.apply(lambda r: extract_locality(str(r['slug']), r['parsed_city']), axis=1)

    def to_price_num(x: Any) -> Optional[float]:
        try:
            if pd.isna(x): return None
            if isinstance(x, (int, float)): return float(x)
            s = str(x).lower().replace(',', '').strip()
            m = re.search(r'([\d\.]+)', s)
            if m:
                return float(m.group(1))
        except (ValueError, TypeError):
            return None
        return None

    if 'price' in enriched.columns:
        enriched['price_num'] = enriched['price'].apply(to_price_num)
    else:
        enriched['price_num'] = None

    def possession_status(row: pd.Series) -> str:
        st = str(row.get('status','')).lower()
        pd_date = row.get('possessionDate', None)
        
        if pd_date and pd.notna(pd_date) and str(pd_date).strip() != '':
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

    return enriched

# Load data once at startup
try:
    DATA = load_data()
except RuntimeError as e:
    print(f"Failed to load initial data: {e}")
    DATA = pd.DataFrame()


def parse_budget(q: str) -> Optional[int]:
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
    m = re.search(r'(\d)\s*-?\s*bhk', q, flags=re.I)
    if m: return f"{m.group(1)}BHK"
    m2 = re.search(r'\b(1|2|3|4|5|6)\s+(?:bed|bedroom)', q, flags=re.I)
    if m2: return f"{m2.group(1)}BHK"
    return None

def parse_possession(q: str) -> Optional[str]:
    if re.search(r'ready|ready to move|rtm|possession:\s*now', q, flags=re.I):
        return 'Ready'
    if re.search(r'under construction|under-construction|off\s*plan|ongoing|possession in\s*\d{4}', q, flags=re.I):
        return 'Under Construction'
    return None

def parse_filters_from_text(q: str) -> Dict[str, Optional[Any]]:
    city: Optional[str] = None
    bhk: Optional[str] = None
    budget: Optional[int] = None
    possession: Optional[str] = None
    locality: Optional[str] = None
    project_name: Optional[str] = None

    token_pattern = re.findall(r"[A-Za-z0-9\.]+", q)
    token_lower = [t.lower() for t in token_pattern]

    cities_set = set(DATA['parsed_city'].dropna().str.lower().unique()) if 'parsed_city' in DATA.columns and not DATA.empty else set()
    localities_set = set(DATA['parsed_locality'].dropna().str.lower().unique()) if 'parsed_locality' in DATA.columns and not DATA.empty else set()
    project_names_set = set(DATA['projectName'].dropna().str.lower().unique()) if 'projectName' in DATA.columns and not DATA.empty else set()

    for t in token_lower[::-1]:
        if t in cities_set:
            city = t.title()
            break
            
    q_lower = q.lower()
    if 'parsed_locality' in DATA.columns:
        sorted_localities = sorted(list(localities_set), key=len, reverse=True)
        for loc in sorted_localities:
            if re.search(r'\b' + re.escape(loc) + r'\b', q_lower):
                locality = loc.title()
                break
    
    budget = parse_budget(q)
    bhk = parse_bhk(q)
    possession = parse_possession(q)

    if 'projectName' in DATA.columns:
        sorted_project_names = sorted(list(project_names_set), key=len, reverse=True)
        for p_name in sorted_project_names:
            if re.search(r'\b' + re.escape(p_name) + r'\b', q_lower):
                project_name = p_name.title()
                break

    return dict(city=city, bhk=bhk, budget=budget, possession=possession, locality=locality, project_name=project_name)

def build_cards(df: pd.DataFrame, top_k: int = 10) -> List[Card]: # Changed return type
    cards = []
    for _, r in df.head(top_k).iterrows():
        title = r.get('projectName','') or r.get('projectName_proj','') or '' 
        
        city_locality_parts = []
        if r.get('parsed_city'):
            city_locality_parts.append(str(r['parsed_city']))
        if r.get('parsed_locality'):
            city_locality_parts.append(str(r['parsed_locality']))
        city_local = ' • '.join(city_locality_parts)
        
        bhk = r.get('customBHK') or r.get('type') or ''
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
                price_fmt = 'Price not listed'
        
        amenities = r.get('amenities') if 'amenities' in r.index else r.get('aboutProperty','')
        amenities_list = []
        if isinstance(amenities, str) and amenities:
            tok = [w.title() for w in re.findall(r"[A-Za-z]+", amenities) if len(w) > 2]
            amenities_list = list(dict.fromkeys(tok))[:3]

        slug = r.get('slug') or ''
        
        c = {
            'title': title,
            'city_locality': city_local,
            'bhk': bhk,
            'price': price_fmt,
            'project_name': r.get('projectName',''),
            'possession_status': r.get('possession_status','Unknown'),
            'amenities': amenities_list,
            'cta': f"/project/{slug}"
        }
        cards.append(Card(**c)) # Instantiate Pydantic Card model
    return cards

def summarize_results(df: pd.DataFrame, filters: Dict[str, Optional[Any]], expanded: bool = False) -> str:
    n = len(df)
    parts: List[str] = []

    if n == 0:
        parts.append("No results matched the filters.")
        if any(filters.values()):
            parts.append("Try broadening your search criteria.")
        return ' '.join(parts)

    parts.append(f"Found {n} matching listings.")

    applied_filters = [f"{k.replace('_', ' ').title()}: {v}" for k, v in filters.items() if v is not None]
    if applied_filters:
        parts.append(f"Applied filters: {', '.join(applied_filters)}.")

    if 'possession_status' in df.columns:
        counts = df['possession_status'].value_counts().to_dict()
        ready = counts.get('Ready', 0)
        uc = counts.get('Under Construction', 0)
        if ready:
            parts.append(f"{ready} are Ready-to-move.")
        if uc:
            parts.append(f"{uc} are Under Construction.")
    
    if 'parsed_locality' in df.columns and not df['parsed_locality'].empty:
        top_local = df['parsed_locality'].dropna().value_counts().head(3).index.tolist()
        if top_local:
            parts.append(f"Popular localities: {', '.join(top_local)}.")
    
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

        pr_fmt = f"{format_price(mn)} – {format_price(mx)}"
        parts.append(f"Price range: {pr_fmt}.")

    if expanded:
        parts.append("Some filters were relaxed to show more results.")
        
    return ' '.join(parts)


# --- LangChain Integration ---
# Initialize the LLM
llm = ChatGoogleGenerativeAI(model="gemini-1.5-flash", temperature=0.3, google_api_key=GOOGLE_API_KEY)

# Define the LLM Chain for general chat
# We'll use a prompt that helps it understand its role
llm_chat_prompt = ChatPromptTemplate.from_messages([
    ("system", """You are a helpful and friendly property assistant.
    If the user asks a specific property search query (e.g., "3BHK in Pune under 1 Crore"), prioritize using the search functionality by extracting filters.
    If the query is conversational or asks general knowledge questions about real estate or living, respond naturally.
    Do not make up property details; if you cannot find specific properties, state so.
    Keep your answers concise and informative.
    """),
    ("human", "{query}")
])

llm_chat_chain = llm_chat_prompt | llm | StrOutputParser()


@app.post('/search', response_model=SearchResponse) # Specify response_model
async def search(query_in: QueryIn):
    """API endpoint to search for properties based on a natural language query."""
    if DATA.empty:
        # If data is not loaded, we can still try to engage LLM for general queries
        if not GOOGLE_API_KEY:
            raise HTTPException(status_code=500, detail="Data not loaded and GOOGLE_API_KEY is not set. Cannot process query.")
        
        llm_response_text = await llm_chat_chain.ainvoke({"query": query_in.query + " (Note: Property data is currently unavailable, so please answer generally.)"})
        return SearchResponse(
            summary="Apologies, property listings are currently unavailable.",
            cards=[],
            filters={},
            llm_response=llm_response_text,
            response_type='llm_chat'
        )

    q = query_in.query
    top_k = query_in.top_k or 10
    
    filters = parse_filters_from_text(q)

    # Check if any significant filters were extracted
    has_filters = any(v is not None for v in filters.values())
    
    df = DATA.copy()

    initial_filters_applied = False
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
        
    expanded = False
    if df.shape[0] == 0 and initial_filters_applied:
        expanded = True
        df = DATA.copy()

        if filters.get('city') and 'parsed_city' in df.columns:
            df = df[df['parsed_city'].str.contains(filters['city'], case=False, na=False)]
        if filters.get('bhk') and 'customBHK' in df.columns:
            df = df[df['customBHK'].str.contains(filters['bhk'], case=False, na=False)]
        if filters.get('budget') and 'price_num' in df.columns:
            df = df[df['price_num'].notna() & (df['price_num'] <= filters['budget'])]
        if filters.get('possession') and 'possession_status' in df.columns:
            df = df[df['possession_status'].str.contains(filters['possession'], case=False, na=False)]
        # locality and project_name are intentionally skipped here if initial search failed

    # --- Decision Logic: Use LLM for chat or proceed with search results ---
    if df.shape[0] > 0 and (initial_filters_applied or expanded):
        # Found relevant search results based on filters
        summary = summarize_results(df, filters, expanded=expanded)
        cards = build_cards(df, top_k=top_k)
        return SearchResponse(summary=summary, cards=cards, filters=filters, response_type='search_results')
    else:
        # No concrete search results, or query wasn't a search query
        # Engage the LLM for a conversational response
        if not GOOGLE_API_KEY:
            # If no API key, cannot use LLM, return generic failure
            raise HTTPException(status_code=500, detail="No search results and GOOGLE_API_KEY is not set. Cannot provide LLM-powered response.")

        llm_response_text = await llm_chat_chain.ainvoke({"query": q})
        return SearchResponse(
            summary=f"I couldn't find specific properties matching '{q}' in our database. Perhaps you're looking for something else?",
            cards=[],
            filters=filters,
            llm_response=llm_response_text,
            response_type='llm_chat'
        )

if __name__ == '__main__':
    if not os.path.exists(CSV_DIR):
        print(f"Warning: Data directory '{CSV_DIR}' not found. Please create it and place CSVs inside.")
    
    # Check if GOOGLE_API_KEY is set when running directly
    if not GOOGLE_API_KEY:
        print("!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!")
        print("!!! WARNING: GOOGLE_API_KEY environment variable is NOT SET.      !!!")
        print("!!! LLM functionality will be disabled. Set it to enable AI chat. !!!")
        print("!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!")

    uvicorn.run(app, host='0.0.0.0', port=8000)