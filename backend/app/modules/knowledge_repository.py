"""Module 5: Curated Public Health Knowledge Repository.

Central read-only facade uniting:
- Verified SQLite / Supabase PostgreSQL disease catalog, translations, FAQs, guides & sources
- Local TF-IDF NLP retriever (nlp_engine)
- Optional MedlinePlus Web Service retrieval (NLM/NIH)
- Structured metadata in backend/app/data/knowledge_repository.json (WHO, MoHFW, NCVBDC, NTEP)
"""

from __future__ import annotations

from typing import Any

from app.models import Disease, FAQ, HealthInfo, Language, Source
from app.modules.symptom_disease_mapping import symptom_disease_mapping
from app.services.medlineplus import retrieve_medlineplus
from app.services.nlp_engine import nlp_engine


class CuratedKnowledgeRepository:
    """Single verified retrieval interface for educational public health content."""

    name = "Curated Public Health Knowledge Repository"
    module_number = 5

    def search_and_retrieve(
        self,
        query: str,
        target_lang: str = "en",
        english_query: str | None = None,
        min_context_score: float = 0.14,
    ) -> dict[str, Any]:
        return nlp_engine.search_and_respond(
            query,
            target_lang=target_lang,
            english_query=english_query,
            min_context_score=min_context_score,
        )

    def retrieve_external_references(
        self,
        query: str,
        config: dict[str, Any],
        max_results: int = 3,
    ) -> tuple[str, list[dict[str, str]]]:
        return retrieve_medlineplus(query, config=config, max_results=max_results)

    def get_sources_for_conditions(self, conditions: list[dict[str, Any]]) -> list[dict[str, str]]:
        out: list[dict[str, str]] = []
        seen_urls: set[str] = set()
        for c in conditions[:3]:
            d = Disease.query.filter_by(slug=c["slug"]).first()
            if not d:
                continue
            for src in d.sources:
                if src.url not in seen_urls:
                    seen_urls.add(src.url)
                    out.append({"title": src.name, "name": src.name, "url": src.url, "source_type": "database"})
        return out

    def get_repository_summary(self) -> dict[str, Any]:
        try:
            diseases_count = Disease.query.count()
            sources_count = Source.query.count()
            faqs_count = FAQ.query.count()
            guides_count = HealthInfo.query.count()
            languages_count = Language.query.filter_by(enabled=True).count()
        except Exception:
            diseases_count = sources_count = faqs_count = guides_count = languages_count = 0
        return {
            "diseases_in_db": diseases_count,
            "verified_sources_in_db": sources_count,
            "faqs_in_db": faqs_count,
            "health_guides_in_db": guides_count,
            "enabled_languages": languages_count,
            "primary_authorities": symptom_disease_mapping.primary_authorities,
            "non_diagnostic_notice": symptom_disease_mapping.non_diagnostic_notice,
        }

    def metadata(self) -> dict[str, Any]:
        return {
            "module_number": self.module_number,
            "name": self.name,
            "status": "implemented",
            **self.get_repository_summary(),
            "capabilities": [
                "Verified WHO / MoHFW / NCVBDC / NTEP SQLite & Supabase catalog",
                "Optional live MedlinePlus (NLM/NIH) topic retrieval",
                "Multilingual disease & FAQ lookup without fabricating citations",
            ],
        }


knowledge_repository = CuratedKnowledgeRepository()
