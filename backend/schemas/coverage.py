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


class StoryMemberItem(BaseModel):
    article: ArticleResponse
    is_primary: bool
    similarity: float
    title_similarity: float
    description_similarity: Optional[float] = None
    keyword_overlap: float
    relationship: str
    relationship_confidence: float
    is_deterministic_fact: bool
    evidence: List[str]
    wire_agency: Optional[str] = None


class StoryClusterV2(BaseModel):
    cluster_id: str
    canonical_title: str
    summary: str
    primary_article: ArticleResponse
    members: List[StoryMemberItem]
    publishers: List[str]
    total_article_count: int
    distinct_publisher_count: int
    identifiable_origin_count: int
    unknown_publisher_count: int
    suspected_syndicated_groups: List[Dict[str, Any]]
    first_observed_at: Optional[str] = None
    latest_observed_at: Optional[str] = None
    timeline: List[Dict[str, Any]]
    publisher_participation: List[Dict[str, Any]]
    explanation: str


class StoryIntelligenceResponse(BaseModel):
    items: List[StoryClusterV2]
    total: int
    page: int
    page_size: int


class TopicProfile(BaseModel):
    topic_id: str
    name: str
    normalized_slug: str
    keywords: List[str]
    entities: List[str]
    article_ids: List[str]
    story_cluster_ids: List[str]
    publishers: List[str]
    total_articles: int
    unique_story_count: int
    distinct_publishers: int
    first_observed_at: Optional[str] = None
    latest_observed_at: Optional[str] = None
    activity_timeline: List[Dict[str, Any]]
    publisher_timeline: List[Dict[str, Any]]
    spike_analysis: Dict[str, Any]
    emerging_status: str
    related_topics: List[Dict[str, Any]]


class TopicIntelligenceResponse(BaseModel):
    items: List[TopicProfile]
    total: int
    page: int
    page_size: int
    spikes: List[Dict[str, Any]]
    emerging_candidates: List[Dict[str, Any]]
    methodology: str


class CreateInvestigationRequest(BaseModel):
    source_type: str = "article"
    source_id: Optional[str] = None


class AdvancedInvestigationDossier(BaseModel):
    schema_version: str = "2.0"
    investigation_id: str
    source_type: str
    source_id: str
    created_at: str
    generated_at: str
    executive_overview: Dict[str, Any]
    story_context: Dict[str, Any]
    chronological_timeline: List[Dict[str, Any]]
    publisher_analysis: Dict[str, Any]
    evidence_and_fact_checks: Dict[str, Any]
    source_provenance: Dict[str, Any]
    topic_context: Dict[str, Any]
    ml_screening: Dict[str, Any]
    methodology_and_limitations: Dict[str, Any]
