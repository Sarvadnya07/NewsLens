"""Pydantic schemas for Coverage Graph, Clustering, and Publishers."""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel

from backend.schemas.articles import ArticleResponse


class RelatedArticleItem(BaseModel):
    article: ArticleResponse
    similarity: float
    relationship: str


class CoverageCluster(BaseModel):
    primary_article: ArticleResponse
    related_articles: List[RelatedArticleItem]
    publishers: List[str]
    total_coverage_count: int


class GraphNode(BaseModel):
    id: str
    label: str
    type: str  # "article", "publisher", "wire_agency"
    cluster_id: Optional[str] = None
    data: Dict[str, Any] = {}


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    relationship: str
    weight: Optional[float] = 1.0


class CoverageGraphResponse(BaseModel):
    nodes: List[GraphNode]
    edges: List[GraphEdge]
    cluster_count: int
    article_count: int
    publisher_count: int


class InvestigationDossier(BaseModel):
    schema_version: str = "1.0"
    dossier: Dict[str, Any]
    investigation: Dict[str, Any]
    provenance: Dict[str, Any]
    fact_checks: List[Dict[str, Any]]
    fact_check_state: str
    ml_screening: Dict[str, Any]
    limitations: List[str]
    data_quality: Dict[str, Any]


class CoverageInvestigationResponse(BaseModel):
    investigation_id: str
    primary_article: ArticleResponse
    related_coverage: List[RelatedArticleItem]
    distinct_publishers: List[str]
    distinct_publishers_count: int
    total_coverage_count: int
    wire_attribution: Optional[str] = None
    provenance: Dict[str, Any]
    fact_checks: List[Dict[str, Any]]
    fact_check_state: str
    ml_screening: Dict[str, Any]
    graph: CoverageGraphResponse
    dossier_export: Dict[str, Any]
