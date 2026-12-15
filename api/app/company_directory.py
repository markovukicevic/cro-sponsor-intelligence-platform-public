"""Bounded cardiovascular company discovery and public-contact collection."""

import ipaddress
import json
import os
import re
import socket
import sys
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, build_opener

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.database import database_url
from app.http_safety import NoRedirect
from app.models import DirectoryCompany, Sponsor
from app.openrouter_search import MODEL, URL as OPENROUTER_URL
from app.profiles import ACTIVE_PROFILE

QUERIES = (
    "European cardiovascular medical device companies structural heart valves official company websites",
    "European heart failure and arrhythmia biotechnology companies official websites",
    "cardiovascular clinical stage biotech companies atrial fibrillation Europe official websites",
    "transcatheter mitral tricuspid valve companies Europe official websites",
    "European aortic valve and TAVR medical device companies official websites",
    "coronary artery disease interventional cardiology device companies Europe official websites",
    "cardiac rhythm management electrophysiology ablation companies official websites",
    "heart failure therapeutics biotech clinical stage companies Europe official websites",
    "vascular medicine peripheral arterial disease medical device companies official websites",
    "cardiovascular diagnostics cardiac imaging companies Europe official websites",
    "pulmonary hypertension cardiovascular biotech companies Europe official websites",
    "cardiac implant monitoring medical device companies Europe official websites",
)
MAX_SEARCH_COST_USD = 0.02
MAX_COMPANIES = 80
MAX_PAGE_BYTES = 800_000
PAGE_PATHS = ("/", "/about", "/about-us", "/contact", "/contact-us", "/pipeline")
CARDIO_TERMS = re.compile(r"cardiovascular|cardiology|cardiac|heart failure|heart valve|structural heart|atrial fibrillation|arrhythmia|tricuspid|mitral|aortic|electrophysiology", re.I)
COUNTRIES = ("United States", "United Kingdom", "Germany", "France", "Switzerland", "Denmark", "Sweden", "Norway", "Finland", "Netherlands", "Belgium", "Austria", "Italy", "Spain", "Ireland", "Israel", "Canada", "Australia", "China", "Japan", "South Korea", "India", "Poland", "Czech Republic", "Greece")
NON_BUSINESS_EMAIL = re.compile(r"^(?:askhr|patient_support|reimbursement|careers?|jobs?|privacy|webmaster|support)[@.]", re.I)


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta = {}
        self.text = []
        self.emails = []
        self.phones = []
        self.links = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag in ("script", "style"):
            self._skip += 1
        if tag == "meta" and values.get("content"):
            self.meta[values.get("property") or values.get("name")] = values["content"]
        if tag == "a":
            href = values.get("href", "")
            if href.startswith("mailto:"):
                self.emails.append(href[7:].split("?", 1)[0].strip())
            elif href.startswith("tel:"):
                self.phones.append(href[4:].strip())
            elif href.startswith("/"):
                self.links.append(href)

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip and data.strip():
            self.text.append(data.strip())


def safe_host(host):
    if not host or host == "localhost" or host.endswith(".local"):
        return False
    try:
        addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        return bool(addresses) and all(ipaddress.ip_address(row[4][0]).is_global for row in addresses)
    except (OSError, ValueError):
        return False


def official_url(raw):
    if not isinstance(raw, str):
        return None
    try:
        parts = urlsplit(raw)
        if parts.scheme != "https" or not parts.hostname or parts.username or parts.password or parts.port not in (None, 443):
            return None
    except ValueError:
        return None
    host = parts.hostname.lower()
    if host.startswith("www."):
        host = host[4:]
    if host in ("linkedin.com", "clinicaltrials.gov", "cordis.europa.eu", "wikipedia.org") or host.endswith((".gov", ".edu")):
        return None
    return host, f"https://{parts.hostname.lower()}/"


def fetch_page(url, domain):
    opener = build_opener(NoRedirect())
    for _ in range(3):
        parts = urlsplit(url)
        current = parts.hostname or ""
        if parts.scheme != "https" or current.removeprefix("www.") != domain or not safe_host(current):
            raise ValueError("Page left the official public domain")
        try:
            with opener.open(Request(url, headers={"User-Agent": "CRO Sponsor Intelligence Pilot/1.0"}), timeout=8) as response:
                if response.headers.get_content_type() != "text/html":
                    raise ValueError("Expected HTML")
                body = response.read(MAX_PAGE_BYTES + 1)
            if len(body) > MAX_PAGE_BYTES:
                raise ValueError("Page too large")
            page = Page()
            page.feed(body.decode("utf-8", errors="replace"))
            return url, page
        except HTTPError as error:
            if error.code not in (301, 302, 307, 308) or not error.headers.get("Location"):
                raise
            url = urljoin(url, error.headers["Location"])
    raise ValueError("Too many redirects")


def discover(query, key):
    payload = {
        "model": MODEL, "reasoning": {"effort": "low"}, "max_tokens": 1500,
        "max_tool_calls": 1, "usage": {"include": True},
        "tools": [{"type": "openrouter:web_search", "parameters": {"engine": "parallel", "mode": "fast", "max_uses": 1, "max_results": 10, "max_total_results": 10, "max_characters": 1000}}],
        "messages": [
            {"role": "system", "content": "Find cardiovascular biopharma or medical-device companies. Return only JSON: {\"companies\":[{\"name\":\"...\",\"website\":\"https://official-company-domain/\"}]}. List up to ten distinct companies with their own official website, no directories, universities, hospitals, CROs, or invented URLs."},
            {"role": "user", "content": query},
        ],
    }
    with build_opener().open(Request(OPENROUTER_URL, data=json.dumps(payload).encode(), headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"}), timeout=70) as response:
        result = json.load(response)
    choices = result.get("choices") or []
    if not choices or choices[0].get("finish_reason") != "stop":
        raise ValueError("Incomplete search response")
    content = (choices[0].get("message") or {}).get("content", "").strip()
    if content.startswith("```"):
        content = content.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    companies = json.loads(content).get("companies")
    usage = result.get("usage") or {}
    cost = usage.get("cost")
    requests = (usage.get("server_tool_use_details") or {}).get("web_search_requests")
    if not isinstance(companies, list) or not isinstance(cost, (int, float)) or not isinstance(requests, int) or requests < 1:
        raise ValueError("Unmetered or malformed search response")
    return companies[:10], float(cost), requests


def collect_company(name, website, query):
    selected = official_url(website)
    if not selected or not isinstance(name, str) or not (2 <= len(name.strip()) <= 300):
        return None
    domain, base = selected
    pages = []
    for path in PAGE_PATHS:
        try:
            pages.append(fetch_page(urljoin(base, path), domain))
        except (HTTPError, URLError, TimeoutError, ValueError, OSError):
            continue
    if not pages:
        return None
    text = " ".join(" ".join(page.text)[:6000] for _, page in pages)
    if not CARDIO_TERMS.search(text):
        return None
    homepage = pages[0]
    email = phone = country = address = None
    evidence = {"discovery_query": query, "website": homepage[0], "checked_pages": [url for url, _ in pages]}
    for url, page in pages:
        visible = " ".join(page.text)
        if not email:
            choices = [value for value in page.emails if re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value) and not NON_BUSINESS_EMAIL.search(value)]
            if choices:
                email = choices[0][:300]
                evidence["email"] = url
        if not phone:
            choices = [value for value in page.phones if 6 <= len(re.sub(r"\D", "", value)) <= 18]
            if choices:
                phone = choices[0][:100]
                evidence["phone"] = url
        if not country:
            location = re.search(r"\b(?:Headquarters|Head office|Headquartered in)\b\s*[:\-]?\s*(.{0,55})", visible, re.I)
            if location:
                for candidate in COUNTRIES:
                    if re.search(r"(?<!\w)" + re.escape(candidate) + r"(?!\w)", location.group(1), re.I):
                        country = candidate
                        evidence["country"] = url
                        break
        if not address:
            match = re.search(r"\b(?:Address|Headquarters|Head office)\b\s*[:\-]?\s*(.{12,150})", visible, re.I)
            if match and ("contact" in urlsplit(url).path.lower() or "headquarters" in match.group(0).lower()):
                candidate = re.split(r"\b(?:Message|Submit|Privacy|Follow us|Contact us|Menu|Navigation)\b", match.group(1), maxsplit=1, flags=re.I)[0].strip()
                if 12 <= len(candidate) <= 120 and re.search(r"\d", candidate):
                    address = candidate
                    evidence["address"] = url
    display = homepage[1].meta.get("og:site_name") or name.strip().split(" (")[0]
    if len(display) > 300:
        display = name.strip()
    return {"domain": domain, "name": display, "website_url": homepage[0], "country": country,
            "email": email, "phone": phone, "address": address, "sources": evidence}


def refresh_existing(engine):
    with Session(engine) as session:
        rows = session.execute(select(DirectoryCompany.name, DirectoryCompany.website_url, DirectoryCompany.sources)
                               .where(DirectoryCompany.profile_id == ACTIVE_PROFILE.id, DirectoryCompany.website_url.is_not(None))).all()
    saved = rejected = 0
    for name, website, sources in rows:
        data = collect_company(name, website, (sources or {}).get("discovery_query", ""))
        if not data:
            rejected += 1
            continue
        with Session(engine) as session:
            statement = insert(DirectoryCompany).values(profile_id=ACTIVE_PROFILE.id, **data)
            update = {key: getattr(statement.excluded, key) for key in ("name", "website_url", "country", "email", "phone", "address", "sources")}
            session.execute(statement.on_conflict_do_update(index_elements=["profile_id", "domain"], set_=update))
            session.commit()
        saved += 1
    return {"refreshed": saved, "unreachable": rejected, "web_search_requests": 0}


def enrich_locations(engine):
    """Use page text from official sites; no web search is called here."""
    key = os.getenv("OPENROUTER_GLM_API_KEY", "").strip()
    if not key:
        raise ValueError("OpenRouter key is not configured")
    with Session(engine) as session:
        rows = session.scalars(select(DirectoryCompany).where(
            DirectoryCompany.profile_id == ACTIVE_PROFILE.id,
            DirectoryCompany.website_url.is_not(None),
            or_(DirectoryCompany.country.is_(None), DirectoryCompany.address.is_(None)),
        ).order_by(DirectoryCompany.name).limit(80)).all()
        targets = [(row.id, row.domain, row.website_url, row.country, row.address) for row in rows]
    attempted = updated = 0
    cost = 0.0
    for row_id, domain, website, current_country, current_address in targets:
        if cost >= 0.02:
            break
        page_data = []
        for path in ("/contact", "/contact-us", "/about", "/about-us", "/"):
            try:
                url, page = fetch_page(urljoin(website, path), domain)
                page_data.append((url, " ".join(page.text)[:3500]))
            except (HTTPError, URLError, TimeoutError, ValueError, OSError):
                continue
        if not page_data:
            continue
        prompt = "\n".join(f"URL: {url}\nTEXT: {body}" for url, body in page_data)
        payload = {
            "model": MODEL, "reasoning": {"effort": "low"}, "max_tokens": 500, "usage": {"include": True},
            "messages": [
                {"role": "system", "content": "Extract the company's own headquarters country and postal address from its official pages. Return JSON only: {\"country\":string|null,\"address\":string|null,\"quote\":string|null,\"source_url\":string|null}. The quote must be an exact contiguous excerpt of source text supporting both non-null values, or set unsupported values null. Do not use investor, partner, customer or trial-site locations as the company's headquarters. A city in the company's own contact address may establish the country. Never invent an address."},
                {"role": "user", "content": prompt},
            ],
        }
        try:
            with build_opener().open(Request(OPENROUTER_URL, data=json.dumps(payload).encode(), headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"}), timeout=45) as response:
                result = json.load(response)
            usage = result.get("usage") or {}
            if isinstance(usage.get("cost"), (float, int)):
                cost += float(usage["cost"])
            content = (result.get("choices") or [{}])[0].get("message", {}).get("content", "")
            if content.startswith("```"):
                content = content.split("\n", 1)[1].rsplit("```", 1)[0].strip()
            value = json.loads(content)
            source = value.get("source_url")
            quote = value.get("quote")
            matching = next((body for url, body in page_data if url == source), None)
            attempted += 1
            if not isinstance(quote, str) or not matching or quote not in matching:
                continue
            country = value.get("country")
            address = value.get("address")
            if not isinstance(country, str) or country not in COUNTRIES:
                country = None
            if not isinstance(address, str) or not (10 <= len(address) <= 180):
                address = None
            if not country and not address:
                continue
            with Session(engine) as session:
                row = session.get(DirectoryCompany, row_id)
                sources = dict(row.sources or {})
                if country and not current_country:
                    row.country = country
                    sources["country"] = source
                    sources["country_quote"] = quote
                if address and not current_address:
                    row.address = address
                    sources["address"] = source
                    sources["address_quote"] = quote
                row.sources = sources
                session.commit()
            updated += 1
        except (HTTPError, URLError, TimeoutError, ValueError, KeyError, TypeError, IndexError):
            continue
    return {"targets": len(targets), "attempted": attempted, "updated": updated,
            "reported_model_cost_usd": round(cost, 8), "web_search_requests": 0}


def repair_directory(engine):
    fixed = 0
    with Session(engine) as session:
        rows = session.scalars(select(DirectoryCompany).where(DirectoryCompany.profile_id == ACTIVE_PROFILE.id)).all()
        for row in rows:
            if row.address and not row.country:
                location = row.address.casefold()
                country = next((name for name in COUNTRIES if name.casefold() in location), None)
                country = country or ("United Kingdom" if "england" in location else None)
                country = country or ("Denmark" if "copenhagen" in location else None)
                if country:
                    row.country = country
                    sources = dict(row.sources or {})
                    sources["country"] = sources.get("address", row.website_url)
                    sources["country_basis"] = "postal_address"
                    row.sources = sources
                    fixed += 1
            if row.email and NON_BUSINESS_EMAIL.search(row.email):
                row.email = None
                sources = dict(row.sources or {})
                sources.pop("email", None)
                row.sources = sources
                fixed += 1
            if row.domain == "bostonscientific.com" and row.name.startswith("www."):
                row.name = "Boston Scientific"
                fixed += 1
        duplicates = [row for row in rows if row.name == "Abbott"]
        if len(duplicates) == 2:
            keeper = next((row for row in duplicates if row.domain == "abbott.com"), None)
            other = next((row for row in duplicates if row.domain == "cardiovascular.abbott"), None)
            if keeper and other:
                sources = dict(keeper.sources or {})
                sources["alternate_website"] = other.website_url
                keeper.sources = sources
                session.delete(other)
                fixed += 1
        session.commit()
    return {"fields_or_duplicates_fixed": fixed}


def run(engine, lookup=discover):
    if ACTIVE_PROFILE.id != "cardiovascular":
        raise ValueError("Directory collection is currently limited to the cardiovascular profile")
    key = os.getenv("OPENROUTER_GLM_API_KEY", "").strip()
    if not key:
        raise ValueError("OpenRouter key is not configured")
    found = {}
    errors = []
    cost = 0.0
    requests = 0
    attempted_queries = 0
    for query in QUERIES:
        if cost >= MAX_SEARCH_COST_USD or requests >= 16:
            errors.append("Local search budget reached")
            break
        try:
            attempted_queries += 1
            companies, billed, used = lookup(query, key)
            cost += billed
            requests += used
            for company in companies:
                if not isinstance(company, dict):
                    continue
                selected = official_url(company.get("website"))
                if selected:
                    found.setdefault(selected[0], (company.get("name"), company.get("website"), query))
        except (HTTPError, URLError, TimeoutError, ValueError, KeyError, TypeError) as error:
            errors.append(type(error).__name__ if not isinstance(error, HTTPError) else f"HTTP {error.code}")
            break
    with Session(engine) as session:
        existing_rows = session.scalars(select(DirectoryCompany).where(DirectoryCompany.profile_id == ACTIVE_PROFILE.id)).all()
        existing = {row.domain for row in existing_rows if row.domain}
        existing.update(urlsplit(row.sources.get("alternate_website", "")).hostname or "" for row in existing_rows)
    candidates = [(name, website, query) for domain, (name, website, query) in found.items() if domain not in existing][:MAX_COMPANIES]
    saved = rejected = 0
    with ThreadPoolExecutor(max_workers=5) as pool:
      enriched = pool.map(lambda args: collect_company(*args), candidates)
      for data in enriched:
        if not data:
            rejected += 1
            continue
        with Session(engine) as session:
            registry_match = session.scalar(select(DirectoryCompany).where(
                DirectoryCompany.profile_id == ACTIVE_PROFILE.id,
                DirectoryCompany.domain.is_(None),
                func.lower(DirectoryCompany.name) == data["name"].casefold(),
            ).limit(1))
            if registry_match:
                registry_match.domain = data["domain"]
                registry_match.website_url = data["website_url"]
                registry_match.email = data["email"]
                registry_match.phone = data["phone"]
                registry_match.address = data["address"]
                registry_match.country = data["country"] or registry_match.country
                registry_match.sources = {**(registry_match.sources or {}), **data["sources"]}
                registry_match.origin = "official_website"
                session.commit()
                saved += 1
                continue
            statement = insert(DirectoryCompany).values(profile_id=ACTIVE_PROFILE.id, **data)
            update = {key: getattr(statement.excluded, key) for key in ("name", "website_url", "country", "email", "phone", "address", "sources")}
            session.execute(statement.on_conflict_do_update(index_elements=["profile_id", "domain"], set_=update))
            session.commit()
        saved += 1
    return {"profile_id": ACTIVE_PROFILE.id, "configured_search_queries": len(QUERIES), "attempted_search_queries": attempted_queries, "web_search_requests": requests,
            "reported_cost_usd": round(cost, 8), "distinct_domains": len(found), "saved": saved,
            "already_in_directory": len(found) - len(candidates), "rejected_or_unreachable": rejected, "errors": errors}


def browse(engine, q="", offset=0, limit=25):
    statement = select(DirectoryCompany).where(DirectoryCompany.profile_id == ACTIVE_PROFILE.id)
    if q:
        statement = statement.where(or_(DirectoryCompany.name.ilike(f"%{q}%"), DirectoryCompany.domain.ilike(f"%{q}%")))
    with Session(engine) as session:
        total = session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        rows = session.scalars(statement.order_by(DirectoryCompany.name, DirectoryCompany.id).offset(offset).limit(limit)).all()
        sponsors = {s.id: s for s in session.scalars(select(Sponsor).where(Sponsor.id.in_([r.sponsor_id for r in rows if r.sponsor_id])))} if ACTIVE_PROFILE.id == "diabetes" else {}
        if ACTIVE_PROFILE.id == "diabetes":
            from app.diabetes_atlas import buyer_screens
            screens = buyer_screens(session, list(sponsors))
        else:
            screens = {}
        return {"profile_id": ACTIVE_PROFILE.id, "total": total, "items": [
            {"id": str(row.id), "name": row.name, "domain": row.domain, "website_url": row.website_url,
             "country": (sponsors[row.sponsor_id].country if row.sponsor_id in sponsors and sponsors[row.sponsor_id].country and (not row.country or row.sources.get("country_basis") == "sponsor_estimate") else row.country), "email": row.email, "phone": row.phone, "address": row.address,
             "origin": row.origin, "sources": ({**row.sources, "country_basis": "sponsor_estimate"} if not row.country and row.sponsor_id in sponsors and (sponsors[row.sponsor_id].country_evidence or {}).get("basis") == "estimated" else row.sources),
             "diabetes_assessment": screens.get(row.sponsor_id, {"diabetes_study_linked": False, "buyer_fit": {"status": "needs_validation", "reasons": ["No linked program evidence has been assessed."]}}) if ACTIVE_PROFILE.id == "diabetes" else None} for row in rows]}


if __name__ == "__main__":
    from sqlalchemy import create_engine
    db = create_engine(database_url(), pool_pre_ping=True)
    action = repair_directory(db) if "--repair" in sys.argv else enrich_locations(db) if "--locations" in sys.argv else refresh_existing(db) if "--refresh-only" in sys.argv else run(db)
    print(json.dumps(action, indent=2))
