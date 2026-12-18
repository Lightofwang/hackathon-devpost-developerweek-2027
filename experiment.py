"""Controlled experiment: ContractDiff semantic engine vs. naive structural/text baseline.

Run directly:
    python3 experiment.py

Measures breaking-change detection precision/recall/F1, false-positive rate on
cosmetic & safe evolutions, SemVer bump accuracy, and runtime latency on the
exact same labeled benchmark of OpenAPI 3.x / JSON Schema contract pairs.
"""

from __future__ import annotations

import difflib
import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

PROJECT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_DIR))

from app.diff_engine import compute_diff  # noqa: E402
from app.examples import EXAMPLES  # noqa: E402


@dataclass(frozen=True)
class BenchmarkCase:
    case_id: str
    category: str
    old_spec: str
    new_spec: str
    fmt: str
    expected_breaking_kinds: tuple[str, ...]
    expected_semver: str
    notes: str


def _json_str(obj: dict[str, Any]) -> str:
    return json.dumps(obj, indent=2)


def build_benchmark() -> list[BenchmarkCase]:
    """Construct 12 deterministic OpenAPI 3.x / JSON Schema v1->v2 benchmark cases."""
    cases: list[BenchmarkCase] = []

    # 1-3: Built-in example pairs
    cases.append(
        BenchmarkCase(
            case_id="ex1_orders_payment",
            category="mixed_breaking",
            old_spec=EXAMPLES[0]["old"],
            new_spec=EXAMPLES[0]["new"],
            fmt="yaml",
            expected_breaking_kinds=(
                "path_removed",
                "required_field_added",
                "type_narrowed",
                "constraint_narrowed",
                "type_narrowed",
            ),
            expected_semver="major",
            notes="Orders API: path deleted, required field added, number->integer x2, minimum raised.",
        )
    )
    cases.append(
        BenchmarkCase(
            case_id="ex2_users_profile",
            category="response_breaking",
            old_spec=EXAMPLES[1]["old"],
            new_spec=EXAMPLES[1]["new"],
            fmt="json",
            expected_breaking_kinds=("required_field_removed",),
            expected_semver="major",
            notes="Users API: required response field full_name removed + 200->201 + enum shrink.",
        )
    )
    cases.append(
        BenchmarkCase(
            case_id="ex3_webhooks_safe",
            category="safe_evolution",
            old_spec=EXAMPLES[2]["old"],
            new_spec=EXAMPLES[2]["new"],
            fmt="yaml",
            expected_breaking_kinds=(),
            expected_semver="minor",
            notes="Webhooks API: new endpoint, new optional fields, required header relaxed to optional.",
        )
    )

    # 4: Cosmetic refactor (YAML -> JSON + key reordering + description edits)
    cosmetic_old = """openapi: 3.0.3
info:
  title: Catalog API
  version: 1.0.0
paths:
  /products:
    get:
      summary: List products
      responses:
        '200':
          description: Product list
          content:
            application/json:
              schema:
                type: object
                required: [id, price]
                properties:
                  id:
                    type: string
                  price:
                    type: number
"""
    cosmetic_new = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"version": "1.0.1", "title": "Catalog API (Updated Docs)"},
            "paths": {
                "/products": {
                    "get": {
                        "summary": "Fetch all catalog products",
                        "responses": {
                            "200": {
                                "description": "Successful product list response",
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "type": "object",
                                            "properties": {
                                                "price": {"type": "number"},
                                                "id": {"type": "string"},
                                            },
                                            "required": ["price", "id"],
                                        }
                                    }
                                },
                            }
                        },
                    }
                }
            },
        }
    )
    cases.append(
        BenchmarkCase(
            case_id="cosmetic_yaml_to_json",
            category="cosmetic_noop",
            old_spec=cosmetic_old,
            new_spec=cosmetic_new,
            fmt="auto",
            expected_breaking_kinds=(),
            expected_semver="none",
            notes="YAML to JSON reformat, key reordering, and doc edits only.",
        )
    )

    # 5: $ref indirection breaking change in component schema
    ref_old = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Billing", "version": "1.0.0"},
            "paths": {
                "/invoices": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {"$ref": "#/components/schemas/InvoiceIn"}
                                }
                            },
                        },
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            },
            "components": {
                "schemas": {
                    "InvoiceIn": {
                        "type": "object",
                        "required": ["customer_id"],
                        "properties": {
                            "customer_id": {"type": "string"},
                            "notes": {"type": "string"},
                        },
                    }
                }
            },
        }
    )
    ref_new = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Billing", "version": "2.0.0"},
            "paths": {
                "/invoices": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {"$ref": "#/components/schemas/InvoiceInV2"}
                                }
                            },
                        },
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            },
            "components": {
                "schemas": {
                    "InvoiceInV2": {
                        "type": "object",
                        "required": ["customer_id", "tax_id"],
                        "properties": {
                            "customer_id": {"type": "string"},
                            "tax_id": {"type": "string"},
                            "notes": {"type": "string"},
                        },
                    }
                }
            },
        }
    )
    cases.append(
        BenchmarkCase(
            case_id="ref_rename_new_required",
            category="ref_indirection",
            old_spec=ref_old,
            new_spec=ref_new,
            fmt="json",
            expected_breaking_kinds=("required_field_added",),
            expected_semver="major",
            notes="$ref target renamed InvoiceIn -> InvoiceInV2 with new required tax_id.",
        )
    )

    # 6: allOf flattening equivalence (safe refactor)
    allof_old = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Accounts", "version": "1.0.0"},
            "paths": {
                "/accounts": {
                    "get": {
                        "responses": {
                            "200": {
                                "description": "ok",
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "allOf": [
                                                {"$ref": "#/components/schemas/BaseEntity"},
                                                {
                                                    "type": "object",
                                                    "properties": {"tier": {"type": "string"}},
                                                },
                                            ]
                                        }
                                    }
                                },
                            }
                        }
                    }
                }
            },
            "components": {
                "schemas": {
                    "BaseEntity": {
                        "type": "object",
                        "required": ["id"],
                        "properties": {"id": {"type": "string"}},
                    }
                }
            },
        }
    )
    allof_new = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Accounts", "version": "1.0.1"},
            "paths": {
                "/accounts": {
                    "get": {
                        "responses": {
                            "200": {
                                "description": "ok",
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "type": "object",
                                            "required": ["id"],
                                            "properties": {
                                                "id": {"type": "string"},
                                                "tier": {"type": "string"},
                                            },
                                        }
                                    }
                                },
                            }
                        }
                    }
                }
            },
        }
    )
    cases.append(
        BenchmarkCase(
            case_id="allof_inline_equiv",
            category="cosmetic_noop",
            old_spec=allof_old,
            new_spec=allof_new,
            fmt="json",
            expected_breaking_kinds=(),
            expected_semver="none",
            notes="allOf + $ref flattened into equivalent inline schema.",
        )
    )

    # 7: Direction-sensitive response optional->required (SAFE) vs request optional->required (BREAKING)
    dir_old = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Direction API", "version": "1.0.0"},
            "paths": {
                "/items": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {"label": {"type": "string"}},
                                    }
                                }
                            },
                        },
                        "responses": {
                            "200": {
                                "description": "ok",
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "type": "object",
                                            "properties": {"etag": {"type": "string"}},
                                        }
                                    }
                                },
                            }
                        },
                    }
                }
            },
        }
    )
    dir_new = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Direction API", "version": "1.1.0"},
            "paths": {
                "/items": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {"label": {"type": "string"}},
                                    }
                                }
                            },
                        },
                        "responses": {
                            "200": {
                                "description": "ok",
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "type": "object",
                                            "required": ["etag"],
                                            "properties": {"etag": {"type": "string"}},
                                        }
                                    }
                                },
                            }
                        },
                    }
                }
            },
        }
    )
    cases.append(
        BenchmarkCase(
            case_id="response_field_became_required",
            category="safe_evolution",
            old_spec=dir_old,
            new_spec=dir_new,
            fmt="json",
            expected_breaking_kinds=(),
            expected_semver="minor",
            notes="Response field becomes guaranteed (required) -> safe for consumers.",
        )
    )

    # 8: Request field became required (BREAKING) + response optional field removed (BREAKING)
    req_resp_new = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Direction API", "version": "2.0.0"},
            "paths": {
                "/items": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "required": ["label"],
                                        "properties": {"label": {"type": "string"}},
                                    }
                                }
                            },
                        },
                        "responses": {
                            "200": {
                                "description": "ok",
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "type": "object",
                                            "properties": {},
                                        }
                                    }
                                },
                            }
                        },
                    }
                }
            },
        }
    )
    cases.append(
        BenchmarkCase(
            case_id="request_required_and_resp_removed",
            category="mixed_breaking",
            old_spec=dir_old,
            new_spec=req_resp_new,
            fmt="json",
            expected_breaking_kinds=("field_became_required", "field_removed"),
            expected_semver="major",
            notes="Request field becomes required + response field removed.",
        )
    )

    # 9: oneOf variant removal
    oneof_old = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Auth", "version": "1.0.0"},
            "paths": {
                "/token": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "oneOf": [
                                            {"type": "object", "properties": {"api_key": {"type": "string"}}},
                                            {"type": "object", "properties": {"oauth_code": {"type": "string"}}},
                                        ]
                                    }
                                }
                            },
                        },
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            },
        }
    )
    oneof_new = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Auth", "version": "2.0.0"},
            "paths": {
                "/token": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "oneOf": [
                                            {"type": "object", "properties": {"oauth_code": {"type": "string"}}},
                                        ]
                                    }
                                }
                            },
                        },
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            },
        }
    )
    cases.append(
        BenchmarkCase(
            case_id="oneof_variant_removed",
            category="polymorphic_breaking",
            old_spec=oneof_old,
            new_spec=oneof_new,
            fmt="json",
            expected_breaking_kinds=("variant_removed",),
            expected_semver="major",
            notes="oneOf request union removes api_key authentication variant.",
        )
    )

    # 10: Standalone JSON Schema constraint narrowing
    js_old = _json_str(
        {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "type": "object",
            "required": ["slug"],
            "properties": {
                "slug": {"type": "string"},
                "retries": {"type": "integer", "maximum": 10},
            },
        }
    )
    js_new = _json_str(
        {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "type": "object",
            "required": ["slug"],
            "properties": {
                "slug": {"type": "string", "maxLength": 32},
                "retries": {"type": "integer", "maximum": 3},
            },
        }
    )
    cases.append(
        BenchmarkCase(
            case_id="standalone_json_schema_constraints",
            category="constraint_breaking",
            old_spec=js_old,
            new_spec=js_new,
            fmt="json",
            expected_breaking_kinds=("constraint_narrowed", "constraint_narrowed"),
            expected_semver="major",
            notes="Standalone JSON Schema adds maxLength=32 and lowers maximum 10->3.",
        )
    )

    # 11: Integer -> Number widening in request (SAFE) + optional query param added (SAFE)
    widen_old = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Metrics", "version": "1.0.0"},
            "paths": {
                "/metrics": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {"weight": {"type": "integer"}},
                                    }
                                }
                            },
                        },
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            },
        }
    )
    widen_new = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Metrics", "version": "1.1.0"},
            "paths": {
                "/metrics": {
                    "post": {
                        "parameters": [
                            {"name": "dry_run", "in": "query", "required": False, "schema": {"type": "boolean"}}
                        ],
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {"weight": {"type": "number"}},
                                    }
                                }
                            },
                        },
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            },
        }
    )
    cases.append(
        BenchmarkCase(
            case_id="request_type_widened_safe",
            category="safe_evolution",
            old_spec=widen_old,
            new_spec=widen_new,
            fmt="json",
            expected_breaking_kinds=(),
            expected_semver="minor",
            notes="Request integer->number widening + optional query param.",
        )
    )

    # 12: Known limitation case: regex `pattern` constraint added on request string
    pattern_old = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Coupons", "version": "1.0.0"},
            "paths": {
                "/coupons": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {"code": {"type": "string"}},
                                    }
                                }
                            },
                        },
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            },
        }
    )
    pattern_new = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Coupons", "version": "2.0.0"},
            "paths": {
                "/coupons": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {"code": {"type": "string", "pattern": "^[A-Z]{6}$"}},
                                    }
                                }
                            },
                        },
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            },
        }
    )
    cases.append(
        BenchmarkCase(
            case_id="regex_pattern_added_limitation",
            category="limitation_probe",
            old_spec=pattern_old,
            new_spec=pattern_new,
            fmt="json",
            expected_breaking_kinds=("constraint_narrowed",),
            expected_semver="major",
            notes="Known limitation probe: regex pattern constraint added on request string.",
        )
    )

    return cases


def baseline_naive_diff(old_text: str, new_text: str) -> dict[str, Any]:
    """Baseline: line-diff + naive recursive YAML/JSON dict key diff (no $ref, allOf, or directionality).

    Mirrors standard CI text/dict diffing:
    - Flags removed keys under 'paths' or 'properties' as breaking
    - Flags modified scalar values under 'paths'/'properties' (type, required, minimum, etc.) as breaking
    - Flags line hunks in unified_diff outside 'info' as changes (causing false positives on reformats)
    """
    old_doc = yaml.safe_load(old_text)
    new_doc = yaml.safe_load(new_text)

    hunks = [
        ln
        for ln in difflib.unified_diff(old_text.splitlines(), new_text.splitlines(), lineterm="")
        if (ln.startswith("+") or ln.startswith("-")) and not ln.startswith(("+++", "---"))
    ]

    breaking_hits: list[str] = []
    any_change = len(hunks) > 0

    def walk(a: Any, b: Any, trail: str) -> None:
        if isinstance(a, dict) and isinstance(b, dict):
            for k in sorted(set(a) | set(b)):
                if k in ("info", "description", "summary", "title"):
                    continue
                sub_trail = f"{trail}.{k}" if trail else str(k)
                if k not in b:
                    breaking_hits.append(f"removed:{sub_trail}")
                elif k not in a:
                    # Naive baseline cannot tell if added property is required without parent context
                    if k == "required":
                        breaking_hits.append(f"added_required:{sub_trail}")
                else:
                    walk(a[k], b[k], sub_trail)
        elif isinstance(a, list) and isinstance(b, list):
            if trail.endswith("required") and a != b:
                if set(b) - set(a):
                    breaking_hits.append(f"required_changed:{trail}")
            elif a != b and not trail.endswith("enum"):
                breaking_hits.append(f"list_changed:{trail}")
        elif a != b:
            if any(tok in trail for tok in (".type", ".minimum", ".maximum", ".maxLength", ".minLength", ".pattern")):
                breaking_hits.append(f"value_changed:{trail}")

    walk(old_doc, new_doc, "")

    # If the document format changed completely (e.g. YAML->JSON), unified_diff flags every line
    if not breaking_hits and len(hunks) > 8:
        breaking_hits.append("large_text_diff_review_needed")

    if breaking_hits:
        semver = "major"
    elif any_change:
        semver = "minor"
    else:
        semver = "none"

    return {
        "breaking_count": len(breaking_hits),
        "breaking_items": breaking_hits,
        "text_hunk_lines": len(hunks),
        "recommended_semver": semver,
    }


def _score_breaking_counts(predicted: int, expected: int) -> tuple[int, int, int]:
    tp = min(predicted, expected)
    fp = max(0, predicted - expected)
    fn = max(0, expected - predicted)
    return tp, fp, fn


def run_experiment() -> dict[str, Any]:
    cases = build_benchmark()

    base_tp = base_fp = base_fn = 0
    cd_tp = cd_fp = cd_fn = 0
    base_semver_ok = 0
    cd_semver_ok = 0
    base_cosmetic_fp_cases = 0
    cd_cosmetic_fp_cases = 0
    cosmetic_or_safe_total = 0

    base_times_ms: list[float] = []
    cd_times_ms: list[float] = []
    per_case: list[dict[str, Any]] = []

    for case in cases:
        t0 = time.perf_counter()
        base_res = baseline_naive_diff(case.old_spec, case.new_spec)
        t1 = time.perf_counter()
        base_ms = (t1 - t0) * 1000.0
        base_times_ms.append(base_ms)

        t2 = time.perf_counter()
        cd_res, _ = compute_diff(case.old_spec, case.new_spec, fmt=case.fmt)
        t3 = time.perf_counter()
        cd_ms = (t3 - t2) * 1000.0
        cd_times_ms.append(cd_ms)

        exp_n = len(case.expected_breaking_kinds)
        btp, bfp, bfn = _score_breaking_counts(base_res["breaking_count"], exp_n)
        ctp, cfp, cfn = _score_breaking_counts(cd_res["summary"]["breaking"], exp_n)

        base_tp += btp
        base_fp += bfp
        base_fn += bfn
        cd_tp += ctp
        cd_fp += cfp
        cd_fn += cfn

        if base_res["recommended_semver"] == case.expected_semver:
            base_semver_ok += 1
        if cd_res["recommended_semver"] == case.expected_semver:
            cd_semver_ok += 1

        if exp_n == 0:
            cosmetic_or_safe_total += 1
            if base_res["breaking_count"] > 0 or (
                case.expected_semver == "none" and base_res["recommended_semver"] != "none"
            ):
                base_cosmetic_fp_cases += 1
            if cd_res["summary"]["breaking"] > 0 or (
                case.expected_semver == "none" and cd_res["recommended_semver"] != "none"
            ):
                cd_cosmetic_fp_cases += 1

        per_case.append(
            {
                "case_id": case.case_id,
                "category": case.category,
                "expected_breaking": exp_n,
                "expected_semver": case.expected_semver,
                "baseline_breaking": base_res["breaking_count"],
                "baseline_semver": base_res["recommended_semver"],
                "contractdiff_breaking": cd_res["summary"]["breaking"],
                "contractdiff_semver": cd_res["recommended_semver"],
                "contractdiff_risk": cd_res["risk_score"],
                "baseline_ms": round(base_ms, 3),
                "contractdiff_ms": round(cd_ms, 3),
                "notes": case.notes,
            }
        )

    def prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
        p = tp / (tp + fp) if (tp + fp) else 0.0
        r = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = (2 * p * r / (p + r)) if (p + r) else 0.0
        return round(p * 100, 1), round(r * 100, 1), round(f1 * 100, 1)

    bp, br, bf1 = prf(base_tp, base_fp, base_fn)
    cp, cr, cf1 = prf(cd_tp, cd_fp, cd_fn)

    summary = {
        "total_cases": len(cases),
        "non_breaking_cases": cosmetic_or_safe_total,
        "baseline": {
            "tp": base_tp,
            "fp": base_fp,
            "fn": base_fn,
            "precision_pct": bp,
            "recall_pct": br,
            "f1_pct": bf1,
            "non_breaking_false_alarm_cases": base_cosmetic_fp_cases,
            "non_breaking_false_alarm_pct": round(base_cosmetic_fp_cases / cosmetic_or_safe_total * 100, 1),
            "semver_accuracy_pct": round(base_semver_ok / len(cases) * 100, 1),
            "semver_correct": base_semver_ok,
            "avg_latency_ms": round(sum(base_times_ms) / len(base_times_ms), 3),
        },
        "contractdiff": {
            "tp": cd_tp,
            "fp": cd_fp,
            "fn": cd_fn,
            "precision_pct": cp,
            "recall_pct": cr,
            "f1_pct": cf1,
            "non_breaking_false_alarm_cases": cd_cosmetic_fp_cases,
            "non_breaking_false_alarm_pct": round(cd_cosmetic_fp_cases / cosmetic_or_safe_total * 100, 1),
            "semver_accuracy_pct": round(cd_semver_ok / len(cases) * 100, 1),
            "semver_correct": cd_semver_ok,
            "avg_latency_ms": round(sum(cd_times_ms) / len(cd_times_ms), 3),
        },
        "cases": per_case,
    }
    return summary


if __name__ == "__main__":
    report = run_experiment()
    b = report["baseline"]
    c = report["contractdiff"]
    print("=== Controlled Experiment: Baseline (Naive Dict+Text Diff) vs ContractDiff ===")
    print(f"Benchmark: {report['total_cases']} labeled OpenAPI 3.x / JSON Schema v1->v2 pairs | Cost: $0.00 (local CPU)")
    print(
        f"Baseline     -> Precision: {b['precision_pct']}% | Recall: {b['recall_pct']}% | F1: {b['f1_pct']}% "
        f"| False-Alarm Rate (safe/cosmetic): {b['non_breaking_false_alarm_pct']}% ({b['non_breaking_false_alarm_cases']}/{report['non_breaking_cases']}) "
        f"| SemVer Acc: {b['semver_accuracy_pct']}% ({b['semver_correct']}/{report['total_cases']}) "
        f"| Avg Latency: {b['avg_latency_ms']} ms"
    )
    print(
        f"ContractDiff -> Precision: {c['precision_pct']}% | Recall: {c['recall_pct']}% | F1: {c['f1_pct']}% "
        f"| False-Alarm Rate (safe/cosmetic): {c['non_breaking_false_alarm_pct']}% ({c['non_breaking_false_alarm_cases']}/{report['non_breaking_cases']}) "
        f"| SemVer Acc: {c['semver_accuracy_pct']}% ({c['semver_correct']}/{report['total_cases']}) "
        f"| Avg Latency: {c['avg_latency_ms']} ms"
    )
    print("\n--- Per-case breakdown ---")
    for row in report["cases"]:
        print(
            f"[{row['case_id']}] exp_brk={row['expected_breaking']} exp_sv={row['expected_semver']:5s} | "
            f"base_brk={row['baseline_breaking']} base_sv={row['baseline_semver']:5s} | "
            f"cd_brk={row['contractdiff_breaking']} cd_sv={row['contractdiff_semver']:5s} (risk={row['contractdiff_risk']})"
        )
