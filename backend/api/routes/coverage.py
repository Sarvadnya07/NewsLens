"""Coverage clustering, syndication detection, and graph topology API routes."""

from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response

from backend.api.dependencies import get_news_service
from backend.schemas.articles import ArticleResponse
from backend.schemas.common import APIResponse
from backend.schemas.coverage import (
    AdvancedInvestigationDossier,
    CoverageCluster,
    CoverageGraphResponse,
    CoverageInvestigationResponse,
    CreateInvestigationRequest,
    GraphEdge,
    GraphNode,
    InvestigationDossier,
    RelatedArticleItem,
    StoryClusterV2,
    StoryIntelligenceResponse,
    StoryMemberItem,
    TopicIntelligenceResponse,
    TopicProfile,
)
from src.intelligence.dossier_engine import export_dossier_csv, export_dossier_pdf
from src.services.news_service import NewsLensService

router = APIRouter(prefix="/coverage", tags=["Coverage"])


@router.get("/clusters", response_model=APIResponse[List[CoverageCluster]])
def get_coverage_clusters(
    limit: int = Query(50, ge=5, le=100),
    service: NewsLensService = Depends(get_news_service),
):
    """Calculates multi-publisher story clusters and syndication networks."""
    articles = service.get_recent_articles(limit=limit)
    raw_clusters = service.analyze_coverage_clusters(articles)

    clusters = []
    for c in raw_clusters:
        pa = c["primary_article"]
        primary = ArticleResponse(
            id=pa.id,
            title=pa.title,
            url=pa.url,
            publisher=pa.publisher,
            published_at=pa.published_at,
            ingested_at=pa.ingested_at,
            source_type=pa.source_type,
            summary=pa.summary or "",
            language=pa.language,
            country=pa.country,
            query=pa.query,
        )

        related = []
        for r in c.get("related_articles", []):
            ra = r["article"]
            related.append(
                RelatedArticleItem(
                    article=ArticleResponse(
                        id=ra.id,
                        title=ra.title,
                        url=ra.url,
                        publisher=ra.publisher,
                        published_at=ra.published_at,
                        ingested_at=ra.ingested_at,
                        source_type=ra.source_type,
                        summary=ra.summary or "",
                        language=ra.language,
                        country=ra.country,
                        query=ra.query,
                    ),
                    similarity=float(r["similarity"]),
                    relationship=r["relationship"],
                )
            )

        clusters.append(
            CoverageCluster(
                primary_article=primary,
                related_articles=related,
                publishers=c.get("publishers", []),
                total_coverage_count=c.get("total_coverage_count", 1),
            )
        )

    return APIResponse(data=clusters)


@router.get("/graph", response_model=APIResponse[CoverageGraphResponse])
def get_coverage_graph(
    limit: int = Query(40, ge=10, le=100),
    service: NewsLensService = Depends(get_news_service),
):
    """Produces Cytoscape-compatible node and edge topology from real clustering data."""
    articles = service.get_recent_articles(limit=limit)
    raw_clusters = service.analyze_coverage_clusters(articles)

    nodes: List[GraphNode] = []
    edges: List[GraphEdge] = []
    seen_nodes = set()
    seen_publishers = set()

    for idx, cluster in enumerate(raw_clusters):
        cid = f"cluster_{idx}"
        pa = cluster["primary_article"]

        # Primary article node
        if pa.id not in seen_nodes:
            seen_nodes.add(pa.id)
            nodes.append(
                GraphNode(
                    id=pa.id,
                    label=pa.title[:45] + "..." if len(pa.title) > 45 else pa.title,
                    type="article",
                    cluster_id=cid,
                    data={"title": pa.title, "publisher": pa.publisher, "url": pa.url},
                )
            )

        # Publisher node
        pub_id = f"pub_{pa.publisher.replace(' ', '_').lower()}"
        if pub_id not in seen_nodes:
            seen_nodes.add(pub_id)
            seen_publishers.add(pa.publisher)
            nodes.append(
                GraphNode(
                    id=pub_id,
                    label=pa.publisher,
                    type="publisher",
                    cluster_id=cid,
                    data={"publisher": pa.publisher},
                )
            )
        edges.append(
            GraphEdge(
                id=f"{pa.id}_{pub_id}",
                source=pa.id,
                target=pub_id,
                relationship="published_by",
                weight=1.0,
            )
        )

        for rel in cluster.get("related_articles", []):
            ra = rel["article"]
            if ra.id not in seen_nodes:
                seen_nodes.add(ra.id)
                nodes.append(
                    GraphNode(
                        id=ra.id,
                        label=ra.title[:45] + "..." if len(ra.title) > 45 else ra.title,
                        type="article",
                        cluster_id=cid,
                        data={"title": ra.title, "publisher": ra.publisher, "url": ra.url},
                    )
                )

            # Article-to-article similarity edge
            edges.append(
                GraphEdge(
                    id=f"{pa.id}_{ra.id}",
                    source=pa.id,
                    target=ra.id,
                    relationship=rel["relationship"],
                    weight=float(rel["similarity"]),
                )
            )

    return APIResponse(
        data=CoverageGraphResponse(
            nodes=nodes,
            edges=edges,
            cluster_count=len(raw_clusters),
            article_count=len([n for n in nodes if n.type == "article"]),
            publisher_count=len(seen_publishers),
        )
    )


@router.get("/investigation", response_model=APIResponse[CoverageInvestigationResponse])
def get_coverage_investigation(
    article_id: Optional[str] = Query(None, description="Canonical article ID to investigate"),
    service: NewsLensService = Depends(get_news_service),
):
    """Compiles a complete OSINT investigation dossier for a specific article or case study."""
    inv = service.get_article_investigation(article_id=article_id)
    if not inv:
        raise HTTPException(status_code=404, detail="No suitable article found for investigation")

    pa = inv["primary_article"]
    primary = ArticleResponse(
        id=pa.id,
        title=pa.title,
        url=pa.url,
        publisher=pa.publisher,
        published_at=pa.published_at,
        ingested_at=pa.ingested_at,
        source_type=pa.source_type,
        summary=pa.summary or "",
        language=pa.language,
        country=pa.country,
        query=pa.query,
    )

    related = []
    for r in inv["related_coverage"]:
        ra = r["article"]
        related.append(
            RelatedArticleItem(
                article=ArticleResponse(
                    id=ra.id,
                    title=ra.title,
                    url=ra.url,
                    publisher=ra.publisher,
                    published_at=ra.published_at,
                    ingested_at=ra.ingested_at,
                    source_type=ra.source_type,
                    summary=ra.summary or "",
                    language=ra.language,
                    country=ra.country,
                    query=ra.query,
                ),
                similarity=float(r["similarity"]),
                relationship=r["relationship"],
            )
        )

    graph_nodes = [
        GraphNode(
            id=n["id"],
            label=n["label"],
            type=n["type"],
            cluster_id=n.get("cluster_id"),
            data=n.get("data", {}),
        )
        for n in inv["graph"]["nodes"]
    ]

    graph_edges = [
        GraphEdge(
            id=e["id"],
            source=e["source"],
            target=e["target"],
            relationship=e["relationship"],
            weight=float(e.get("weight", 1.0)),
        )
        for e in inv["graph"]["edges"]
    ]

    return APIResponse(
        data=CoverageInvestigationResponse(
            investigation_id=inv["investigation_id"],
            primary_article=primary,
            related_coverage=related,
            distinct_publishers=inv["distinct_publishers"],
            distinct_publishers_count=inv["distinct_publishers_count"],
            total_coverage_count=inv["total_coverage_count"],
            wire_attribution=inv["wire_attribution"],
            provenance=inv["provenance"],
            fact_checks=inv["fact_checks"],
            fact_check_state=inv["fact_check_state"],
            ml_screening=inv["ml_screening"],
            graph=CoverageGraphResponse(
                nodes=graph_nodes,
                edges=graph_edges,
                cluster_count=inv["graph"]["cluster_count"],
                article_count=inv["graph"]["article_count"],
                publisher_count=inv["graph"]["publisher_count"],
            ),
            dossier_export=inv["dossier_export"],
        )
    )


@router.get("/dossier", response_model=APIResponse[InvestigationDossier])
def get_investigation_dossier(
    article_id: Optional[str] = Query(
        None, description="Canonical article ID to export as dossier"
    ),
    service: NewsLensService = Depends(get_news_service),
):
    """Exports a validated, standalone OSINT investigation dossier document."""
    inv = service.get_article_investigation(article_id=article_id)
    if not inv:
        raise HTTPException(status_code=404, detail="No suitable article found for dossier export")

    return APIResponse(data=InvestigationDossier(**inv["dossier_export"]))


def _to_article_response(article) -> ArticleResponse:
    return ArticleResponse(
        id=article.id,
        title=article.title,
        url=article.url,
        publisher=article.publisher,
        published_at=article.published_at,
        ingested_at=article.ingested_at,
        source_type=article.source_type,
        summary=article.summary or "",
        language=article.language,
        country=article.country,
        query=article.query,
    )


@router.get("/stories", response_model=APIResponse[StoryIntelligenceResponse])
def get_story_intelligence(
    limit: int = Query(80, ge=5, le=200),
    cluster_id: Optional[str] = Query(None),
    relationship: Optional[str] = Query(None),
    publisher: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
    service: NewsLensService = Depends(get_news_service),
):
    """Returns Story Intelligence V2 clusters with similarity evidence, syndication analysis, and timelines."""
    res = service.get_story_intelligence(
        limit=limit,
        cluster_id=cluster_id,
        relationship=relationship,
        publisher=publisher,
        page=page,
        page_size=page_size,
    )
    items = [
        StoryClusterV2(
            cluster_id=c["cluster_id"],
            canonical_title=c["canonical_title"],
            summary=c["summary"],
            primary_article=_to_article_response(c["primary_article"]),
            members=[
                StoryMemberItem(
                    article=_to_article_response(m["article"]),
                    is_primary=bool(m["is_primary"]),
                    similarity=float(m["similarity"]),
                    title_similarity=float(m["title_similarity"]),
                    description_similarity=m["description_similarity"],
                    keyword_overlap=float(m["keyword_overlap"]),
                    relationship=m["relationship"],
                    relationship_confidence=float(m["relationship_confidence"]),
                    is_deterministic_fact=bool(m["is_deterministic_fact"]),
                    evidence=m["evidence"],
                    wire_agency=m.get("wire_agency"),
                )
                for m in c["members"]
            ],
            publishers=c["publishers"],
            total_article_count=c["total_article_count"],
            distinct_publisher_count=c["distinct_publisher_count"],
            identifiable_origin_count=c["identifiable_origin_count"],
            unknown_publisher_count=c["unknown_publisher_count"],
            suspected_syndicated_groups=c["suspected_syndicated_groups"],
            first_observed_at=c["first_observed_at"],
            latest_observed_at=c["latest_observed_at"],
            timeline=c["timeline"],
            publisher_participation=c["publisher_participation"],
            explanation=c["explanation"],
        )
        for c in res["items"]
    ]
    return APIResponse(
        data=StoryIntelligenceResponse(
            items=items,
            total=res["total"],
            page=res["page"],
            page_size=res["page_size"],
        )
    )


@router.get("/topics", response_model=APIResponse[TopicIntelligenceResponse])
def get_topic_intelligence(
    limit: int = Query(120, ge=5, le=250),
    recent_days: int = Query(2, ge=1, le=14),
    baseline_days: int = Query(7, ge=1, le=30),
    status: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
    service: NewsLensService = Depends(get_news_service),
):
    """Returns extracted topics, activity timelines, explainable spikes, and emerging candidates."""
    res = service.get_topic_intelligence(
        limit=limit,
        recent_days=recent_days,
        baseline_days=baseline_days,
        status_filter=status,
        page=page,
        page_size=page_size,
    )
    items = [TopicProfile(**t) for t in res["items"]]
    return APIResponse(
        data=TopicIntelligenceResponse(
            items=items,
            total=res["total"],
            page=res["page"],
            page_size=res["page_size"],
            spikes=res["spikes"],
            emerging_candidates=res["emerging_candidates"],
            methodology=res["methodology"],
        )
    )


@router.get("/topics/{topic_id}", response_model=APIResponse[TopicProfile])
def get_topic_detail(
    topic_id: str,
    limit: int = Query(150, ge=5, le=250),
    service: NewsLensService = Depends(get_news_service),
):
    """Returns a single topic profile with timeline and spike analysis."""
    res = service.get_topic_intelligence(limit=limit, topic_id=topic_id, page=1, page_size=1)
    if not res["items"]:
        raise HTTPException(status_code=404, detail=f"Topic '{topic_id}' not found")
    return APIResponse(data=TopicProfile(**res["items"][0]))


@router.post("/investigations", response_model=APIResponse[AdvancedInvestigationDossier])
def create_investigation(
    payload: CreateInvestigationRequest,
    service: NewsLensService = Depends(get_news_service),
):
    """Creates and persists an 8-section investigation dossier from article, story, or topic."""
    if payload.source_type not in ("article", "story", "topic"):
        raise HTTPException(
            status_code=422,
            detail="source_type must be one of 'article', 'story', or 'topic'",
        )
    dossier = service.create_or_get_investigation_v2(
        source_type=payload.source_type,
        source_id=payload.source_id,
    )
    if not dossier:
        raise HTTPException(
            status_code=404,
            detail=f"No {payload.source_type} record found for investigation",
        )
    return APIResponse(data=AdvancedInvestigationDossier(**dossier))


@router.get(
    "/investigations/{investigation_id}",
    response_model=APIResponse[AdvancedInvestigationDossier],
)
def get_investigation_by_id(
    investigation_id: str,
    service: NewsLensService = Depends(get_news_service),
):
    """Retrieves a persisted investigation dossier by investigation ID."""
    record = service.db.get_investigation(investigation_id)
    if not record:
        raise HTTPException(
            status_code=404,
            detail=f"Investigation '{investigation_id}' not found",
        )
    return APIResponse(data=AdvancedInvestigationDossier(**record["dossier"]))


@router.get("/investigations/{investigation_id}/export")
def export_investigation(
    investigation_id: str,
    format: Literal["json", "csv", "pdf"] = Query("json"),
    service: NewsLensService = Depends(get_news_service),
):
    """Exports an investigation dossier as JSON, CSV, or PDF."""
    record = service.db.get_investigation(investigation_id)
    if not record:
        raise HTTPException(
            status_code=404,
            detail=f"Investigation '{investigation_id}' not found",
        )
    dossier = record["dossier"]
    safe_id = "".join(ch for ch in investigation_id if ch.isalnum() or ch in ("-", "_"))

    if format == "csv":
        csv_body = export_dossier_csv(dossier)
        return Response(
            content=csv_body.encode("utf-8"),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{safe_id}.csv"',
            },
        )
    if format == "pdf":
        pdf_bytes = export_dossier_pdf(dossier)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{safe_id}.pdf"',
            },
        )
    return APIResponse(data=dossier)
