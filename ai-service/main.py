from fastapi.responses import JSONResponse
import time
# ─────────────────────────────────────────────
# This stops the default urllib request from
# conflicting with our requests library
# ─────────────────────────────────────────────
from fastapi import FastAPI, UploadFile, File, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from langchain_groq import ChatGroq
from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.documents import Document
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from dotenv import load_dotenv
from datetime import datetime, timedelta
import uvicorn
import joblib
import sponsor_boards
import visa_rules
import rules_kb
import profile_context
import scout
import coach_jobs
import coach_modes
import coach_router
import search_terms
import security
import sponsor_match
import threading
import tempfile
import os
import json
import pdfplumber
import requests as http_requests
import csv
import io
import re
from bs4 import BeautifulSoup

# Load all environment variables from .env file
load_dotenv()

# Create the FastAPI application
# Every route requires authentication and is rate limited (see security.py). The interactive API
# docs are hidden once authentication is on, so the route list is not published.
_docs = None if security.auth_enabled() else "/docs"
app = FastAPI(
    title="Arivo AI Service",
    version="1.0.0",
    dependencies=[Depends(security.require_auth), Depends(security.rate_limit)],
    docs_url=_docs,
    redoc_url=None,
    openapi_url="/openapi.json" if _docs else None,
)

# Job searches return many full descriptions, so compress responses
app.add_middleware(GZipMiddleware, minimum_size=1000)

# ─────────────────────────────────────────────
# CORS MIDDLEWARE
# Allows React frontend and Node backend to
# send requests to this Python service
# Without this — browser blocks all requests
# ─────────────────────────────────────────────
_default_origins = "http://localhost:5173,http://localhost:3000,https://arivo-ai-xi.vercel.app,https://arivo-ai.vercel.app"
_allowed_origins = [
    o.strip()
    for o in os.getenv("ALLOWED_ORIGINS", _default_origins).split(",")
    if o.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    # Sessions travel in the Authorization header, not cookies, so credentials are not needed
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Service-Key"],
    max_age=600,
)


@app.middleware("http")
async def limit_body_size(request: Request, call_next):
    # Refuse oversized bodies before they are read. Only the CV upload may be large.
    limit = 6_000_000 if request.url.path == "/extract-pdf" else 1_000_000
    try:
        too_big = int(request.headers.get("content-length", "0")) > limit
    except ValueError:
        too_big = True
    if too_big:
        from fastapi.responses import JSONResponse

        return JSONResponse({"detail": "Request too large"}, status_code=413)
    return await call_next(request)


# ─────────────────────────────────────────────
# LLM SETUP
# Groq hosts the models; if one fails, the next in the list takes over
# temperature=0.4 means fairly factual responses
# not too creative, not too robotic
# ─────────────────────────────────────────────
PRIMARY_MODEL = "openai/gpt-oss-120b"
BACKUP_MODEL = "openai/gpt-oss-20b"
# Groq counts free limits per model, so a third one keeps the coach answering when the first two run out.
# It is a Groq "preview" model and can be retired at short notice: check console.groq.com/docs/deprecations.
LAST_RESORT_MODEL = "qwen/qwen3.8-27b"

primary_llm = ChatGroq(model=PRIMARY_MODEL, temperature=0.4)
backup_llm = ChatGroq(model=BACKUP_MODEL, temperature=0.4)
# Reasoning off and hidden, so its thinking never ends up inside an answer or breaks JSON parsing
last_resort_llm = ChatGroq(
    model=LAST_RESORT_MODEL,
    temperature=0.4,
    reasoning_effort="none",
    reasoning_format="hidden",
)

# Tried in this order
CHAT_MODELS = (
    (PRIMARY_MODEL, primary_llm),
    (BACKUP_MODEL, backup_llm),
    (LAST_RESORT_MODEL, last_resort_llm),
)

# If the primary call fails (model retired, rate limit, outage),
# LangChain retries the same request on the next model.
llm = primary_llm.with_fallbacks([backup_llm, last_resort_llm])

# ─────────────────────────────────────────────
# RAG SETUP
# embeddings — converts text to vectors (numbers)
# vectorstore — ChromaDB stores and searches vectors
# retriever — searches ChromaDB for relevant docs
# ─────────────────────────────────────────────
# CPU only: the Apple MPS backend crashes when two searches embed at once
embeddings = HuggingFaceEmbeddings(
    model_name="all-MiniLM-L6-v2", model_kwargs={"device": "cpu"}
)
vectorstore = Chroma(persist_directory="./arivo_db", embedding_function=embeddings)
retriever = vectorstore.as_retriever(search_kwargs={"k": 3})

# Stores conversation history per user session
# Key = session_id, Value = list of messages
sessions = {}

# ─────────────────────────────────────────────
# SPONSOR CACHE
# We download the Home Office CSV once per day
# and cache it in memory so we dont download
# 9MB on every single search request
# ─────────────────────────────────────────────
sponsors_cache = None
sponsors_cache_date = None


# ─────────────────────────────────────────────
# LOAD HOME OFFICE SPONSOR LIST
# Downloads the official UK government CSV
# containing 120,000+ organisations licensed for the Skilled Worker route
# across every industry — tech, medical, law,
# finance, education, retail, everything
# Caches the result for the whole day
# ─────────────────────────────────────────────
def load_sponsors_quick():
    global sponsors_cache, sponsors_cache_date

    if sponsors_cache and sponsors_cache_date == datetime.now().strftime("%Y-%m-%d"):
        return sponsors_cache

    try:
        print("Loading Home Office sponsor list...")

        govuk_page = http_requests.get(
            "https://www.gov.uk/government/publications/register-of-licensed-sponsors-workers"
        )

        # Fixed: the government renamed the CSV to include a
        # "_Web_Register_-_YYYY-MM-DD" suffix. The old regex required
        # the filename to end exactly in "Worker_and_Temporary_Worker.csv",
        # which no longer matches — every load was silently failing and
        # returning an empty sponsor set. This now matches any .csv asset
        # on the page instead of a rigid filename, so future renames
        # don't quietly break this again.
        pattern = r'https://assets\.publishing\.service\.gov\.uk/media/[^"]+\.csv'
        matches = re.findall(pattern, govuk_page.text)

        if not matches:
            print("Could not find CSV URL — keeping previous cache if any")
            return sponsors_cache or set()

        csv_response = http_requests.get(matches[0])
        sponsors = set()
        content = csv_response.content.decode("utf-8", errors="ignore")
        reader = csv.DictReader(io.StringIO(content))

        for row in reader:
            # Only the Skilled Worker route lets an employer hire a graduate into a
            # job. The register also lists religious, sports, creative and charity
            # worker licences, which would wrongly show as "can sponsor".
            if row.get("Route", "").strip() != "Skilled Worker":
                continue
            org_name = row.get("Organisation Name", "").strip().lower()
            if org_name:
                sponsors.add(org_name)

        # Sanity check — the real register has 120,000+ entries. If
        # parsing produced far fewer, the column name or format
        # probably changed too. Don't let a broken parse silently
        # replace a good cache with an almost-empty one.
        if len(sponsors) < 10000:
            print(
                f"Suspiciously low sponsor count ({len(sponsors)}) — keeping previous cache"
            )
            return sponsors_cache or set()

        sponsors_cache = sponsors
        sponsors_cache_date = datetime.now().strftime("%Y-%m-%d")
        print(f"Loaded {len(sponsors):,} official sponsors")
        return sponsors

    except Exception as e:
        print(f"Sponsor load error: {e} — keeping previous cache if any")
        return sponsors_cache or set()


# ─────────────────────────────────────────────
# CHECK IF A COMPANY IS ON THE SKILLED WORKER REGISTER
# Checks the company name against the live
# Home Office register using the strict matcher
# in sponsor_match.py (no partial-name matches)
# ─────────────────────────────────────────────
# The matcher index is built once per register load (building it for ~122,000 names on every
# call would be far too slow). Holding the set itself, not just its id, stops a new set that
# happens to reuse the same id from being served a stale index.
_match_cache = {"set": None, "size": -1, "index": None}


def _sponsor_index(sponsors_set):
    if _match_cache["set"] is not sponsors_set or _match_cache["size"] != len(
        sponsors_set
    ):
        _match_cache.update(
            set=sponsors_set,
            size=len(sponsors_set),
            index=sponsor_match.build_index(sponsors_set),
        )
    return _match_cache["index"]


def is_sponsor(company_name, sponsors_set):
    # Strict matching: see sponsor_match.py for why the old "name contains a register entry"
    # rule was replaced (it flagged companies on tiny fragments such as "alt" inside "healthcare").
    if not sponsors_set:
        return False
    return sponsor_match.match(company_name, _sponsor_index(sponsors_set)) is not None


# ─────────────────────────────────────────────
# FETCH LIVE JOBS FROM ADZUNA
# Called only when ChromaDB doesnt have enough
# relevant results for the user query
# Fetches real current jobs for ANY role or field
# Checks each job against Home Office data
# ─────────────────────────────────────────────
def rescue_sponsor_via_reed(title, company, location="london"):
    # ─────────────────────────────────────────────
    # SPONSOR RESCUE VIA REED
    # Called only when Adzuna's display name failed to match the
    # register — e.g. "Trainline" vs the register's "Trainline.com
    # Ltd". Searches Reed for the same role, and if a close match is
    # found, hands back Reed's version of the company name so it can
    # be checked against the register too. Two sources, two chances
    # at the real legal name, before we honestly say "not confirmed."
    # ─────────────────────────────────────────────
    try:
        reed_key = os.getenv("REED_API_KEY")
        if not reed_key:
            return None

        url = "https://www.reed.co.uk/api/1.0/search"
        params = {
            "keywords": title,
            "locationName": location or "london",
            "resultsToTake": 5,
        }
        response = http_requests.get(
            url, params=params, auth=(reed_key, ""), timeout=15
        )
        if response.status_code != 200:
            return None

        results = response.json().get("results", [])
        title_low = title.lower()
        for r in results:
            reed_title = (r.get("jobTitle") or "").lower()
            # Loose title match — good enough since this only runs on
            # jobs that already failed the Adzuna-name check, low risk
            # of a false rescue on an unrelated role.
            if title_low[:20] in reed_title or reed_title[:20] in title_low:
                return r.get("employerName", "")
        return None

    except Exception as e:
        print(f"Reed rescue error: {e}")
        return None


def fetch_live_jobs(
    query,
    max_results=25,
    location="london",
    full_time=None,
    part_time=None,
    category=None,
):
    try:
        app_id = os.getenv("ADZUNA_APP_ID")
        api_key = os.getenv("ADZUNA_API_KEY")

        url = "https://api.adzuna.com/v1/api/jobs/gb/search/1"
        params = {
            "app_id": app_id,
            "app_key": api_key,
            "results_per_page": max_results,
            "what": query,
            "where": location or "london",
            "content-type": "application/json",
        }
        if full_time:
            params["full_time"] = 1
        if part_time:
            params["part_time"] = 1
        if category:
            params["category"] = category

        response = http_requests.get(url, params=params, timeout=15)

        if response.status_code != 200:
            print(f"Adzuna error: {response.status_code}")
            return []

        jobs = response.json().get("results", [])
        documents = []

        sponsors = load_sponsors_quick()

        for job in jobs:
            company = job.get("company", {}).get("display_name", "Unknown")
            title = job.get("title", "Unknown")
            job_location = job.get("location", {}).get(
                "display_name", location or "London"
            )
            salary_min = job.get("salary_min", 0)
            salary_max = job.get("salary_max", 0)
            salary_is_predicted = bool(job.get("salary_is_predicted", 0))
            raw_desc = job.get("description", "") or ""
            raw_desc = raw_desc.strip()
            if raw_desc.lower().startswith("description"):
                raw_desc = raw_desc[len("description") :].lstrip(" :–-")
            description = raw_desc[:300]
            if len(raw_desc) > 300:
                description = description.rsplit(" ", 1)[0].rstrip(".,;: ") + "…"
            description_full = raw_desc
            job_url = job.get("redirect_url", "")

            created = job.get("created", "")
            contract_time = job.get("contract_time", "")
            contract_type = job.get("contract_type", "")

            # Check against official Home Office data — try Adzuna's
            # name first, and if that fails, give Reed's name a shot
            # too before honestly calling it unconfirmed.
            visa_sponsor = is_sponsor(company, sponsors)
            sponsor_verified_via = "adzuna" if visa_sponsor else None

            if not visa_sponsor:
                reed_company = rescue_sponsor_via_reed(title, company, location)
                if reed_company and is_sponsor(reed_company, sponsors):
                    visa_sponsor = True
                    sponsor_verified_via = "reed_name_variant"

            if salary_min and salary_max:
                salary = f"£{int(salary_min):,} - £{int(salary_max):,}"
            elif salary_min:
                salary = f"£{int(salary_min):,}+"
            else:
                salary = "Salary not specified"

            blob = f"{title} {description}".lower()
            if "hybrid" in blob:
                work_mode = "hybrid"
            elif "remote" in blob or "work from home" in blob or "wfh" in blob:
                work_mode = "remote"
            else:
                work_mode = "onsite"

            doc = Document(
                page_content=f"{company} | {title} | {job_location} | {salary} | {'Official UK Skilled Worker visa sponsor' if visa_sponsor else 'Sponsorship not confirmed'} | {description}",
                metadata={
                    "company": company,
                    "title": title,
                    "location": job_location,
                    "salary": salary,
                    "salary_is_predicted": salary_is_predicted,
                    "visa_sponsor": visa_sponsor,
                    "sponsor_verified_via": sponsor_verified_via,
                    "url": job_url,
                    "source": "adzuna_live",
                    "fetched_at": datetime.now().strftime("%Y-%m-%d"),
                    "description": description,
                    "description_full": description_full,
                    "created": created,
                    "contract_time": contract_time,
                    "contract_type": contract_type,
                    "work_mode": work_mode,
                },
            )
            documents.append(doc)

        print(
            f"Fetched {len(documents)} live jobs from Adzuna for: {query} (location={location})"
        )
        return documents

    except Exception as e:
        print(f"Live fetch error: {e}")
        return []


def fetch_reed_jobs(query, max_results=25, location="london"):
    # ─────────────────────────────────────────────
    # SECOND LIVE SOURCE FOR SEARCH RESULTS — not just sponsor
    # rescue. Adzuna is an aggregator and doesn't carry everything;
    # blending in Reed's own listings means more real nursing,
    # teaching, and finance roles show up, not just more tech.
    # Duplicate postings across both sources get collapsed by the
    # existing company+title dedup in /jobs/search — no new logic
    # needed there.
    # ─────────────────────────────────────────────
    try:
        reed_key = os.getenv("REED_API_KEY")
        if not reed_key:
            return []

        url = "https://www.reed.co.uk/api/1.0/search"
        params = {
            "keywords": query,
            "locationName": location or "london",
            "resultsToTake": max_results,
        }
        response = http_requests.get(
            url, params=params, auth=(reed_key, ""), timeout=15
        )
        if response.status_code != 200:
            print(f"Reed error: {response.status_code}")
            return []

        results = response.json().get("results", [])
        sponsors = load_sponsors_quick()
        documents = []

        for job in results:
            company = job.get("employerName", "Unknown")
            title = job.get("jobTitle", "Unknown")
            job_location = job.get("locationName", location or "London")
            salary_min = job.get("minimumSalary")
            salary_max = job.get("maximumSalary")
            raw_desc_reed = job.get("jobDescription") or ""
            description = raw_desc_reed[:300]
            if len(raw_desc_reed) > 300:
                description = description.rsplit(" ", 1)[0].rstrip(".,;: ") + "…"
            description_full = raw_desc_reed  # Store complete text
            job_url = job.get("jobUrl", "")
            created = job.get("date", "")

            visa_sponsor = is_sponsor(company, sponsors)

            if salary_min and salary_max:
                salary = f"£{int(salary_min):,} - £{int(salary_max):,}"
            elif salary_min:
                salary = f"£{int(salary_min):,}+"
            else:
                salary = "Salary not specified"

            blob = f"{title} {description}".lower()
            if "hybrid" in blob:
                work_mode = "hybrid"
            elif "remote" in blob or "work from home" in blob or "wfh" in blob:
                work_mode = "remote"
            else:
                work_mode = "onsite"

            doc = Document(
                page_content=f"{company} | {title} | {job_location} | {salary} | {'Official UK Skilled Worker visa sponsor' if visa_sponsor else 'Sponsorship not confirmed'} | {description}",
                metadata={
                    "company": company,
                    "title": title,
                    "location": job_location,
                    "salary": salary,
                    "salary_is_predicted": False,
                    "visa_sponsor": visa_sponsor,
                    "sponsor_verified_via": "adzuna" if visa_sponsor else None,
                    "url": job_url,
                    "source": "reed_live",
                    "fetched_at": datetime.now().strftime("%Y-%m-%d"),
                    "description": description,
                    "description_full": description_full,
                    "created": created,
                    "contract_time": "",
                    "contract_type": "",
                    "work_mode": work_mode,
                },
            )
            documents.append(doc)

        print(f"Fetched {len(documents)} live jobs from Reed for: {query}")
        return documents

    except Exception as e:
        print(f"Reed fetch error: {e}")
        return []


# ─────────────────────────────────────────────
# HYBRID JOB SEARCH — the heart of Arivo AI
# This is what makes Arivo work for every student
# in every field — not just tech students
#
# Step 1 — Search ChromaDB first (fast, free)
# Step 2 — Extract clean job role from user message
# Step 3 — Fetch from Adzuna live if needed
# Step 4 — Store new results for next time
# Step 5 — Return the best results
# ─────────────────────────────────────────────


def hybrid_job_search(
    query, k=5, location="london", full_time=None, part_time=None, category=None, default_role=""
):
    # ─────────────────────────────────────────────
    # HYBRID SEARCH: Combine ChromaDB + Live APIs
    # 1. Search cached jobs (ChromaDB) — fast
    # 2. Fetch live jobs (Adzuna + Reed) — fresh
    # 3. Merge all sources — best coverage
    # ─────────────────────────────────────────────

    # Step 1 — Search ChromaDB with SCORES
    results_with_scores = vectorstore.similarity_search_with_score(query, k=10)

    chroma_results = []
    cutoff_date = datetime.now() - timedelta(days=30)

    for doc, score in results_with_scores:
        if score > 1.0:
            print(
                f"Skipping irrelevant result (score: {score:.2f}): {doc.metadata.get('title', '')}"
            )
            continue

        if not doc.metadata.get("company"):
            continue

        fetched_at = doc.metadata.get("fetched_at", "")
        if fetched_at:
            try:
                job_date = datetime.strptime(fetched_at, "%Y-%m-%d")
                if job_date > cutoff_date:
                    chroma_results.append(doc)
            except:
                chroma_results.append(doc)
        else:
            chroma_results.append(doc)

    print(f"ChromaDB returned {len(chroma_results)} relevant fresh results")

    # Step 2 — ALWAYS fetch live from Adzuna + Reed (regardless of ChromaDB results)
    # This ensures users get fresh, current jobs even if ChromaDB is limited
    print(f"Fetching live from Adzuna + Reed...")

    # "Find me jobs that sponsor" names no role, so the student's own target role is used
    no_role = f"\nIf the message names no job role or field, return: {default_role}\n" if default_role else ""

    extraction_prompt = f"""Extract just the job role or field from this message.
Return ONLY 1-3 words. Nothing else.

Examples:
"Find me teaching jobs in London" → teacher
"I am a nurse looking for work" → nurse
"ML engineer roles with visa" → machine learning engineer
"Find accounting jobs" → accountant
"I want to work in finance" → finance analyst
{no_role}
Message: {query}
Job role:"""

    try:
        # A plain job title goes straight through; only sentences cost a model request
        clean_query = search_terms.search_term(
            query, lambda _: llm.invoke(extraction_prompt).content, context=default_role
        )
        print(f"Search term: {clean_query}")
    except:
        clean_query = query
        print(f"Could not extract query, using original: {clean_query}")

    # Fetch from both APIs
    adzuna_jobs = fetch_live_jobs(
        clean_query,
        location=location,
        full_time=full_time,
        part_time=part_time,
        category=category,
    )
    reed_jobs = fetch_reed_jobs(clean_query, max_results=25, location=location)

    live_jobs = adzuna_jobs + reed_jobs

    # Jobs straight from verified sponsor employers come first. They are not stored
    # in the vector DB: they are refreshed from the employers' own boards instead.
    board_docs = []
    if not part_time:  # board feeds carry no reliable part-time flag
        try:
            found = sponsor_boards.search(
                sponsor_boards.ensure_fresh(load_sponsors_quick),
                clean_query,
                location,
                limit=60,
            )
            board_docs = [
                Document(page_content=f"{j['company']} | {j['title']}", metadata=j)
                for j in found
            ]
        except Exception as e:
            print(f"Sponsor boards error: {e}")
    print(f"Sponsor boards: {len(board_docs)} direct jobs")
    print(
        f"Fetched {len(adzuna_jobs)} Adzuna + {len(reed_jobs)} Reed = {len(live_jobs)} live jobs"
    )

    # Step 3 — Combine ChromaDB + Live results
    all_results = board_docs + chroma_results + live_jobs

    # Step 4 — Deduplicate by company + title
    seen = {}
    unique_results = []
    for job in all_results:
        key = f"{job.metadata.get('company', '').lower()}-{job.metadata.get('title', '').lower()}"
        if key not in seen:
            seen[key] = True
            unique_results.append(job)

    print(
        f"Merged ChromaDB + Live: {len(chroma_results)} + {len(live_jobs)} → {len(unique_results)} unique jobs"
    )

    # Step 5 — Store new live jobs for future searches
    if live_jobs:
        vectorstore.add_documents(live_jobs)

    return unique_results[:k]


# ─────────────────────────────────────────────
# REQUEST MODELS
# Pydantic models define exactly what data
# each endpoint expects to receive
# FastAPI validates automatically — no extra code
# ─────────────────────────────────────────────
class ChatRequest(BaseModel):
    message: str = Field(max_length=4000)
    session_id: str = Field("default", max_length=80)
    mode: str = Field("general", max_length=20)
    profile: dict | None = None  # summary of the student; profile_context.py decides what is used


class SkillGapRequest(BaseModel):
    skills: dict  # dictionary of skill name to 0 or 1


class CVRequest(BaseModel):
    cv_text: str = Field(max_length=60000)  # raw extracted text from CV


class SkillGapAnalyseRequest(BaseModel):
    user_skills: list = Field(max_length=100)  # skills from CV or manually entered
    target_role: str = Field(max_length=120)  # e.g. "ML Engineer", "Teacher", "Nurse"
    visa_only: bool = False  # focus only on Skilled Worker sponsor jobs


# ─────────────────────────────────────────────
# ENDPOINTS
# ─────────────────────────────────────────────


@app.get("/")
def health_check():
    # Simple check to confirm service is running
    return {
        "status": "Arivo AI Service is running",
        "auth": "on" if security.auth_enabled() else "off",
    }


# Health check: "/" only proves the server is up. This tests the parts
# that can fail while the server still says "running".
_llm_health = {"checked_at": 0.0, "result": None}
# Each check spends one request per model, and the free plan allows few a day, so reuse results for an hour
LLM_CHECK_SECONDS = 3600


def _check_model(model):
    try:
        model.invoke("Reply with the word ok")
        return "ok"
    except Exception as e:
        return f"error: {type(e).__name__}"


def _check_llms():
    now = time.time()
    if _llm_health["result"] and now - _llm_health["checked_at"] < LLM_CHECK_SECONDS:
        return _llm_health["result"]
    result = {
        "llm_primary": _check_model(primary_llm),
        "llm_backup": _check_model(backup_llm),
        "llm_last_resort": _check_model(last_resort_llm),
    }
    _llm_health.update(checked_at=now, result=result)
    return result


@app.get("/health")
def health():
    checks = dict(_check_llms())

    try:
        sponsors = load_sponsors_quick()
        checks["sponsor_list"] = f"ok ({len(sponsors)})" if sponsors else "error: empty"
    except Exception as e:
        checks["sponsor_list"] = f"error: {type(e).__name__}"

    try:
        checks["chromadb"] = f"ok ({vectorstore._collection.count()} docs)"
    except Exception as e:
        checks["chromadb"] = f"error: {type(e).__name__}"

    keys = ("GROQ_API_KEY", "ADZUNA_APP_ID", "ADZUNA_API_KEY", "REED_API_KEY")
    missing = [k for k in keys if not os.getenv(k)]
    checks["api_keys"] = "ok" if not missing else f"missing: {', '.join(missing)}"

    healthy = all(str(v).startswith("ok") for v in checks.values())
    return JSONResponse(
        status_code=200 if healthy else 503,
        content={"status": "healthy" if healthy else "degraded", "checks": checks},
    )


@app.post("/chat")
def chat(request: ChatRequest, http_request: Request):
    # A session belongs to the signed-in caller, so two people can never share or read each
    # other's conversation (the old shared "default" session did exactly that). The store and
    # each history are bounded, so one caller cannot grow memory without limit.
    caller = getattr(http_request.state, "caller", "anon")
    session_key = f"{caller}:{request.session_id}"
    if session_key not in sessions:
        if len(sessions) >= 2000:
            sessions.pop(next(iter(sessions)))  # drop the oldest session
        sessions[session_key] = []

    history = sessions[session_key]
    if len(history) > 40:
        del history[:-40]

    # Students rarely switch tabs, so the message decides when it clearly belongs to another mode
    request.mode = coach_router.route(request.mode, request.message)

    # Dynamic Prompts based on User Module Selection
    system_prompts = {
        "general": """You are Arivo, an elite AI career coach for international students in the UK. 
Be direct, confident, and highly strategic. Only mention vacancies that appear under JOB LISTINGS below: never make up a job, an employer or a link.
Answer the question that was asked, then stop. Keep it under 150 words unless they ask for a plan or for detail. Use short paragraphs or simple lists, never tables. Do not recommend a course, book or website by name unless it is given to you below.""",
        "localizer": coach_modes.LOCALIZER,
        "visa": """You are Arivo's guide to UK visa sponsorship for international students. You give general information, not immigration advice: you are not a regulated immigration adviser, and you say so briefly when someone asks what they should do about their own visa. For decisions that affect their visa, point them to gov.uk and their university's international student advice team.
Look at the SYSTEM ALERTS in the context below regarding the company's sponsor status.
If the employer IS on the Home Office register: say so, remind them that being on the register does not mean this particular role is sponsored, and suggest a polite, honest way to ask the employer whether the role can be sponsored. Always answer sponsorship questions on application forms truthfully.
If the employer is NOT confirmed on the register: say plainly that it could not be confirmed (the name may differ from the legal name), that an employer without a licence cannot sponsor, and suggest checking the register or asking the employer directly before investing time. Give specific, practical next steps rather than generic advice.""",
        "interview": coach_modes.INTERVIEW,
        "tone": """You are an expert in UK Corporate Culture and Communications. 
The user will provide an email, cover letter, or interview answer. 
Analyze it for: 1) Overly deferential/subservient language ("Respected Sir", "Kindly", "Do the needful"). 2) Passive voice. 3) Lack of directness. 
Rewrite the text to be polite, confident, and direct—the standard for the UK market. Explain exactly what you changed and why.""",
    }

    selected_prompt = system_prompts.get(request.mode, system_prompts["general"])
    context_data = ""

    # Checked UK rules (rules_kb.py) so figures and dates never come from the model's memory
    rules_block = ""
    if request.mode == "visa" or (request.mode == "general" and rules_kb.is_rules_question(request.message)):
        rules_block = rules_kb.rules_context()

    # What we know about this student, so they don't have to repeat it
    student = profile_context.clean(request.profile) if request.mode in profile_context.MODES else {}
    own_periods = profile_context.known_periods(student)
    visa_held = student.get("visa_type", "")
    about_student = profile_context.context(student)
    plan_rules = profile_context.plan_context(student, request.message) if request.mode == "general" else ""

    # Everything the student has typed in this chat: figures in it are theirs, any others are made up
    said = "\n".join([m.content for m in history if isinstance(m, HumanMessage)] + [request.message])
    last_reply = next((m.content for m in reversed(history) if isinstance(m, AIMessage)), "")
    hint = coach_modes.interview_hint(request.message, last_reply) if request.mode == "interview" else ""
    # A practice question may describe a made-up situation, so only advice, feedback and rewrites are checked
    check_figures = request.mode == "localizer" or (request.mode == "interview" and "PRACTISE" not in hint)
    found_jobs, job_query, place = [], None, "london"

    # THE VISA INTERCEPTOR: Automatically check the DB if using the Visa mode
    if request.mode == "visa":
        extract_prompt = f"""Extract ALL company names the user is asking about in this message.
Return ONLY a valid JSON list of strings. If no companies are mentioned, return an empty list [].
Do not include any other text.
Message: {request.message}"""

        try:
            raw_companies = llm.invoke(extract_prompt).content.strip()
            if raw_companies.startswith("```"):
                raw_companies = raw_companies.split("```")[1]
                if raw_companies.startswith("json"):
                    raw_companies = raw_companies[4:]

            companies = json.loads(raw_companies)

            if companies and len(companies) > 0:
                sponsors = load_sponsors_quick()
                alerts = []
                for comp in companies:
                    is_sponsored = is_sponsor(comp, sponsors)
                    if is_sponsored:
                        alerts.append(
                            f"- '{comp}': found on the Home Office register of licensed sponsors. "
                            "Say so, and that being listed does not mean this particular role is sponsored."
                        )
                    else:
                        alerts.append(
                            f"- '{comp}': no match found on the register. Say plainly it could not be confirmed, "
                            "that the legal name may differ from the brand name, and suggest searching the register "
                            "or asking the employer. Do not say the employer cannot sponsor."
                        )

                context_data = "\n\nSYSTEM ALERTS FROM HOME OFFICE DB:\n" + "\n".join(
                    alerts
                )
        except Exception as e:
            print(f"Visa extraction error: {e}")
            pass  # Fallback to standard prompt if extraction fails

    # Search for jobs only when the message asks for them. A failed search must not take the answer down.
    elif request.mode == "general":
        context_data = coach_jobs.NO_SEARCH
        previous = next((m.content for m in reversed(history) if isinstance(m, HumanMessage)), None)
        job_query = coach_jobs.job_request(request.message, previous)
        if job_query:
            if coach_jobs.only_jobs(job_query):
                rules_block, about_student = "", ""  # nothing to pad a job list with
            place = coach_jobs.city(job_query, (student.get("cities") or ["london"])[0].lower())
            try:
                docs = hybrid_job_search(
                    job_query, k=150, location=place, default_role=student.get("target_role", "")
                )
                found_jobs = [d.metadata for d in docs]
                context_data = coach_jobs.listings_context(found_jobs, place, job_query)
            except Exception as e:
                print(f"Chat job search failed, answering without listings: {e}")

    # Salaries quoted from listings must not be mistaken for unsourced visa rules
    listings = context_data if "JOB LISTINGS (" in context_data else ""

    final_system_prompt = (
        selected_prompt + rules_block + about_student + context_data + hint + plan_rules
    )

    def generate(system_text):
        """Ask each model in turn until one answers. Returns (answer, model name) so we always know who answered."""
        # Plain messages, not a prompt template: job listings and user text can contain { }, which a
        # template would treat as placeholders and crash on.
        messages = [SystemMessage(content=system_text), *history, HumanMessage(content=request.message)]
        last_error = None
        for name, model in CHAT_MODELS:
            try:
                return model.invoke(messages).content, name
            except Exception as e:  # rate limit, timeout, provider error
                last_error = e
                print(f"Chat: {name} failed ({type(e).__name__}: {str(e)[:200]})")
        raise RuntimeError(f"all models failed: {last_error}")

    try:
        response, used_model = generate(final_system_prompt)
        rules_check = "not_needed"

        def find_problems(text):
            if rules_block or listings:
                return rules_kb.answer_problems(text, own_periods, listings, visa_held)
            return rules_kb.harmful_advice(text, visa_held)  # every answer, whatever the question was

        # Checks with their own repair: no dumping visa rules on a CV rewrite or a plan
        repair = coach_modes.problems(request.mode, response, said) if check_figures else []
        if plan_rules:
            repair = profile_context.plan_problems(response)
        if repair:
            print(f"Chat answer check failed ({request.mode}, {used_model}): {len(repair)} problem(s)")
            response, used_model = generate(final_system_prompt + coach_modes.correction_note(repair))
            if check_figures and coach_modes.problems(request.mode, response, said):
                response = coach_modes.clean_up(request.mode, response, said)

        problems = find_problems(response)
        if rules_block or listings:
            rules_check = "passed"
        if problems:
            print(f"Chat rules check failed ({used_model}): {problems}")
            if listings and not rules_block:
                # Only jobs were asked for, and we can list those ourselves without another request
                response = coach_jobs.plain_answer(found_jobs, place, job_query)
                used_model, rules_check = "none", "fallback"
            else:
                # One retry with the reasons spelled out, then fall back to the checked rules themselves
                extra = "" if rules_block else rules_kb.rules_context()
                response, used_model = generate(final_system_prompt + extra + rules_kb.correction_note(problems))
                rules_check = "regenerated"
                if find_problems(response):
                    own_answer = profile_context.visa_time_answer(student, request.message)
                    if request.mode == "interview":
                        own_answer = coach_modes.sponsorship_answer(student, request.message)
                    response = own_answer or rules_kb.safe_answer(request.message)
                    used_model, rules_check = "none", "fallback"
    except RuntimeError as e:
        print(f"Chat unavailable: {e}")
        return JSONResponse(
            status_code=503,
            content={"detail": "The coach is busy right now. Please try again in a minute."},
        )

    if plan_rules and rules_check != "fallback":
        response = profile_context.standing(student) + response

    print(f"Chat answered: mode={request.mode} model={used_model} rules_check={rules_check}")

    # Save this exchange to memory
    history.append(HumanMessage(content=request.message))
    history.append(AIMessage(content=response))

    return {
        "response": response,
        "session_id": request.session_id,
        "model": used_model,
        "rules_check": rules_check,
        "mode": request.mode,
        "profile_used": bool(student),
        "searched_jobs": bool(listings),
    }


@app.post("/skill-gap")
def skill_gap(request: SkillGapRequest):
    # Load the pre-trained ML model from disk
    # We trained this in skill_gap.py — no retraining needed
    model = joblib.load("skill_gap_model.pkl")

    SKILLS = [
        "python",
        "javascript",
        "react",
        "node",
        "machine_learning",
        "deep_learning",
        "sql",
        "docker",
        "aws",
        "langchain",
        "nlp",
        "pytorch",
    ]

    # Convert skills dict to ordered array
    # Order must match exactly how the model was trained
    vector = [request.skills.get(skill, 0) for skill in SKILLS]

    # Predict readiness score — returns a number 0 to 100
    score = model.predict([vector])[0]

    # Find which skills are missing — value is 0
    missing = [s for s in SKILLS if request.skills.get(s, 0) == 0]

    return {
        "readiness_score": round(score),
        "missing_skills": missing,
        "total_skills": len(SKILLS),
        "skills_present": sum(vector),
    }


@app.post("/extract-skills")
def extract_skills(request: CVRequest):
    # ─────────────────────────────────────────────
    # AI POWERED SKILL EXTRACTION
    # We send the entire CV text to Groq
    # Groq reads it like a human recruiter would
    # and identifies every skill regardless of field
    # Works for tech, medical, law, finance, anything
    # ─────────────────────────────────────────────
    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                """You are an expert CV analyser.

Your job is to extract every skill from the CV text provided.

Include ALL of the following if present:
- Technical skills and tools
- Programming languages and frameworks
- Soft skills and interpersonal skills
- Domain knowledge and industry expertise
- Certifications and qualifications
- Software and platforms
- Languages spoken

Return ONLY a valid JSON array of strings.
No explanation. No extra text. Just the JSON array.

Example output:
["Python", "React", "Team Leadership", "Financial Modelling", "French"]
""",
            ),
            ("human", "Extract all skills from this CV:\n\n{cv_text}"),
        ]
    )

    chain = prompt | llm | StrOutputParser()
    response = chain.invoke({"cv_text": request.cv_text})

    try:
        cleaned = response.strip()
        # Remove markdown code blocks if Groq added them
        if cleaned.startswith("```"):
            cleaned = cleaned.split("```")[1]
            if cleaned.startswith("json"):
                cleaned = cleaned[4:]
        skills = json.loads(cleaned)
    except:
        # If JSON parsing fails — return empty list
        skills = []

    return {"skills": skills, "count": len(skills)}


@app.post("/extract-pdf")
async def extract_pdf(file: UploadFile = File(...)):
    # ─────────────────────────────────────────────
    # PDF TEXT EXTRACTION using pdfplumber
    # pdfplumber is the most reliable Python PDF
    # library — handles complex CV layouts perfectly
    # We save to temp file, extract text, then delete
    # ─────────────────────────────────────────────

    # Save uploaded PDF to a temporary file
    # We need a file path for pdfplumber to read
    content = await file.read(5_000_001)
    if len(content) > 5_000_000:
        raise HTTPException(
            status_code=413, detail="That file is too large (5 MB maximum)"
        )
    if not content.startswith(b"%PDF-"):  # the type the client reports can be faked
        raise HTTPException(status_code=400, detail="That file isn't a valid PDF")
    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
        tmp.write(content)
        tmp_path = tmp.name

    try:
        text = ""
        with pdfplumber.open(tmp_path) as pdf:
            # Capped so a crafted file cannot tie the service up: 20 pages, 60,000 characters
            for page in pdf.pages[:20]:
                # extract_text() returns None for image-based pages
                # "or empty string" handles that gracefully
                text += page.extract_text() or ""
                if len(text) > 60000:
                    break
            text = text[:60000]

        print(f"PDF extracted: {len(text)} characters from {len(pdf.pages)} pages")

        return {"text": text, "pages": len(pdf.pages), "characters": len(text)}

    finally:
        # Always delete temp file — never leave files behind
        os.unlink(tmp_path)


# ─────────────────────────────────────────────
# ATS READINESS ANALYSER
# Honest checks for what ATS systems + recruiters
# actually look at. Most checks are pure Python
# (fast, free, deterministic). Only the judgment
# check (action verbs) uses Groq.
# ─────────────────────────────────────────────
class ATSRequest(BaseModel):
    cv_text: str = Field(max_length=60000)
    job_description: str = Field(max_length=30000)


# ── CHECK 1: Parse-ability ───────────────────
# WHY: If pdfplumber pulled almost no text, the CV is
# likely a scanned image or graphic-heavy. ATS reads
# TEXT, not pictures. No text = invisible to ATS.
def check_parseability(cv):
    chars = len(cv.strip())
    if chars > 600:
        return 20, "pass", "Your CV is text-based and fully readable by ATS."
    elif chars > 200:
        return (
            13,
            "warn",
            "Readable, but quite short. Make sure all content is selectable text, not images.",
        )
    else:
        return (
            4,
            "fail",
            "Very little readable text found. If your CV is a scanned image, ATS cannot read it — export it as a text-based PDF.",
        )


# ── CHECK 2: Standard sections ───────────────
# WHY: ATS looks for labelled sections to sort your
# info into its database. Missing headers = data lost.
def check_sections(cv):
    low = cv.lower()
    wanted = {
        "experience": ["experience", "employment", "work history"],
        "education": ["education", "academic", "qualifications"],
        "skills": ["skills", "technical skills", "competencies"],
    }
    found = []
    missing = []
    for name, variants in wanted.items():
        if any(v in low for v in variants):
            found.append(name)
        else:
            missing.append(name)
    score = round((len(found) / len(wanted)) * 15)
    if not missing:
        return score, "pass", "All key sections found: Experience, Education, Skills."
    return (
        score,
        "warn",
        f"Missing clearly-labelled section(s): {', '.join(missing)}. Add plain headers so ATS can sort your info.",
    )


# ── CHECK 3: Contact info ────────────────────
# WHY: If ATS can't find your email/phone, a recruiter
# literally cannot contact you even if you're shortlisted.
def check_contact(cv):
    email = re.search(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", cv)
    phone = re.search(r"(\+?\d[\d\s().-]{7,}\d)", cv)
    linkedin = "linkedin.com" in cv.lower()

    score = 0
    notes = []
    if email:
        score += 5
    else:
        notes.append("no email")
    if phone:
        score += 3
    else:
        notes.append("no phone number")
    if linkedin:
        score += 2
    else:
        notes.append("no LinkedIn")

    if score == 10:
        return 10, "pass", "Email, phone and LinkedIn all detected."
    return (
        score,
        "warn" if score >= 5 else "fail",
        f"Contact gaps: {', '.join(notes)}. Add these at the top in plain text.",
    )


# ── CHECK 4: Keyword match vs the job (Groq-powered) ──
# WHY: A dumb word-grab treats "passionate" and "responsibilities"
# as keywords — unfair scores, junk suggestions. Instead we ask
# Groq to pull the REAL skills/tools/requirements from the job
# (same trick as skill-gap), then match those against the CV.
# Result: fair score + genuinely useful missing-keyword list.
def check_keywords(cv, jd):
    cv_low = cv.lower()

    # Ask Groq for the real, concrete keywords a recruiter/ATS wants
    prompt = f"""Extract the concrete skills, tools, technologies, and hard
requirements from this job description. Only real, specific terms a recruiter
would search for (e.g. "Python", "AWS", "stakeholder management", "Agile").
NO generic filler ("passionate", "team player", "responsibilities", "looking").

Return ONLY a JSON array of 8-15 lowercase strings. No explanation.

Job description:
{jd[:2500]}"""

    keywords = []
    try:
        raw = llm.invoke(prompt).content.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        keywords = [k.lower().strip() for k in json.loads(raw) if k.strip()]
    except:
        keywords = []

    # Fallback: if Groq fails, use a light regex grab (still works)
    if not keywords:
        stop = {
            "and",
            "the",
            "for",
            "with",
            "you",
            "are",
            "our",
            "this",
            "that",
            "will",
            "have",
            "your",
            "from",
            "they",
            "their",
            "what",
            "who",
            "all",
            "any",
            "can",
            "able",
            "role",
            "work",
            "team",
            "job",
            "etc",
            "need",
            "want",
            "experience",
            "skills",
            "looking",
            "strong",
            "good",
            "essential",
        }
        raw = re.findall(r"[a-zA-Z][a-zA-Z+#]{3,}", jd.lower())
        keywords = sorted(set(w for w in raw if w not in stop))[:15]

    if not keywords:
        return 20, "pass", "No specific keywords to match.", []

    # Step 1 — cheap exact/substring match. Still correct for concrete
    # named tools — "python" either appears or it doesn't, no need to
    # spend an LLM call on that.
    present = [k for k in keywords if k in cv_low]
    missing_raw = [k for k in keywords if k not in cv_low]

    # Step 2 — semantic rescue, ONLY on what exact-matching missed.
    # A CV saying "managed 5 direct reports" genuinely satisfies a JD
    # asking for "led a team" — that's the same experience in different
    # words, not a real gap. Exact-string matching alone would wrongly
    # penalise a well-written CV for phrasing, which this app refuses
    # to do. Runs on the leftover set only, so most keywords still
    # resolve instantly via the cheap check above.
    missing = missing_raw
    if missing_raw:
        rescue_prompt = f"""A candidate's CV is being checked against a list of
job requirements. Some requirements didn't appear as exact text in the CV,
but the CV might express the same skill or responsibility in different words.

For each requirement below, check the CV text and decide: does the CV
genuinely demonstrate this, just phrased differently? Only say yes if it's
a real match in substance, not a stretch. Being strict matters — this app
never inflates a score.

Requirements to check: {json.dumps(missing_raw)}

CV text:
{cv[:3000]}

Return ONLY a JSON object mapping each requirement (exact string from the
list) to true or false. Example: {{"led a team": true, "kubernetes": false}}
No explanation, just the JSON object."""

        try:
            raw = llm.invoke(rescue_prompt).content.strip()
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            verdicts = json.loads(raw)
            missing = [k for k in missing_raw if not verdicts.get(k, False)]
            present = present + [k for k in missing_raw if verdicts.get(k, False)]
        except:
            # Rescue call failed for any reason — fall back to the exact
            # match result rather than guessing. Never silently invent a pass.
            missing = missing_raw

    match_ratio = len(present) / len(keywords)
    score = round(match_ratio * 20)

    if match_ratio >= 0.75:
        status = "pass"
        msg = f"Strong match — {len(present)} of {len(keywords)} requirements found, including skills expressed in different words."
    elif match_ratio >= 0.45:
        status = "warn"
        msg = f"Partial match — {len(present)} of {len(keywords)} requirements found. Real gaps below, not just phrasing."
    else:
        status = "fail"
        msg = f"Weak match — only {len(present)} of {len(keywords)} requirements found. Worth reviewing whether this role is the right target."

    return score, status, msg, missing


# ── CHECK 5: Formatting red flags ────────────
# WHY: ATS reads top-to-bottom, left-to-right. Tables
# and columns scramble that order. We can't see the PDF
# layout here, but weird spacing patterns in the
# extracted text hint at columns/tables.
def check_formatting(cv):
    issues = []
    # Many lines with big internal gaps = likely columns/tables
    lines = cv.split("\n")
    gappy = sum(1 for l in lines if re.search(r"\S {4,}\S", l))
    if gappy > len(lines) * 0.15 and len(lines) > 10:
        issues.append("possible multi-column or table layout (ATS may scramble this)")
    # Tabs often mean tables
    if cv.count("\t") > 5:
        issues.append(
            "tab characters suggest a table — flatten into single-column text"
        )

    if not issues:
        return (
            20,
            "pass",
            "No obvious formatting red flags. Looks like clean single-column text.",
        )
    score = 20 - (len(issues) * 6)
    return max(score, 5), "warn", "Formatting risks: " + "; ".join(issues) + "."


# ── CHECK 6: Action verbs + quantification (Groq) ──
# WHY: This needs JUDGMENT, not pattern-matching.
# Recruiters reward "Led a team of 5, cutting costs 20%"
# over "responsible for things". Only an LLM can judge this well.
def check_action_verbs(cv):
    prompt = f"""You are a CV reviewer. Look at this CV text and judge ONLY the
bullet points / experience descriptions.

Return ONLY valid JSON:
{{
  "score": <0-15 integer>,
  "status": "pass" | "warn" | "fail",
  "message": "<one short sentence of feedback>",
  "weak_examples": ["<up to 2 weak phrases found, or empty>"]
}}

Scoring guide:
- 12-15: strong action verbs AND quantified results (numbers, %, scale)
- 7-11: decent verbs but little quantification
- 0-6: passive/weak language ("responsible for", "duties included")

CV text:
{cv[:2500]}"""
    try:
        raw = llm.invoke(prompt).content.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        data = json.loads(raw)
        return (
            int(data.get("score", 7)),
            data.get("status", "warn"),
            data.get("message", ""),
            data.get("weak_examples", []),
        )
    except:
        return (
            7,
            "warn",
            "Could not fully analyse phrasing — aim for strong verbs and numbers.",
            [],
        )


# ── INTERNATIONAL STUDENT LENS (the hero feature) ──
# WHY: International students often format CVs to home-country
# norms — photo, DOB, nationality, marital status, "CV" title.
# These are NORMAL abroad but in the UK they: (1) break some ATS
# parsers, (2) trigger anti-discrimination filters (UK recruiters
# are trained to discard CVs with photos/personal data), and
# (3) signal "not familiar with UK norms". Nobody tells students
# this. We catch it automatically. This is Arivo's signature.
def check_international_lens(cv):
    low = cv.lower()
    flags = []

    # Date of birth / age
    if re.search(r"\b(date of birth|d\.?o\.?b\.?|born on)\b", low) or re.search(
        r"\b(age)\s*[:\-]?\s*\d{1,2}\b", low
    ):
        flags.append(
            {
                "issue": "Date of birth / age detected",
                "why": "UK CVs never include age or DOB. Recruiters must avoid age data by law — many discard CVs that show it.",
                "fix": "Delete your date of birth and age completely.",
            }
        )

    # Nationality / visa status line
    if re.search(r"\b(nationality|citizenship|passport|visa status)\b", low):
        flags.append(
            {
                "issue": "Nationality / passport details detected",
                "why": "UK CVs omit nationality. You only state 'Eligible to work in the UK' if relevant — never passport or citizenship details.",
                "fix": "Remove nationality and passport lines. If needed, add one line: 'Eligible to work in the UK with Skilled Worker sponsorship.'",
            }
        )

    # Marital status / gender / religion
    if re.search(
        r"\b(marital status|married|single|divorced|gender|sex|religion)\b", low
    ):
        flags.append(
            {
                "issue": "Personal details (marital status / gender / religion)",
                "why": "These are illegal for UK employers to consider. CVs that include them look unprofessional and risk being discarded.",
                "fix": "Delete marital status, gender, and religion entirely.",
            }
        )

    # "Curriculum Vitae" as a title header
    if re.search(r"\bcurriculum vitae\b", low):
        flags.append(
            {
                "issue": "'Curriculum Vitae' used as a title",
                "why": "UK CVs don't put 'Curriculum Vitae' or 'Resume' as a heading. The page should start with your name.",
                "fix": "Replace the 'Curriculum Vitae' header with just your full name.",
            }
        )

    # Photo (we can't see images, but these words hint at one)
    if re.search(r"\b(photo|photograph|passport size|passport-size)\b", low):
        flags.append(
            {
                "issue": "A photo may be included",
                "why": "UK CVs never include a photo. Many recruiters auto-reject CVs with photos to avoid bias claims.",
                "fix": "Remove any photo from your CV.",
            }
        )

    # Full home address (line with postal patterns common abroad)
    if re.search(r"\b(father'?s name|mother'?s name|parent'?s name)\b", low):
        flags.append(
            {
                "issue": "Parent / family details detected",
                "why": "Common on CVs in some countries, but never used in the UK and seen as unprofessional here.",
                "fix": "Remove all family/parent details.",
            }
        )

    # Build the verdict
    if not flags:
        return {
            "status": "clear",
            "headline": "No home-country CV conventions detected — your CV follows UK norms.",
            "flags": [],
        }
    return {
        "status": "flags_found",
        "headline": f"Found {len(flags)} thing(s) that are normal abroad but hurt you in the UK market.",
        "flags": flags,
    }


def generate_recruiter_notes(cv, jd, overall_score, missing_keywords, weak_bullets):
    # ─────────────────────────────────────────────
    # THE RECRUITER'S SIMULATED NOTES
    # Blunt, realistic first-scan impressions, grounded only in
    # legitimate resume-craft signals: dates/gaps, how clearly scale
    # and impact are quantified, generic vs specific phrasing, and how
    # directly the CV maps to the actual role. Explicitly never touches
    # anything protected-characteristic-adjacent — that's not what a
    # recruiter is legally or ethically evaluating, and it's not what
    # this feature is for.
    # ─────────────────────────────────────────────
    prompt = f"""You are a blunt, experienced tech recruiter who has screened
thousands of CVs. Write quick, honest internal notes after a 20-second scan
of this CV against a specific job — the kind of notes a recruiter jots to
themselves, not a polished summary for the candidate.

Base your notes ONLY on legitimate resume-craft signals: employment date
gaps or frequent short stints (perceived job-hopping), how clearly scale
and impact are quantified ("led a team" vs "led a team of 12, cut delivery
time 30%"), whether bullets read as generic/boilerplate vs specific, and
how directly the CV's experience maps to what this role actually asks for.

Never comment on name, age, gender, ethnicity, nationality, accent, photo,
or any protected characteristic — only on the craft and content of the
document itself, exactly how a professional recruiter should evaluate it.

Write 3-5 sentences, first-person, as if thinking out loud. Be direct,
including real criticism if warranted, but not needlessly harsh.

CV:
{cv[:2500]}

Job description:
{jd[:1500]}

Current ATS score: {overall_score}/100
Missing requirements: {", ".join(missing_keywords[:5]) if missing_keywords else "none major"}
"""
    try:
        return llm.invoke(prompt).content.strip()
    except Exception as e:
        print(f"Recruiter notes error: {e}")
        return "Couldn't generate recruiter notes this time — try analysing again."


@app.post("/ats/analyse")
def ats_analyse(request: ATSRequest):
    cv = request.cv_text
    jd = request.job_description

    # Run all six scored checks
    p_score, p_status, p_msg = check_parseability(cv)
    s_score, s_status, s_msg = check_sections(cv)
    c_score, c_status, c_msg = check_contact(cv)
    k_score, k_status, k_msg, missing_keywords = check_keywords(cv, jd)
    f_score, f_status, f_msg = check_formatting(cv)
    v_score, v_status, v_msg, weak_bullets = check_action_verbs(cv)

    # Run the International Student Lens (separate hero — not scored)
    international_lens = check_international_lens(cv)

    categories = [
        {
            "name": "Parse-ability",
            "score": p_score,
            "max": 20,
            "status": p_status,
            "detail": p_msg,
        },
        {
            "name": "Keyword Match",
            "score": k_score,
            "max": 20,
            "status": k_status,
            "detail": k_msg,
        },
        {
            "name": "Standard Sections",
            "score": s_score,
            "max": 15,
            "status": s_status,
            "detail": s_msg,
        },
        {
            "name": "Contact Info",
            "score": c_score,
            "max": 10,
            "status": c_status,
            "detail": c_msg,
        },
        {
            "name": "Formatting",
            "score": f_score,
            "max": 20,
            "status": f_status,
            "detail": f_msg,
        },
        {
            "name": "Action Verbs",
            "score": v_score,
            "max": 15,
            "status": v_status,
            "detail": v_msg,
        },
    ]

    overall = sum(c["score"] for c in categories)

    recruiter_notes = generate_recruiter_notes(
        cv, jd, overall, missing_keywords, weak_bullets
    )

    return {
        "overall_score": overall,
        "categories": categories,
        "missing_keywords": missing_keywords,
        "weak_bullets": weak_bullets,
        "international_lens": international_lens,
        "recruiter_notes": recruiter_notes,
    }


@app.get("/jobs/categories")
def get_job_categories():
    # ─────────────────────────────────────────────
    # Returns Adzuna's real, current category list so
    # the frontend Industry dropdown always matches valid
    # values — never a hardcoded guess that can silently
    # go stale and return zero results with no error.
    # ─────────────────────────────────────────────
    try:
        app_id = os.getenv("ADZUNA_APP_ID")
        api_key = os.getenv("ADZUNA_API_KEY")
        url = "https://api.adzuna.com/v1/api/jobs/gb/categories"
        params = {
            "app_id": app_id,
            "app_key": api_key,
            "content-type": "application/json",
        }
        response = http_requests.get(url, params=params, timeout=15)
        if response.status_code != 200:
            return {"categories": []}
        raw = response.json().get("results", [])
        categories = [
            {"tag": c.get("tag", ""), "label": c.get("label", "")}
            for c in raw
            if c.get("tag")
        ]
        return {"categories": categories}
    except Exception as e:
        print(f"Categories fetch error: {e}")
        return {"categories": []}


# ─────────────────────────────────────────────
# WEB SCRAPER FOR FULL JOB DESCRIPTIONS
# Fetches complete descriptions from Reed/Adzuna
# when the free API returns truncated text
# ─────────────────────────────────────────────
_SCRAPE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
}


def _html_to_text(fragment):
    # Job boards ship descriptions as HTML; keep line breaks so the ATS scanner
    # still sees bullets and sections.
    soup = BeautifulSoup(fragment, "html.parser")
    for br in soup.find_all("br"):
        br.replace_with("\n")
    for li in soup.find_all("li"):
        li.insert_before("\n- ")
    for block in soup.find_all(["p", "div", "h1", "h2", "h3", "h4", "ul", "ol"]):
        block.append("\n")
    text = soup.get_text()
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return "\n".join(line for line in lines if line).strip()


def _extract_job_description(html, selectors):
    soup = BeautifulSoup(html, "html.parser")

    # 1. schema.org JobPosting JSON-LD: structured and stable across redesigns
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "")
        except Exception:
            continue
        items = data if isinstance(data, list) else [data]
        for item in items:
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                desc = item.get("description")
                if desc:
                    text = _html_to_text(desc)
                    if len(text) > 200:
                        return text

    # 2. Site-specific containers, as a fallback
    for sel in selectors:
        node = soup.select_one(sel)
        if node:
            text = _html_to_text(str(node))
            if len(text) > 200:
                return text
    return None


def _scrape_description(url, selectors):
    try:
        # safe_get only allows https links to the job sites we read, re-checks every redirect,
        # and refuses private or internal addresses (see security.py)
        response = security.safe_get(url, headers=_SCRAPE_HEADERS, timeout=8)
        if response.status_code != 200:
            return None
        return _extract_job_description(response.text, selectors)
    except Exception as e:
        print(f"Description scraper error: {e}")
        return None


def _reed_description_by_id(job_id):
    # Official Reed job-details endpoint: complete description, no scraping
    try:
        reed_key = os.getenv("REED_API_KEY")
        if not reed_key:
            return None
        r = http_requests.get(
            f"https://www.reed.co.uk/api/1.0/jobs/{job_id}",
            auth=(reed_key, ""),
            timeout=10,
        )
        if r.status_code != 200:
            return None
        html = r.json().get("jobDescription") or ""
        text = _html_to_text(html) if html else ""
        return text if len(text) > 200 else None
    except Exception as e:
        print(f"Reed details API error: {e}")
        return None


def _norm_company(name):
    n = re.sub(r"[^a-z0-9 ]", " ", (name or "").lower())
    drop = {
        "ltd",
        "limited",
        "plc",
        "llp",
        "inc",
        "uk",
        "group",
        "the",
        "co",
        "company",
    }
    return " ".join(w for w in n.split() if w not in drop)


def _norm_title(title):
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", (title or "").lower()).split())


def find_reed_twin_description(title, company, location="london"):
    # The same vacancy is often posted on both boards. Strict match only:
    # same company AND same title, so we never hand back another job's text.
    try:
        reed_key = os.getenv("REED_API_KEY")
        if not reed_key or not title or not company:
            return None
        r = http_requests.get(
            "https://www.reed.co.uk/api/1.0/search",
            params={
                "keywords": title,
                "locationName": location or "london",
                "resultsToTake": 25,
            },
            auth=(reed_key, ""),
            timeout=10,
        )
        if r.status_code != 200:
            return None
        want_c, want_t = _norm_company(company), _norm_title(title)
        for job in r.json().get("results", []):
            if (
                _norm_company(job.get("employerName")) == want_c
                and _norm_title(job.get("jobTitle")) == want_t
            ):
                return _reed_description_by_id(job.get("jobId"))
        return None
    except Exception as e:
        print(f"Reed twin lookup error: {e}")
        return None


def scrape_reed_description(url):
    m = re.search(r"/(\d+)(?:[/?#]|$)", url or "")
    if m:
        text = _reed_description_by_id(m.group(1))
        if text:
            return text
    return _scrape_description(
        url,
        [
            '[data-testid="jobDescription"]',
            "div.job-description",
            '[itemprop="description"]',
        ],
    )


def scrape_adzuna_description(url):
    return _scrape_description(
        url,
        ["section.adp-body", "div.job-full-description", '[itemprop="description"]'],
    )


# ─────────────────────────────────────────────
# SCRAPE DESCRIPTION ENDPOINT
# Frontend calls this when user clicks "Scan CV"
# Returns full job description or empty string if fails
# ─────────────────────────────────────────────
class ScrapeRequest(BaseModel):
    url: str = Field(max_length=2000)
    source: str = Field(max_length=20)  # "reed" or "adzuna"
    title: str = Field("", max_length=200)
    company: str = Field("", max_length=200)
    location: str = Field("london", max_length=100)


@app.post("/jobs/scrape-description")
def scrape_description(request: ScrapeRequest):
    url = request.url
    source = request.source.lower()

    if not url:
        return {"description": "", "success": False}

    full_desc = None
    via = "page"

    if "reed" in source:
        full_desc = scrape_reed_description(url)
        via = "reed"
    elif "adzuna" in source:
        full_desc = scrape_adzuna_description(url)
        if not full_desc:
            # Adzuna blocks some links; try the same vacancy on Reed
            full_desc = find_reed_twin_description(
                request.title, request.company, request.location
            )
            via = "reed_match"

    if full_desc:
        return {"description": full_desc, "success": True, "via": via}
    else:
        return {"description": "", "success": False}


@app.get("/jobs/sponsor-boards/status")
def sponsor_boards_status():
    # How many direct employer jobs are loaded, from how many employers, and which boards
    # failed or fell off the register at the last refresh
    return sponsor_boards.status()


@app.on_event("startup")
def warm_sponsor_boards():
    # Load direct employer jobs in the background so the first search is not slow
    threading.Thread(
        target=lambda: sponsor_boards.ensure_fresh(load_sponsors_quick, wait=0),
        daemon=True,
    ).start()


@app.post("/scout/analyse")
def scout_analyse(request: dict):
    # The Sponsorship Scout's brain for one student. The backend sends the student's profile and
    # the roles it has already shown; this searches, reads each posting for sponsorship wording
    # and returns a short list with the evidence for every pick. Nothing is stored here.
    role = str(request.get("role") or "").strip()[:120]
    if not role:
        return {
            "picks": [],
            "skipped_no_sponsorship": 0,
            "considered": 0,
            "error": "No target role set",
        }
    body = {
        "query": role,
        "location": str(request.get("location") or "london")[:100],
        "visa_type": str(request.get("visa_type") or "")[:40],
    }
    if request.get("part_time"):
        body["part_time"] = True
    found = search_jobs(body)
    limit = max(1, min(int(request.get("limit") or 5), 10))
    skills = [str(x)[:60] for x in (request.get("skills") or [])[:100]]
    seen = [str(x)[:500] for x in (request.get("seen") or [])[:1000]]
    picks, skipped = scout.pick(
        found.get("jobs", []), role, skills, seen=seen, limit=limit
    )
    return {
        "picks": picks,
        "skipped_no_sponsorship": skipped,
        "considered": len(found.get("jobs", [])),
        "visa_rules": found.get("visa_rules"),
    }


@app.post("/jobs/search")
def search_jobs(request: dict):
    # ─────────────────────────────────────────────
    # DEDICATED JOB SEARCH ENDPOINT
    # Returns structured job data — not a chat response
    # Frontend can display clean job cards from this
    # Uses hybrid search — ChromaDB first, Adzuna live fallback
    # Works for every role in every field
    # Supports location, industry, employment type, and an
    # inferred remote/hybrid/on-site filter
    # ─────────────────────────────────────────────
    query = str(request.get("query", ""))[:200]
    if not query:
        return {"jobs": [], "count": 0}

    location = str(request.get("location") or "london")[:100]
    full_time = request.get("full_time")
    part_time = request.get("part_time")
    category = request.get("category") or None
    work_mode = request.get("work_mode") or None  # "remote" | "hybrid" | "onsite"

    # Run hybrid search with the query and filters
    docs = hybrid_job_search(
        query,
        k=80,
        location=location,
        full_time=full_time,
        part_time=part_time,
        category=category,
    )

    # Convert documents to structured job objects
    jobs = []
    for doc in docs:
        jobs.append(
            {
                "company": doc.metadata.get("company", "Unknown"),
                "title": doc.metadata.get("title", "Unknown"),
                "location": doc.metadata.get("location", "London"),
                "salary": doc.metadata.get("salary", "Not specified"),
                "salary_is_predicted": doc.metadata.get("salary_is_predicted", False),
                "visa_sponsor": doc.metadata.get("visa_sponsor", False),
                "url": doc.metadata.get("url", ""),
                "source": doc.metadata.get("source", "adzuna"),
                "fetched_at": doc.metadata.get("fetched_at", ""),
                "description": doc.metadata.get("description", ""),
                "description_full": doc.metadata.get("description_full", ""),
                "created": doc.metadata.get("created", ""),
                "contract_time": doc.metadata.get("contract_time", ""),
                "contract_type": doc.metadata.get("contract_type", ""),
                # Older cached docs won't have this — defaults to
                # "onsite" rather than crashing or showing blank.
                "work_mode": doc.metadata.get("work_mode", "onsite"),
                "sponsor_verified_via": doc.metadata.get("sponsor_verified_via"),
                # True when the job came straight from the employer's own job board
                "direct": doc.metadata.get("direct", False),
                "seniority": doc.metadata.get("seniority", ""),
            }
        )

    # Remove duplicate companies — keep best match only
    seen = set()
    unique_jobs = []
    for job in jobs:
        key = f"{job['company']}-{job['title']}"
        if key not in seen:
            seen.add(key)
            unique_jobs.append(job)

    # Post-filter by inferred work mode. Applied here rather than sent
    # to Adzuna, since Adzuna has no native remote/hybrid field.
    if work_mode in ("remote", "hybrid", "onsite"):
        unique_jobs = [j for j in unique_jobs if j.get("work_mode") == work_mode]

    # Compare each job's published salary with the Skilled Worker figures, for this student's
    # visa type. Information only: see visa_rules.py for what it can and cannot confirm.
    visa_type = str(request.get("visa_type") or "")[:40]
    for job in unique_jobs:
        job["salary_check"] = visa_rules.assess(
            job.get("salary", ""), visa_type, job.get("salary_is_predicted", False)
        )

    print(f"Job search for '{query}' returned {len(unique_jobs)} unique results")

    return {
        "jobs": unique_jobs,
        "count": len(unique_jobs),
        "query": query,
        "visa_rules": visa_rules.rules_summary(),
    }


class RecheckRequest(BaseModel):
    title: str = Field(max_length=200)
    company: str = Field(max_length=200)
    location: str = Field("london", max_length=100)


@app.post("/jobs/recheck")
def recheck_job(request: RecheckRequest):
    # ─────────────────────────────────────────────
    # LIVE RECHECK — upgrades the staleness warning from a guess
    # (based on how long ago it was fetched) to real evidence
    # (checked against Adzuna and Reed right now, this moment).
    # ─────────────────────────────────────────────
    title = request.title
    company = request.company
    location = request.location or "london"
    company_low = company.lower()

    found_adzuna = False
    try:
        app_id = os.getenv("ADZUNA_APP_ID")
        api_key = os.getenv("ADZUNA_API_KEY")
        url = "https://api.adzuna.com/v1/api/jobs/gb/search/1"
        params = {
            "app_id": app_id,
            "app_key": api_key,
            "results_per_page": 10,
            "what": title,
            "where": location,
            "content-type": "application/json",
        }
        resp = http_requests.get(url, params=params)
        if resp.status_code == 200:
            for r in resp.json().get("results", []):
                r_company = r.get("company", {}).get("display_name", "").lower()
                if company_low in r_company or r_company in company_low:
                    found_adzuna = True
                    break
    except Exception as e:
        print(f"Recheck Adzuna error: {e}")

    found_reed = False
    try:
        reed_key = os.getenv("REED_API_KEY")
        if reed_key:
            url = "https://www.reed.co.uk/api/1.0/search"
            params = {"keywords": title, "locationName": location, "resultsToTake": 10}
            resp = http_requests.get(url, params=params, auth=(reed_key, ""))
            if resp.status_code == 200:
                for r in resp.json().get("results", []):
                    r_company = (r.get("employerName") or "").lower()
                    if company_low in r_company or r_company in company_low:
                        found_reed = True
                        break
    except Exception as e:
        print(f"Recheck Reed error: {e}")

    still_live = found_adzuna or found_reed
    sources = [s for s, ok in [("Adzuna", found_adzuna), ("Reed", found_reed)] if ok]

    if still_live:
        message = f"Still listed on {' and '.join(sources)} as of right now."
    else:
        message = "No longer found on Adzuna or Reed — this role has likely been filled or removed."

    return {
        "still_live": still_live,
        "found_adzuna": found_adzuna,
        "found_reed": found_reed,
        "message": message,
    }


class CompanyRolesRequest(BaseModel):
    company: str = Field(max_length=200)
    exclude_title: str = Field("", max_length=200)
    location: str = Field("london", max_length=100)


@app.post("/jobs/company-roles")
def company_roles(request: CompanyRolesRequest):
    # ─────────────────────────────────────────────
    # OTHER ROLES AT THIS COMPANY — live, right now.
    # Powers a quick discovery section on a job's detail panel,
    # pulled from both Adzuna and Reed so one company's listings
    # aren't missed just because they only posted on one board.
    # ─────────────────────────────────────────────
    company = request.company
    exclude_title = (request.exclude_title or "").lower()
    location = request.location or "london"
    company_low = company.lower()
    roles = []
    seen_titles = set()

    try:
        app_id = os.getenv("ADZUNA_APP_ID")
        api_key = os.getenv("ADZUNA_API_KEY")
        url = "https://api.adzuna.com/v1/api/jobs/gb/search/1"
        params = {
            "app_id": app_id,
            "app_key": api_key,
            "results_per_page": 10,
            "what": company,
            "where": location,
            "content-type": "application/json",
        }
        resp = http_requests.get(url, params=params)
        if resp.status_code == 200:
            for r in resp.json().get("results", []):
                r_company = r.get("company", {}).get("display_name", "")
                r_title = r.get("title", "")
                if company_low in r_company.lower() or r_company.lower() in company_low:
                    if (
                        r_title.lower() != exclude_title
                        and r_title.lower() not in seen_titles
                    ):
                        seen_titles.add(r_title.lower())
                        roles.append(
                            {
                                "title": r_title,
                                "location": r.get("location", {}).get(
                                    "display_name", location
                                ),
                                "url": r.get("redirect_url", ""),
                                "source": "adzuna",
                            }
                        )
    except Exception as e:
        print(f"Company roles Adzuna error: {e}")

    try:
        reed_key = os.getenv("REED_API_KEY")
        if reed_key:
            url = "https://www.reed.co.uk/api/1.0/search"
            params = {
                "keywords": company,
                "locationName": location,
                "resultsToTake": 10,
            }
            resp = http_requests.get(url, params=params, auth=(reed_key, ""))
            if resp.status_code == 200:
                for r in resp.json().get("results", []):
                    r_company = r.get("employerName", "")
                    r_title = r.get("jobTitle", "")
                    if (
                        company_low in r_company.lower()
                        or r_company.lower() in company_low
                    ):
                        if (
                            r_title.lower() != exclude_title
                            and r_title.lower() not in seen_titles
                        ):
                            seen_titles.add(r_title.lower())
                            roles.append(
                                {
                                    "title": r_title,
                                    "location": r.get("locationName", location),
                                    "url": r.get("jobUrl", ""),
                                    "source": "reed",
                                }
                            )
    except Exception as e:
        print(f"Company roles Reed error: {e}")

    return {"roles": roles[:5], "count": len(roles[:5])}


@app.post("/skill-gap/analyse")
def analyse_skill_gap(request: SkillGapAnalyseRequest):
    # ─────────────────────────────────────────────
    # SMART SKILL GAP ANALYSER
    # Works for every role in every field
    # Not hardcoded — uses real job data from our DB
    #
    # Step 1 — Search real job listings for target role
    # Step 2 — Extract required skills from those jobs
    # Step 3 — Compare with user's actual skills
    # Step 4 — Return rich gap report with resources
    # ─────────────────────────────────────────────

    user_skills_lower = [s.lower() for s in request.user_skills]
    target_role = request.target_role

    # Step 1 — Get real job listings for this role
    # Uses hybrid search — ChromaDB first, Adzuna live fallback
    print(f"Analysing skill gap for: {target_role}")
    job_docs = hybrid_job_search(target_role, k=10)

    # Filter for visa sponsors only if requested
    if request.visa_only:
        job_docs = [d for d in job_docs if d.metadata.get("visa_sponsor", False)]
        print(f"Filtered to {len(job_docs)} visa sponsor jobs")

    if not job_docs:
        return {
            "error": "No job listings found for this role",
            "target_role": target_role,
        }

    # Step 2 — Ask Groq to extract required skills
    # Combines real job data WITH Groq's knowledge
    # for a comprehensive and specific skill list
    job_context = "\n".join([doc.page_content for doc in job_docs])

    extraction_prompt = f"""You are an expert UK career analyst with deep knowledge of the London job market.

Analyse these real job listings for {target_role} in London:
{job_context}

Combined with your knowledge of what {target_role} roles in London require in 2026,
provide a comprehensive skill analysis.

Return a JSON object with exactly this structure:
{{
    "required_skills": ["skill1", "skill2", ...],
    "nice_to_have": ["skill1", "skill2", ...],
    "total_jobs_analysed": {len(job_docs)}
}}

Rules:
- required_skills: 8-12 specific, concrete skills (e.g. "Python", "PyTorch", "SQL" not "engineering")
- nice_to_have: 4-6 additional skills that give an edge
- Be specific — write exact skill names not generic categories
- Focus on skills a hiring manager would actually look for
- Include both technical AND soft skills

Return ONLY the JSON. No explanation. No markdown."""

    response = llm.invoke(extraction_prompt).content.strip()

    # Parse the JSON response from Groq
    try:
        if response.startswith("```"):
            response = response.split("```")[1]
            if response.startswith("json"):
                response = response[4:]
        market_data = json.loads(response)
    except:
        market_data = {
            "required_skills": [],
            "nice_to_have": [],
            "total_jobs_analysed": len(job_docs),
        }

    required_skills = [s.lower() for s in market_data.get("required_skills", [])]
    nice_to_have = [s.lower() for s in market_data.get("nice_to_have", [])]

    # Step 3 — Compare user skills with market requirements
    # Uses fuzzy matching — "PyTorch" matches "pytorch"
    # "machine learning" matches "ML" etc
    matching_skills = []
    missing_required = []
    missing_nice = []

    for skill in required_skills:
        # Check if user has this skill — partial match
        has_skill = any(
            skill in user_skill.lower() or user_skill.lower() in skill
            for user_skill in request.user_skills
        )
        if has_skill:
            matching_skills.append(skill)
        else:
            missing_required.append(skill)

    for skill in nice_to_have:
        has_skill = any(
            skill in user_skill.lower() or user_skill.lower() in skill
            for user_skill in request.user_skills
        )
        if not has_skill:
            missing_nice.append(skill)

    # Step 4 — Calculate readiness score
    # Percentage of required skills the user already has
    if required_skills:
        score = round((len(matching_skills) / len(required_skills)) * 100)
    else:
        score = 50

    # Step 5 — Generate free learning resources
    # Only for top 5 missing required skills
    resources = {}
    if missing_required:
        resource_prompt = f"""For each of these skills needed for {target_role} in London,
suggest ONE completely free learning resource.

Skills: {", ".join(missing_required[:5])}

Return a JSON object where each key is the skill name and value has:
{{
    "resource": "name of free course or resource",
    "url": "actual working URL",
    "time": "estimated weeks to learn"
}}

Only suggest genuinely free resources — Coursera audit, YouTube, fast.ai, 
freeCodeCamp, official docs, Kaggle, etc.

Return ONLY the JSON. No explanation."""

        resource_response = llm.invoke(resource_prompt).content.strip()
        try:
            if resource_response.startswith("```"):
                resource_response = resource_response.split("```")[1]
                if resource_response.startswith("json"):
                    resource_response = resource_response[4:]
            resources = json.loads(resource_response)
        except:
            resources = {}

    # Collect visa sponsor companies from results
    visa_sponsors = [
        d.metadata.get("company", "")
        for d in job_docs
        if d.metadata.get("visa_sponsor", False)
    ]

    # Per-posting view for sponsor-listed employers: which of the user's
    # skills literally appear in that posting's text
    sponsor_roles = []
    for d in job_docs:
        if not d.metadata.get("visa_sponsor", False):
            continue
        text = f"{d.page_content or ''} {d.metadata.get('description_full', '') or ''}".lower()
        mentioned = [
            s
            for s in request.user_skills
            if isinstance(s, str) and s.strip() and s.strip().lower() in text
        ]
        sponsor_roles.append(
            {
                "title": d.metadata.get("title", ""),
                "company": d.metadata.get("company", ""),
                "location": d.metadata.get("location", ""),
                "url": d.metadata.get("url", ""),
                "skills_mentioned": mentioned,
                "text_chars": len(text),
            }
        )
    sponsor_roles.sort(key=lambda r: len(r["skills_mentioned"]), reverse=True)

    return {
        "target_role": target_role,
        "required_skills": required_skills,
        "sponsor_roles": sponsor_roles[:8],
        "readiness_score": score,
        "jobs_analysed": len(job_docs),
        "visa_sponsors_found": len(visa_sponsors),
        "visa_sponsor_companies": list(set(visa_sponsors))[:5],
        "matching_skills": matching_skills,
        "missing_required": missing_required,
        "missing_nice_to_have": missing_nice,
        "learning_resources": resources,
        "summary": f"You have {len(matching_skills)} of {len(required_skills)} required skills for {target_role} roles in London.",
    }


# ─────────────────────────────────────────────
# INTERVIEW PREP
# Questions come from the actual job text and the user's real skill gaps.
# Feedback is on the user's own written answer. Nothing is scored or
# promised: it is practice material, not a prediction.
# ─────────────────────────────────────────────
def _llm_json(prompt):
    raw = llm.invoke(prompt).content.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    return json.loads(raw)


class InterviewQuestionsRequest(BaseModel):
    job_title: str = Field(max_length=200)
    company: str = Field("", max_length=200)
    description: str = Field("", max_length=20000)
    user_skills: list = Field([], max_length=100)
    missing_skills: list = Field([], max_length=50)
    count: int = Field(8, ge=1, le=12)


@app.post("/interview/questions")
def interview_questions(request: InterviewQuestionsRequest):
    count = max(4, min(request.count, 12))
    company_part = f" at {request.company}" if request.company else ""
    desc = (request.description or "").strip()[:3500]
    basis = (
        f"Job description:\n{desc}"
        if desc
        else "No job description is available, so base questions on the job title only."
    )
    prompt = f"""You are an experienced UK hiring manager preparing interview questions
for the role "{request.job_title}"{company_part}.

{basis}

Candidate's skills: {", ".join(map(str, request.user_skills[:25])) or "not provided"}
Skills the role asks for that the candidate does NOT show: {", ".join(map(str, request.missing_skills[:10])) or "none identified"}

Write exactly {count} interview questions this candidate is likely to face:
- about half technical or role-specific, drawn from the description
- 2 that probe the missing skills honestly (how they would close the gap)
- 2 behavioural questions (answerable with the STAR method)
- 1 about motivation for this role or company

Return ONLY a JSON array. Each item:
{{"question": "...", "type": "technical" | "gap" | "behavioural" | "motivation",
  "why": "one sentence on what the interviewer is checking",
  "tip": "one sentence on how to structure a strong answer"}}"""
    try:
        items = _llm_json(prompt)
        questions = [
            {
                "question": str(i.get("question", "")).strip(),
                "type": i.get("type", "technical"),
                "why": str(i.get("why", "")).strip(),
                "tip": str(i.get("tip", "")).strip(),
            }
            for i in items
            if isinstance(i, dict) and i.get("question")
        ]
        return {"questions": questions[:count], "used_description": bool(desc)}
    except Exception as e:
        print(f"Interview questions error: {e}")
        return {"questions": [], "error": "Could not generate questions. Try again."}


_HEDGES = [
    "i think",
    "i guess",
    "maybe",
    "kind of",
    "sort of",
    "a bit",
    "a little",
    "probably",
    "hopefully",
    "not sure",
    "i just",
    "just a",
    "only a",
]


def answer_signals(answer):
    # Plain counts from the answer itself: nothing inferred, nothing scored
    words = re.findall(r"[A-Za-z']+", answer)
    low = [w.lower() for w in words]
    lowered = answer.lower()
    return {
        "words": len(words),
        "i_count": sum(
            1 for w in low if w in ("i", "i'm", "i've", "i'd", "i'll", "my", "me")
        ),
        "we_count": sum(
            1 for w in low if w in ("we", "we're", "we've", "we'd", "our", "us")
        ),
        "numbers": len(
            re.findall(
                r"£\s?\d[\d,.]*|\d[\d,.]*\s?%|\b\d+(?:[.,]\d+)?\b"
                r"|\b(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
                r"twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|"
                r"million|percent|per cent|double|triple|half)\b",
                answer,
                flags=re.I,
            )
        ),
        "hedges": [h for h in _HEDGES if h in lowered],
    }


class InterviewFeedbackRequest(BaseModel):
    question: str = Field(max_length=1000)
    answer: str = Field(max_length=8000)
    job_title: str = Field("", max_length=200)
    description: str = Field("", max_length=20000)


@app.post("/interview/feedback")
def interview_feedback(request: InterviewFeedbackRequest):
    answer = (request.answer or "").strip()
    if len(answer) < 20:
        return {
            "error": "Write a fuller answer first (at least a couple of sentences)."
        }
    desc = (request.description or "").strip()[:2000]
    desc_block = ("Job description excerpt:\n" + desc) if desc else ""
    signals = answer_signals(answer)
    prompt = f"""You are a direct, fair UK interviewer giving feedback on a practice answer.

Role: {request.job_title or "not specified"}
{desc_block}

Question: {request.question}

Candidate's answer:
{answer[:2500]}

Give honest, specific feedback on THIS answer only. Do not invent facts about the
candidate, and do not give a score or predict whether they would get the job.

Counts taken from the answer: {signals}

Also give a "uk_lens": 1-3 notes on how the answer reads to a UK interviewer, based
ONLY on the wording and the counts above. Look at: whether the candidate's own
contribution is clear (I vs we), whether results are concrete or quantified, whether
hedging softens strong points, and whether there is a specific example. Do NOT
comment on or assume anything about the candidate's nationality, accent or culture.

Return ONLY a JSON object:
{{"strengths": ["1-3 specific things done well"],
  "improvements": ["2-3 specific, actionable changes"],
  "uk_lens": [{{"point": "what the wording shows", "fix": "a concrete rewrite or change"}}],
  "stronger_opening": "a one or two sentence rewrite of how the answer could start. Use only facts the candidate gave and keep their own verbs (do not upgrade 'built' to 'led')"}}"""
    try:
        data = _llm_json(prompt)
        return {
            "strengths": [str(x) for x in data.get("strengths", [])][:3],
            "improvements": [str(x) for x in data.get("improvements", [])][:3],
            "stronger_opening": str(data.get("stronger_opening", "")).strip(),
            "uk_lens": [
                {
                    "point": str(i.get("point", "")).strip(),
                    "fix": str(i.get("fix", "")).strip(),
                }
                for i in data.get("uk_lens", [])
                if isinstance(i, dict) and i.get("point")
            ][:3],
            "signals": signals,
        }
    except Exception as e:
        print(f"Interview feedback error: {e}")
        return {"error": "Could not generate feedback. Try again."}


class InterviewPackRequest(BaseModel):
    job_title: str = Field(max_length=200)
    company: str = Field("", max_length=200)
    description: str = Field("", max_length=20000)


@app.post("/interview/pack")
def interview_pack(request: InterviewPackRequest):
    # Requirements and questions to ask, taken from the posting. No claims about
    # the company beyond what the job text itself says.
    desc = (request.description or "").strip()[:3500]
    if not desc:
        return {"error": "No job description available to build a pack from."}
    company_part = f" at {request.company}" if request.company else ""
    prompt = f"""Read this job description for "{request.job_title}"{company_part}.

{desc}

Return ONLY a JSON object:
{{"requirements": ["the 6 most important concrete requirements, each under 12 words, in the posting's own terms"],
  "questions_to_ask": ["5 thoughtful questions the candidate could ask the interviewer, specific to this role's responsibilities in the text. Do not assert any facts about the company that the text does not state."]}}"""
    try:
        data = _llm_json(prompt)
        return {
            "requirements": [
                str(x).strip() for x in data.get("requirements", []) if str(x).strip()
            ][:6],
            "questions_to_ask": [
                str(x).strip()
                for x in data.get("questions_to_ask", [])
                if str(x).strip()
            ][:5],
        }
    except Exception as e:
        print(f"Interview pack error: {e}")
        return {"error": "Could not build the pack. Try again."}


class CvQuestionsRequest(BaseModel):
    cv_text: str = Field(max_length=60000)
    job_title: str = Field("", max_length=200)
    company: str = Field("", max_length=200)
    description: str = Field("", max_length=20000)
    count: int = Field(4, ge=1, le=6)


def _norm(text):
    # Lower-case and collapse whitespace/punctuation so a quote still matches
    # after the CV's line breaks and bullet characters are stripped
    return re.sub(r"[^a-z0-9£%+#.]+", " ", str(text).lower()).strip()


def _ground_cv_questions(items, cv, count):
    # Keep a question only if the quote it cites really appears in the CV
    cv_norm = _norm(cv)
    questions = []
    for i in items if isinstance(items, list) else []:
        if not isinstance(i, dict):
            continue
        q = str(i.get("question", "")).strip()
        basis = str(i.get("cv_basis", "")).strip()
        if not q or len(_norm(basis).split()) < 3 or _norm(basis) not in cv_norm:
            continue
        questions.append(
            {
                "question": q,
                "type": "cv",
                "cv_basis": basis[:200],
                "why": str(i.get("why", "")).strip(),
                "tip": str(i.get("tip", "")).strip(),
            }
        )
    return questions[:count]


@app.post("/interview/cv-questions")
def interview_cv_questions(request: CvQuestionsRequest):
    # Questions an interviewer could ask from what the CV itself says. Every
    # question must carry a quote copied from the CV; any whose quote is not in
    # the CV is dropped, so nothing is built on claims the candidate never made.
    cv = (request.cv_text or "").strip()
    if len(cv) < 150:
        return {"error": "Your CV text is too short to draft questions from."}
    count = max(2, min(request.count, 6))
    cv_for_prompt = cv[:6000]
    role = request.job_title.strip()
    role_part = f' for the role "{role}"' if role else ""
    desc = (request.description or "").strip()[:1500]
    desc_block = f"\nJob description excerpt:\n{desc}\n" if desc else ""
    prompt = f"""You are an experienced UK interviewer reading a candidate's CV{role_part}.
{desc_block}
CV:
{cv_for_prompt}

Write exactly {count} interview questions that probe what THIS CV says. Choose the
parts an interviewer would most want to test: a project or achievement they would ask
the candidate to explain in depth, a number or result they would ask them to justify,
a skill listed with little evidence, or a gap or change in the timeline.

Rules:
- Each question must be about something actually written in the CV.
- "cv_basis" must be an EXACT quote copied from the CV above, between 4 and 25 words.
- Never ask about age, nationality, ethnicity, religion, family, health, marital status,
  or plans to have children. Only ask about work, study, projects and skills.
- Do not assume anything the CV does not state.

Return ONLY a JSON array. Each item:
{{"question": "...", "cv_basis": "exact quote from the CV",
  "why": "one sentence on what the interviewer is checking",
  "tip": "one sentence on how to structure a strong answer"}}"""
    try:
        items = _llm_json(prompt)
    except Exception as e:
        print(f"CV questions error: {e}")
        return {"error": "Could not draft questions from your CV. Try again."}

    questions = _ground_cv_questions(items, cv, count)
    return {
        "questions": questions,
        "dropped": (
            max(0, len(items) - len(questions)) if isinstance(items, list) else 0
        ),
    }


# ─────────────────────────────────────────────
# Always keep this at the very bottom
# This only runs when you execute main.py directly
# Not when uvicorn imports it
# ─────────────────────────────────────────────
if __name__ == "__main__":
    import os

    port = int(os.environ.get("PORT", 7860))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=False)
