from papers.fetchers.openalex_fetcher import fetch_openalex_papers
from papers.fetchers.semantic_scholar_fetcher import fetch_semantic_scholar_papers

FETCHERS = {
    'openalex': fetch_openalex_papers,
    'semantic_scholar': fetch_semantic_scholar_papers,
}
