"""Module 4: Probabilistic Scoring Module.

Implements an interpretable Entropy-Weighted Naive Bayes engine grounded in
Module 3 (Symptom-Disease Mapping):
- Base relevance from unweighted symptom-disease co-occurrence
- Shannon entropy weights w_s = 0.20 + 0.80 * (1 - H(D|s)/log2(|D|)) so
  distinctive symptoms weigh more than common low-specificity symptoms
- Lidstone smoothing + cardinal-symptom negation penalty
- Per-symptom contribution explanations for every ranked condition
- True expected Information Gain (entropy reduction) for dynamic next-question ranking

NOTE: Scores represent preliminary educational relevance ONLY — never diagnoses.
"""

from __future__ import annotations

import math
from typing import Any

from app.modules.symptom_disease_mapping import symptom_disease_mapping


def specificity_tier(weight: float) -> str:
    if weight >= 0.72:
        return "high"
    if weight >= 0.45:
        return "moderate"
    return "low"


class ProbabilisticScoringModule:
    """Explainable entropy-weighted Naive Bayes scoring & IG question ranker."""

    name = "Probabilistic Scoring Module"
    module_number = 4
    alpha = 0.08  # Lidstone smoothing

    def __init__(self) -> None:
        self.entropy_weights = self._compute_entropy_weights()

    def _compute_entropy_weights(self) -> dict[str, float]:
        conds = symptom_disease_mapping.get_all_conditions()
        cond_ids = list(conds.keys())
        n_cond = len(cond_ids)
        max_h = math.log2(n_cond) if n_cond > 1 else 1.0
        weights: dict[str, float] = {}

        for sid in symptom_disease_mapping.get_all_symptom_ids():
            probs = [
                max(self.alpha / 10, min(1.0 - self.alpha / 10, float(conds[cid]["symptoms"].get(sid, 0.03))))
                for cid in cond_ids
            ]
            total_p = sum(probs)
            if total_p <= 0:
                weights[sid] = 0.20
                continue
            entropy = -sum((p / total_p) * math.log2(p / total_p) for p in probs if p > 0)
            info_gain = max(0.0, 1.0 - (entropy / max_h))
            weights[sid] = round(max(0.20, min(1.0, 0.20 + 0.80 * info_gain)), 4)
        return weights

    def get_entropy_highlights(self) -> dict[str, list[dict[str, Any]]]:
        ordered = sorted(self.entropy_weights.items(), key=lambda kv: -kv[1])
        fmt = lambda pair: {
            "symptom_id": pair[0],
            "label": symptom_disease_mapping.get_symptom_label(pair[0]),
            "entropy_weight": pair[1],
            "specificity": specificity_tier(pair[1]),
        }
        return {
            "most_distinctive": [fmt(p) for p in ordered[:5]],
            "most_common_low_specificity": [fmt(p) for p in ordered[-5:]],
        }

    def score_conditions(
        self,
        present_symptoms: list[str],
        negated_symptoms: list[str],
        duration_days: int | None = None,
        age_group: str = "unspecified",
        severity: str = "unspecified",
    ) -> list[dict[str, Any]]:
        if not present_symptoms:
            return []

        conds = symptom_disease_mapping.get_all_conditions()
        present_set = set(present_symptoms)
        negated_set = set(negated_symptoms) - present_set
        raw_scores: dict[str, float] = {}
        details: dict[str, tuple[list[str], list[str], float, list[dict[str, Any]]]] = {}

        for slug, prof in conds.items():
            log_p = math.log(max(1e-6, float(prof["prior"])))
            sym_map: dict[str, float] = prof["symptoms"]
            matched: list[str] = []
            missing: list[str] = []
            contributions: list[dict[str, Any]] = []
            base_sum = 0.0

            for sid in present_set:
                w_s = self.entropy_weights.get(sid, 0.5)
                p_sd = float(sym_map.get(sid, 0.03))
                base_sum += p_sd
                p_smooth = (p_sd + self.alpha) / (1.0 + 2.0 * self.alpha)
                delta = w_s * math.log(p_smooth)
                log_p += delta
                tier = specificity_tier(w_s)
                label = symptom_disease_mapping.get_symptom_label(sid)
                if sid in sym_map and p_sd >= 0.30:
                    matched.append(label)
                    direction = "increases"
                    expl = f"{tier.title()}-specificity symptom (weight {w_s:.2f}) associated with {prof['name']}."
                else:
                    direction = "low_overlap"
                    expl = f"Rarely listed for {prof['name']} (weight {w_s:.2f})."
                contributions.append({
                    "symptom_id": sid,
                    "label": label,
                    "status": "present",
                    "entropy_weight": round(w_s, 3),
                    "specificity": tier,
                    "likelihood": round(p_sd, 2),
                    "contribution": round(delta, 3),
                    "direction": direction,
                    "explanation": expl,
                })

            for sid in negated_set:
                w_s = self.entropy_weights.get(sid, 0.5)
                p_sd = float(sym_map.get(sid, 0.03))
                p_smooth = (p_sd + self.alpha) / (1.0 + 2.0 * self.alpha)
                neg_w = max(w_s, 0.78) * 1.35 if p_sd >= 0.85 else w_s
                delta = neg_w * math.log(max(1e-4, 1.0 - p_smooth))
                log_p += delta
                label = symptom_disease_mapping.get_symptom_label(sid)
                contributions.append({
                    "symptom_id": sid,
                    "label": label,
                    "status": "negated",
                    "entropy_weight": round(w_s, 3),
                    "specificity": specificity_tier(w_s),
                    "likelihood": round(p_sd, 2),
                    "contribution": round(delta, 3),
                    "direction": "decreases" if p_sd >= 0.45 else "neutral",
                    "explanation": (
                        f"Absent cardinal/common symptom lowers relevance for {prof['name']}."
                        if p_sd >= 0.45
                        else f"Absence has minor impact for {prof['name']}."
                    ),
                })

            # Epidemiological duration adjustment
            if duration_days is not None:
                if slug == "tuberculosis" and duration_days >= 14:
                    log_p += 1.2
                elif slug == "typhoid" and 5 <= duration_days <= 21:
                    log_p += 0.45
                elif slug == "dengue" and 2 <= duration_days <= 7:
                    log_p += 0.30
                elif slug == "common_cold" and duration_days >= 14:
                    log_p -= 0.70

            if not matched:
                continue

            for cand_sid, p_val in sorted(sym_map.items(), key=lambda kv: -kv[1]):
                if p_val >= 0.45 and cand_sid not in present_set and cand_sid not in negated_set:
                    missing.append(symptom_disease_mapping.get_symptom_label(cand_sid))
                if len(missing) >= 3:
                    break

            base_relevance = round(base_sum / max(1, len(present_set)), 3)
            contributions.sort(key=lambda c: -abs(c["contribution"]))
            raw_scores[slug] = log_p
            details[slug] = (matched, missing, base_relevance, contributions)

        if not raw_scores:
            return []

        max_log = max(raw_scores.values())
        exps = {k: math.exp(v - max_log) for k, v in raw_scores.items()}
        total_exp = sum(exps.values()) or 1.0

        results: list[dict[str, Any]] = []
        for slug in sorted(raw_scores.keys(), key=lambda k: -exps[k])[:4]:
            prof = conds[slug]
            matched, missing, base_rel, contribs = details[slug]
            urgency = prof["urgency"]
            if severity == "severe" or age_group in {"infant", "pregnant", "elderly"}:
                if urgency == "routine":
                    urgency = "prompt"
                elif urgency == "prompt" and (severity == "severe" or age_group == "infant"):
                    urgency = "urgent"
            if duration_days is not None and duration_days >= 3 and slug in {"dengue", "malaria", "typhoid"}:
                urgency = "prompt" if urgency == "routine" else urgency

            results.append({
                "slug": slug,
                "name": prof["name"],
                "score": round(exps[slug] / total_exp, 3),
                "base_relevance": base_rel,
                "is_diagnosis": False,
                "matching_symptoms": matched,
                "missing_symptoms": missing,
                "symptom_contributions": contribs,
                "rationale": prof["rationale"],
                "urgency_level": urgency,
            })
        return results

    def rank_informative_questions(
        self,
        conditions: list[dict[str, Any]],
        candidate_symptom_ids: list[str],
    ) -> list[tuple[str, float]]:
        """Rank unasked symptom questions by expected Shannon entropy reduction IG(s)."""
        if not conditions or not candidate_symptom_ids:
            return [(sid, 0.0) for sid in candidate_symptom_ids]

        total = sum(max(1e-6, float(c["score"])) for c in conditions)
        posterior = {c["slug"]: max(1e-6, float(c["score"])) / total for c in conditions}
        h_before = -sum(p * math.log2(p) for p in posterior.values() if p > 0)

        ranked: list[tuple[str, float]] = []
        for sid in candidate_symptom_ids:
            p_yes = sum(
                post * symptom_disease_mapping.get_cooccurrence_probability(sid, slug)
                for slug, post in posterior.items()
            )
            p_yes = max(1e-6, min(1.0 - 1e-6, p_yes))
            p_no = 1.0 - p_yes

            # Posterior H(D | s=1)
            post_yes = {
                slug: post * symptom_disease_mapping.get_cooccurrence_probability(sid, slug) / p_yes
                for slug, post in posterior.items()
            }
            h_yes = -sum(v * math.log2(v) for v in post_yes.values() if v > 0)

            # Posterior H(D | s=0)
            post_no = {
                slug: post * (1.0 - symptom_disease_mapping.get_cooccurrence_probability(sid, slug)) / p_no
                for slug, post in posterior.items()
            }
            h_no = -sum(v * math.log2(v) for v in post_no.values() if v > 0)

            ig = max(0.0, h_before - (p_yes * h_yes + p_no * h_no))
            ranked.append((sid, round(ig, 4)))

        ranked.sort(key=lambda kv: -kv[1])
        return ranked

    def metadata(self) -> dict[str, Any]:
        return {
            "module_number": self.module_number,
            "name": self.name,
            "status": "implemented",
            "algorithm": "Entropy-Weighted Naive Bayes with Lidstone smoothing & IG question ranking",
            "smoothing_alpha": self.alpha,
            "entropy_highlights": self.get_entropy_highlights(),
            "capabilities": [
                "Base co-occurrence relevance vs entropy-weighted relative score",
                "Higher weights for distinctive symptoms, reduced weight for common symptoms",
                "Per-symptom contribution breakdown (increases / decreases / neutral)",
                "Expected Shannon entropy reduction (IG) for dynamic follow-up selection",
            ],
        }


probabilistic_scorer = ProbabilisticScoringModule()
