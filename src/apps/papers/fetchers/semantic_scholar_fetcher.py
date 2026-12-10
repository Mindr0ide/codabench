import datetime
import os

import requests

from papers.fetchers.exceptions import PartialFetchError

SEMANTIC_SCHOLAR_API = "https://api.semanticscholar.org/graph/v1"
USER_AGENT = "Codabench/1.0 (https://www.codabench.org)"
REQUEST_TIMEOUT = 20  # seconds
PAGE_LIMIT = 500
MAX_PAGES = 20  # safety cap so pagination cannot loop forever
CITATION_FIELDS = "title,authors,venue,publicationDate,citationCount,externalIds,url,openAccessPdf"


def _extract_authors(paper):
    names = [
        auth['name'].strip()
        for auth in paper.get('authors') or []
        if auth and auth.get('name')
    ]
    return ', '.join(names)


def _extract_doi(paper):
    ext_ids = paper.get('externalIds') or {}
    doi = (ext_ids.get('DOI') or '').strip()
    if doi:
        return doi.removeprefix('https://doi.org/').strip().lower()
    # arXiv preprints have a canonical DataCite DOI matching OpenAlex's format
    arxiv_id = (ext_ids.get('ArXiv') or '').strip()
    if arxiv_id:
        return f"10.48550/arxiv.{arxiv_id.lower()}"
    return ''


def parse_semantic_scholar_paper(paper):
    if not paper:
        return None
    title = (paper.get('title') or '').strip()
    doi = _extract_doi(paper)
    # DOI is our unique key across sources; skip papers that don't have one
    if not title or not doi:
        return None

    raw_date = paper.get('publicationDate')
    oa_pdf = paper.get('openAccessPdf') or {}
    pdf_url = (oa_pdf.get('url') or '').strip()

    return {
        'doi': doi,
        'title': title,
        'authors': _extract_authors(paper),
        'venue': (paper.get('venue') or '').strip(),
        'publication_date': datetime.date.fromisoformat(raw_date[:10]) if raw_date else None,
        'citation_count': paper.get('citationCount') or 0,
        'url': (paper.get('url') or f"https://doi.org/{doi}").strip(),
        'pdf_url': pdf_url,
    }


def fetch_semantic_scholar_papers(doi):
    """
    Fetch all works citing the given DOI from the Semantic Scholar Graph API
    using offset pagination, and normalize them to the fields Paper needs.
    """
    session = requests.Session()
    headers = {'User-Agent': USER_AGENT}
    session.headers.update(headers)

    clean_doi = doi.removeprefix('https://doi.org/').strip()
    endpoint = f"{SEMANTIC_SCHOLAR_API}/paper/DOI:{clean_doi}/citations"

    papers = []
    offset = 0
    for _ in range(MAX_PAGES):
        try:
            resp = session.get(
                endpoint,
                params={
                    'fields': CITATION_FIELDS,
                    'limit': PAGE_LIMIT,
                    'offset': offset,
                },
                timeout=REQUEST_TIMEOUT,
            )
            resp.raise_for_status()
            payload = resp.json()
        except Exception as e:
            # Salvage already-fetched pages instead of discarding them on a mid-sync failure
            if papers:
                raise PartialFetchError(papers, e) from e
            raise

        results = payload.get('data') or []
        for entry in results:
            parsed = parse_semantic_scholar_paper((entry or {}).get('citingPaper'))
            if parsed:
                papers.append(parsed)

        next_offset = payload.get('next')
        if next_offset is None or next_offset <= offset or not results:
            break
        offset = next_offset

    return papers
