"""Controlled experiment: ContractDiff semantic engine vs. two baselines.

Run directly:
    python3 experiment.py

Measures breaking-change detection precision/recall/F1, warning-change F1,
false-alarm rate on cosmetic & safe evolutions, direction-aware accuracy,
SemVer bump accuracy, exact-case match rate, and avg/p95 runtime latency
on the exact same labeled benchmark of 26 OpenAPI 3.x / JSON Schema contract pairs.
"""

from __future__ import annotations

from collections import Counter
import difflib
import json
import math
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
    expected_warning_count: int
    expected_semver: str
    direction_sensitive: bool
    notes: str


def _json_str(obj: dict[str, Any]) -> str:
    return json.dumps(obj, indent=2)


def build_benchmark() -> list[BenchmarkCase]:
    """Construct 26 deterministic OpenAPI 3.x / JSON Schema v1->v2 benchmark cases."""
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
            expected_warning_count=1,
            expected_semver="major",
            direction_sensitive=False,
            notes="Orders API: path deleted, required field added, number->integer x2, minimum raised, enum shrunk.",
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
            expected_warning_count=3,
            expected_semver="major",
            direction_sensitive=False,
            notes="Users API: required response field full_name removed + 200->201 + enum shrinks.",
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
            expected_warning_count=0,
            expected_semver="minor",
            direction_sensitive=True,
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
            expected_warning_count=0,
            expected_semver="none",
            direction_sensitive=False,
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
            expected_warning_count=0,
            expected_semver="major",
            direction_sensitive=False,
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
            expected_warning_count=0,
            expected_semver="none",
            direction_sensitive=False,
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
            expected_warning_count=0,
            expected_semver="minor",
            direction_sensitive=True,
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
            expected_warning_count=0,
            expected_semver="major",
            direction_sensitive=True,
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
            expected_warning_count=0,
            expected_semver="major",
            direction_sensitive=False,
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
            expected_warning_count=0,
            expected_semver="major",
            direction_sensitive=False,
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
            expected_warning_count=0,
            expected_semver="minor",
            direction_sensitive=True,
            notes="Request integer->number widening + optional query param.",
        )
    )

    # 12: Regex `pattern` constraint added on request string (now supported!)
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
            case_id="regex_pattern_added_in_request",
            category="constraint_breaking",
            old_spec=pattern_old,
            new_spec=pattern_new,
            fmt="json",
            expected_breaking_kinds=("constraint_narrowed",),
            expected_warning_count=0,
            expected_semver="major",
            direction_sensitive=False,
            notes="Regex pattern constraint added on request string.",
        )
    )

    # 13: Shared schema readOnly / writeOnly directionality
    rw_old = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Accounts", "version": "1.0.0"},
            "paths": {
                "/accounts": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Account"}}},
                        },
                        "responses": {
                            "200": {
                                "description": "ok",
                                "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Account"}}},
                            }
                        },
                    }
                }
            },
            "components": {
                "schemas": {
                    "Account": {
                        "type": "object",
                        "required": ["email", "password"],
                        "properties": {
                            "email": {"type": "string"},
                            "password": {"type": "string", "writeOnly": True},
                        },
                    }
                }
            },
        }
    )
    rw_new = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Accounts", "version": "1.1.0"},
            "paths": {
                "/accounts": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Account"}}},
                        },
                        "responses": {
                            "200": {
                                "description": "ok",
                                "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Account"}}},
                            }
                        },
                    }
                }
            },
            "components": {
                "schemas": {
                    "Account": {
                        "type": "object",
                        "required": ["id", "email"],
                        "properties": {
                            "id": {"type": "string", "readOnly": True},
                            "email": {"type": "string"},
                            "password": {"type": "string", "writeOnly": True},
                        },
                    }
                }
            },
        }
    )
    cases.append(
        BenchmarkCase(
            case_id="readonly_writeonly_shared_schema",
            category="safe_evolution",
            old_spec=rw_old,
            new_spec=rw_new,
            fmt="json",
            expected_breaking_kinds=(),
            expected_warning_count=0,
            expected_semver="minor",
            direction_sensitive=True,
            notes="Shared schema adds readOnly required id & relaxes writeOnly password requirement -> safe.",
        )
    )

    # 14: Inner field breaking change inside matched oneOf variant
    oneof_inner_old = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Pay", "version": "1.0.0"},
            "paths": {
                "/pay": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "oneOf": [
                                            {"$ref": "#/components/schemas/Card"},
                                            {"$ref": "#/components/schemas/Bank"},
                                        ]
                                    }
                                }
                            },
                        },
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            },
            "components": {
                "schemas": {
                    "Card": {
                        "type": "object",
                        "required": ["pan"],
                        "properties": {"pan": {"type": "string"}},
                    },
                    "Bank": {"type": "object", "properties": {"iban": {"type": "string"}}},
                }
            },
        }
    )
    oneof_inner_new = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Pay", "version": "2.0.0"},
            "paths": {
                "/pay": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "oneOf": [
                                            {"$ref": "#/components/schemas/Card"},
                                            {"$ref": "#/components/schemas/Bank"},
                                        ]
                                    }
                                }
                            },
                        },
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            },
            "components": {
                "schemas": {
                    "Card": {
                        "type": "object",
                        "required": ["pan", "cvv"],
                        "properties": {"pan": {"type": "string"}, "cvv": {"type": "string"}},
                    },
                    "Bank": {"type": "object", "properties": {"iban": {"type": "string"}}},
                }
            },
        }
    )
    cases.append(
        BenchmarkCase(
            case_id="oneof_matched_variant_inner_breaking",
            category="polymorphic_breaking",
            old_spec=oneof_inner_old,
            new_spec=oneof_inner_new,
            fmt="json",
            expected_breaking_kinds=("required_field_added",),
            expected_warning_count=0,
            expected_semver="major",
            direction_sensitive=False,
            notes="Matched oneOf variant Card adds required cvv field.",
        )
    )

    # 15: additionalProperties=false, uniqueItems=true, multipleOf tightened
    strict_old = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Strict", "version": "1.0.0"},
            "paths": {
                "/batch": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "step": {"type": "number", "multipleOf": 0.5},
                                            "ids": {"type": "array", "items": {"type": "string"}},
                                        },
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
    strict_new = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Strict", "version": "2.0.0"},
            "paths": {
                "/batch": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "additionalProperties": False,
                                        "properties": {
                                            "step": {"type": "number", "multipleOf": 1.0},
                                            "ids": {"type": "array", "uniqueItems": True, "items": {"type": "string"}},
                                        },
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
            case_id="additional_props_unique_multiple_of",
            category="constraint_breaking",
            old_spec=strict_old,
            new_spec=strict_new,
            fmt="json",
            expected_breaking_kinds=("constraint_narrowed", "constraint_narrowed", "constraint_narrowed"),
            expected_warning_count=0,
            expected_semver="major",
            direction_sensitive=False,
            notes="additionalProperties: false + uniqueItems: true + multipleOf 0.5->1.0.",
        )
    )

    # 16: OpenAPI 3.1 nullable array type narrowed + const changed
    oas31_old = _json_str(
        {
            "openapi": "3.1.0",
            "info": {"title": "OAS31", "version": "1.0.0"},
            "paths": {
                "/events": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {"note": {"type": ["string", "null"]}},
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
                                            "properties": {"schema_ver": {"type": "string", "const": "v1"}},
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
    oas31_new = _json_str(
        {
            "openapi": "3.1.0",
            "info": {"title": "OAS31", "version": "2.0.0"},
            "paths": {
                "/events": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {"note": {"type": "string"}},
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
                                            "properties": {"schema_ver": {"type": "string", "const": "v2"}},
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
            case_id="openapi31_nullable_and_const",
            category="mixed_breaking",
            old_spec=oas31_old,
            new_spec=oas31_new,
            fmt="json",
            expected_breaking_kinds=("nullability_changed", "type_changed"),
            expected_warning_count=0,
            expected_semver="major",
            direction_sensitive=True,
            notes="OpenAPI 3.1 type:['string','null']->'string' in request + const v1->v2 in response.",
        )
    )

    # 17: Deprecation warnings + optional query param (minor, non-breaking)
    dep_old = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Search", "version": "1.0.0"},
            "paths": {
                "/search": {
                    "get": {
                        "parameters": [
                            {"name": "q", "in": "query", "required": True, "schema": {"type": "string"}}
                        ],
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            },
        }
    )
    dep_new = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Search", "version": "1.1.0"},
            "paths": {
                "/search": {
                    "get": {
                        "deprecated": True,
                        "parameters": [
                            {"name": "q", "in": "query", "required": True, "deprecated": True, "schema": {"type": "string"}},
                            {"name": "page", "in": "query", "required": False, "schema": {"type": "integer"}},
                        ],
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            },
        }
    )
    cases.append(
        BenchmarkCase(
            case_id="deprecated_operation_and_param",
            category="warning_evolution",
            old_spec=dep_old,
            new_spec=dep_new,
            fmt="json",
            expected_breaking_kinds=(),
            expected_warning_count=2,
            expected_semver="minor",
            direction_sensitive=False,
            notes="Operation & query param marked deprecated + optional param added (2 warnings, 0 breaking).",
        )
    )

    # 18: Known limitation probe — external file $ref cannot be dereferenced locally
    ext_old = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Shipping", "version": "1.0.0"},
            "paths": {
                "/shipments": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {"$ref": "./common/address_v1.yaml#/Address"}
                                }
                            },
                        },
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            },
        }
    )
    ext_new = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Shipping", "version": "2.0.0"},
            "paths": {
                "/shipments": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {"$ref": "./common/address_v2.yaml#/Address"}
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
            case_id="external_file_ref_limitation",
            category="limitation_probe",
            old_spec=ext_old,
            new_spec=ext_new,
            fmt="json",
            expected_breaking_kinds=("required_field_added",),
            expected_warning_count=0,
            expected_semver="major",
            direction_sensitive=False,
            notes="Known limitation probe: external file $ref target changes cannot be fetched from disk/HTTP.",
        )
    )

    # 19: Security auth added on public endpoint & OAuth scope narrowed on inherited endpoint
    sec_old = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Admin API", "version": "1.0.0"},
            "security": [{"OAuth2": ["read"]}],
            "paths": {
                "/healthz": {"get": {"security": [], "responses": {"200": {"description": "ok"}}}},
                "/audit": {"get": {"responses": {"200": {"description": "ok"}}}},
            },
        }
    )
    sec_new = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Admin API", "version": "2.0.0"},
            "security": [{"OAuth2": ["read", "audit:export"]}],
            "paths": {
                "/healthz": {
                    "get": {
                        "security": [{"BearerAuth": []}],
                        "responses": {"200": {"description": "ok"}},
                    }
                },
                "/audit": {"get": {"responses": {"200": {"description": "ok"}}}},
            },
        }
    )
    cases.append(
        BenchmarkCase(
            case_id="security_auth_added_and_scope_narrowed",
            category="security_breaking",
            old_spec=sec_old,
            new_spec=sec_new,
            fmt="json",
            expected_breaking_kinds=("security_scope_narrowed", "security_requirement_added"),
            expected_warning_count=0,
            expected_semver="major",
            direction_sensitive=False,
            notes="Public endpoint adds BearerAuth and inherited endpoint narrows OAuth2 scopes.",
        )
    )

    # 20: Alternative OR security option added (safe, backward-compatible)
    sec_alt_old = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Partner API", "version": "1.0.0"},
            "paths": {
                "/partners": {
                    "get": {
                        "security": [{"ApiKey": []}],
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            },
        }
    )
    sec_alt_new = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Partner API", "version": "1.1.0"},
            "paths": {
                "/partners": {
                    "get": {
                        "security": [{"ApiKey": []}, {"BearerAuth": []}],
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            },
        }
    )
    cases.append(
        BenchmarkCase(
            case_id="security_alternative_auth_added_safe",
            category="safe_evolution",
            old_spec=sec_alt_old,
            new_spec=sec_alt_new,
            fmt="json",
            expected_breaking_kinds=(),
            expected_warning_count=0,
            expected_semver="minor",
            direction_sensitive=True,
            notes="Adds alternative BearerAuth OR branch while preserving ApiKey (safe).",
        )
    )

    # 21: Path parameter renamed + inner response breaking field removed
    p_ren_old = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Orders API", "version": "1.0.0"},
            "paths": {
                "/orders/{orderId}": {
                    "get": {
                        "parameters": [
                            {"name": "orderId", "in": "path", "required": True, "schema": {"type": "string"}}
                        ],
                        "responses": {
                            "200": {
                                "description": "ok",
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "type": "object",
                                            "required": ["order_id", "legacy_code"],
                                            "properties": {
                                                "order_id": {"type": "string"},
                                                "legacy_code": {"type": "string"},
                                            },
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
    p_ren_new = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Orders API", "version": "2.0.0"},
            "paths": {
                "/orders/{order_id}": {
                    "get": {
                        "parameters": [
                            {"name": "order_id", "in": "path", "required": True, "schema": {"type": "string"}}
                        ],
                        "responses": {
                            "200": {
                                "description": "ok",
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "type": "object",
                                            "required": ["order_id"],
                                            "properties": {"order_id": {"type": "string"}},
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
            case_id="path_param_renamed_with_inner_change",
            category="path_templating",
            old_spec=p_ren_old,
            new_spec=p_ren_new,
            fmt="json",
            expected_breaking_kinds=("path_param_renamed", "required_field_removed"),
            expected_warning_count=0,
            expected_semver="major",
            direction_sensitive=False,
            notes="Path template {orderId}->{order_id} paired so inner response field removal is also caught.",
        )
    )

    # 22: oneOf component $ref renamed with identical schema structure (cosmetic noop)
    oneof_ren_old = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Checkout", "version": "1.0.0"},
            "paths": {
                "/methods": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "oneOf": [
                                            {"$ref": "#/components/schemas/CardOld"},
                                            {"$ref": "#/components/schemas/BankOld"},
                                        ]
                                    }
                                }
                            },
                        },
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            },
            "components": {
                "schemas": {
                    "CardOld": {
                        "type": "object",
                        "required": ["pan"],
                        "properties": {"pan": {"type": "string"}},
                    },
                    "BankOld": {
                        "type": "object",
                        "required": ["iban"],
                        "properties": {"iban": {"type": "string"}},
                    },
                }
            },
        }
    )
    oneof_ren_new = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Checkout", "version": "1.0.1"},
            "paths": {
                "/methods": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "oneOf": [
                                            {"$ref": "#/components/schemas/CardV2"},
                                            {"$ref": "#/components/schemas/BankV2"},
                                        ]
                                    }
                                }
                            },
                        },
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            },
            "components": {
                "schemas": {
                    "CardV2": {
                        "type": "object",
                        "required": ["pan"],
                        "properties": {"pan": {"type": "string"}},
                    },
                    "BankV2": {
                        "type": "object",
                        "required": ["iban"],
                        "properties": {"iban": {"type": "string"}},
                    },
                }
            },
        }
    )
    cases.append(
        BenchmarkCase(
            case_id="oneof_component_ref_renamed_equiv",
            category="cosmetic_noop",
            old_spec=oneof_ren_old,
            new_spec=oneof_ren_new,
            fmt="json",
            expected_breaking_kinds=(),
            expected_warning_count=0,
            expected_semver="none",
            direction_sensitive=False,
            notes="oneOf $ref components renamed with identical structural fingerprint (no breaking/warning).",
        )
    )

    # 23: Response header removed (breaking) + new response header added (safe)
    hdr_old = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Quota API", "version": "1.0.0"},
            "paths": {
                "/quota": {
                    "get": {
                        "responses": {
                            "200": {
                                "description": "ok",
                                "headers": {
                                    "X-RateLimit-Remaining": {"schema": {"type": "integer"}}
                                },
                            }
                        }
                    }
                }
            },
        }
    )
    hdr_new = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Quota API", "version": "2.0.0"},
            "paths": {
                "/quota": {
                    "get": {
                        "responses": {
                            "200": {
                                "description": "ok",
                                "headers": {
                                    "X-Trace-Id": {"schema": {"type": "string", "format": "uuid"}}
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
            case_id="response_header_removed_and_added",
            category="response_breaking",
            old_spec=hdr_old,
            new_spec=hdr_new,
            fmt="json",
            expected_breaking_kinds=("header_removed",),
            expected_warning_count=0,
            expected_semver="major",
            direction_sensitive=False,
            notes="200 response drops X-RateLimit-Remaining (breaking) and adds X-Trace-Id (safe).",
        )
    )

    # 24: Response maxLength widened -> warning (direction-sensitive)
    resp_wide_old = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Notes API", "version": "1.0.0"},
            "paths": {
                "/notes": {
                    "get": {
                        "responses": {
                            "200": {
                                "description": "ok",
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "type": "object",
                                            "properties": {"summary": {"type": "string", "maxLength": 50}},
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
    resp_wide_new = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Notes API", "version": "1.1.0"},
            "paths": {
                "/notes": {
                    "get": {
                        "responses": {
                            "200": {
                                "description": "ok",
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "type": "object",
                                            "properties": {"summary": {"type": "string", "maxLength": 200}},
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
            case_id="response_constraint_widened_warning",
            category="warning_evolution",
            old_spec=resp_wide_old,
            new_spec=resp_wide_new,
            fmt="json",
            expected_breaking_kinds=(),
            expected_warning_count=1,
            expected_semver="minor",
            direction_sensitive=True,
            notes="Response field maxLength 50->200 warns fixed-buffer consumers (whereas request widening is safe).",
        )
    )

    # 25: Request minProperties / maxProperties tightened
    props_old = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Metadata API", "version": "1.0.0"},
            "paths": {
                "/metadata": {
                    "put": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "minProperties": 1,
                                        "maxProperties": 10,
                                        "additionalProperties": {"type": "string"},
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
    props_new = _json_str(
        {
            "openapi": "3.0.3",
            "info": {"title": "Metadata API", "version": "2.0.0"},
            "paths": {
                "/metadata": {
                    "put": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "minProperties": 2,
                                        "maxProperties": 4,
                                        "additionalProperties": {"type": "string"},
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
            case_id="min_max_properties_request_narrowed",
            category="json_schema_constraints",
            old_spec=props_old,
            new_spec=props_new,
            fmt="json",
            expected_breaking_kinds=("constraint_narrowed", "constraint_narrowed"),
            expected_warning_count=0,
            expected_semver="major",
            direction_sensitive=True,
            notes="Request object tightens minProperties 1->2 and maxProperties 10->4.",
        )
    )

    # 26: Second known limitation probe — JSON Schema conditional if/then/else subschemas
    cond_old = _json_str(
        {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "type": "object",
            "properties": {
                "country": {"type": "string"},
                "postal_code": {"type": "string"},
            },
        }
    )
    cond_new = _json_str(
        {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "type": "object",
            "properties": {
                "country": {"type": "string"},
                "postal_code": {"type": "string"},
            },
            "if": {"properties": {"country": {"const": "US"}}},
            "then": {"required": ["postal_code"]},
        }
    )
    cases.append(
        BenchmarkCase(
            case_id="conditional_if_then_else_limitation",
            category="limitation_probe",
            old_spec=cond_old,
            new_spec=cond_new,
            fmt="json",
            expected_breaking_kinds=("required_field_added",),
            expected_warning_count=0,
            expected_semver="major",
            direction_sensitive=False,
            notes="Known limitation probe: JSON Schema if/then/else conditional requirements are not evaluated.",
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
        "warning_count": 0,
        "breaking_items": breaking_hits,
        "text_hunk_lines": len(hunks),
        "recommended_semver": semver,
    }


def baseline_canonical_structural_diff(old_text: str, new_text: str) -> dict[str, Any]:
    """Stronger baseline: Canonical AST structural diff ignoring formatting/docs/key order.

    Unlike naive line/dict diff:
    - Immune to YAML<->JSON reformatting, whitespace, key reordering, and doc edits (`info`, `description`, `summary`, `title`, `examples`).
    - Distinguishes `enum` shrinkage (warning) from additions (safe).
    Still lacks $ref resolution across renames, allOf flattening equivalence, readOnly/writeOnly,
    and request-vs-response directionality.
    """
    doc_ignore = {"info", "description", "summary", "title", "example", "examples", "tags", "$schema"}

    def normalize(node: Any) -> Any:
        if isinstance(node, dict):
            return {
                k: normalize(node[k])
                for k in sorted(node)
                if k not in doc_ignore
            }
        if isinstance(node, list):
            return [normalize(item) for item in node]
        return node

    old_norm = normalize(yaml.safe_load(old_text))
    new_norm = normalize(yaml.safe_load(new_text))

    breaking_hits: list[str] = []
    warning_hits: list[str] = []
    safe_hits: list[str] = []

    def walk(a: Any, b: Any, trail: str) -> None:
        if isinstance(a, dict) and isinstance(b, dict):
            for k in sorted(set(a) | set(b)):
                sub_trail = f"{trail}.{k}" if trail else str(k)
                if k not in b:
                    breaking_hits.append(f"removed:{sub_trail}")
                elif k not in a:
                    if k in ("required", "pattern", "maxLength", "minLength", "minimum", "maximum", "additionalProperties", "uniqueItems", "multipleOf", "deprecated"):
                        if k == "deprecated":
                            warning_hits.append(f"deprecated:{sub_trail}")
                        else:
                            breaking_hits.append(f"added_constraint:{sub_trail}")
                    else:
                        safe_hits.append(f"added:{sub_trail}")
                else:
                    walk(a[k], b[k], sub_trail)
        elif isinstance(a, list) and isinstance(b, list):
            if trail.endswith("required"):
                if set(b) - set(a):
                    breaking_hits.append(f"required_added:{trail}")
                elif set(a) - set(b):
                    safe_hits.append(f"required_relaxed:{trail}")
            elif trail.endswith("enum"):
                if set(a) - set(b):
                    warning_hits.append(f"enum_removed:{trail}")
                if set(b) - set(a):
                    safe_hits.append(f"enum_added:{trail}")
            elif a != b:
                breaking_hits.append(f"list_changed:{trail}")
        elif a != b:
            if trail.endswith("responses") or ".responses." in trail and trail.split(".")[-1].isdigit():
                warning_hits.append(f"status_changed:{trail}")
            elif any(tok in trail for tok in (".type", ".minimum", ".maximum", ".maxLength", ".minLength", ".pattern", ".multipleOf", ".required", ".const", ".$ref")):
                breaking_hits.append(f"value_changed:{trail}")
            else:
                safe_hits.append(f"meta_changed:{trail}")

    walk(old_norm, new_norm, "")

    if breaking_hits:
        semver = "major"
    elif warning_hits or safe_hits:
        semver = "minor"
    else:
        semver = "none"

    return {
        "breaking_count": len(breaking_hits),
        "warning_count": len(warning_hits),
        "breaking_items": breaking_hits,
        "recommended_semver": semver,
    }


def _score_breaking_counts(predicted: int, expected: int) -> tuple[int, int, int]:
    tp = min(predicted, expected)
    fp = max(0, predicted - expected)
    fn = max(0, expected - predicted)
    return tp, fp, fn


def _score_kind_multiset(predicted_kinds: list[str], expected_kinds: tuple[str, ...]) -> tuple[int, int, int]:
    pred_c = Counter(predicted_kinds)
    exp_c = Counter(expected_kinds)
    tp = sum((pred_c & exp_c).values())
    fp = sum((pred_c - exp_c).values())
    fn = sum((exp_c - pred_c).values())
    return tp, fp, fn


def _evaluate_system(
    cases: list[BenchmarkCase], runner_fn
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    brk_tp = brk_fp = brk_fn = 0
    kind_tp = kind_fp = kind_fn = 0
    warn_tp = warn_fp = warn_fn = 0
    semver_ok = 0
    exact_case_ok = 0
    dir_ok = 0
    dir_total = 0
    cosmetic_fp_cases = 0
    cosmetic_or_safe_total = 0
    has_kind_predictions = False
    times_ms: list[float] = []
    rows: list[dict[str, Any]] = []

    for case in cases:
        t0 = time.perf_counter()
        res = runner_fn(case)
        t1 = time.perf_counter()
        elapsed_ms = (t1 - t0) * 1000.0
        times_ms.append(elapsed_ms)

        exp_brk = len(case.expected_breaking_kinds)
        pred_brk = res["breaking_count"]
        tp, fp, fn = _score_breaking_counts(pred_brk, exp_brk)
        brk_tp += tp
        brk_fp += fp
        brk_fn += fn

        pred_kinds = res.get("breaking_kinds")
        if pred_kinds is not None:
            has_kind_predictions = True
            ktp, kfp, kfn = _score_kind_multiset(pred_kinds, case.expected_breaking_kinds)
            kind_tp += ktp
            kind_fp += kfp
            kind_fn += kfn
            kinds_match = Counter(pred_kinds) == Counter(case.expected_breaking_kinds)
        else:
            kinds_match = pred_brk == exp_brk

        exp_warn = case.expected_warning_count
        pred_warn = res["warning_count"]
        wtp, wfp, wfn = _score_breaking_counts(pred_warn, exp_warn)
        warn_tp += wtp
        warn_fp += wfp
        warn_fn += wfn

        if res["recommended_semver"] == case.expected_semver:
            semver_ok += 1

        if (
            pred_brk == exp_brk
            and pred_warn == exp_warn
            and res["recommended_semver"] == case.expected_semver
            and kinds_match
        ):
            exact_case_ok += 1

        if case.direction_sensitive:
            dir_total += 1
            if pred_brk == exp_brk and pred_warn == exp_warn and res["recommended_semver"] == case.expected_semver:
                dir_ok += 1

        if exp_brk == 0:
            cosmetic_or_safe_total += 1
            if pred_brk > 0 or (case.expected_semver == "none" and res["recommended_semver"] != "none"):
                cosmetic_fp_cases += 1

        rows.append(
            {
                "case_id": case.case_id,
                "breaking": pred_brk,
                "warning": pred_warn,
                "semver": res["recommended_semver"],
                "risk": res.get("risk_score", "-"),
                "ms": round(elapsed_ms, 3),
            }
        )

    def prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
        p = tp / (tp + fp) if (tp + fp) else 0.0
        r = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = (2 * p * r / (p + r)) if (p + r) else 0.0
        return round(p * 100, 1), round(r * 100, 1), round(f1 * 100, 1)

    bp, br, bf1 = prf(brk_tp, brk_fp, brk_fn)
    wp, wr, wf1 = prf(warn_tp, warn_fp, warn_fn)
    kp, kr, kf1 = prf(kind_tp, kind_fp, kind_fn) if has_kind_predictions else (None, None, None)

    sorted_times = sorted(times_ms)
    p95_idx = max(0, min(len(sorted_times) - 1, math.ceil(0.95 * len(sorted_times)) - 1))

    metrics = {
        "tp": brk_tp,
        "fp": brk_fp,
        "fn": brk_fn,
        "precision_pct": bp,
        "recall_pct": br,
        "f1_pct": bf1,
        "kind_precision_pct": kp,
        "kind_recall_pct": kr,
        "kind_f1_pct": kf1,
        "warning_precision_pct": wp,
        "warning_recall_pct": wr,
        "warning_f1_pct": wf1,
        "non_breaking_false_alarm_cases": cosmetic_fp_cases,
        "non_breaking_false_alarm_pct": round(cosmetic_fp_cases / cosmetic_or_safe_total * 100, 1),
        "direction_aware_correct": dir_ok,
        "direction_aware_total": dir_total,
        "direction_aware_pct": round(dir_ok / dir_total * 100, 1) if dir_total else 0.0,
        "semver_correct": semver_ok,
        "semver_accuracy_pct": round(semver_ok / len(cases) * 100, 1),
        "exact_case_correct": exact_case_ok,
        "exact_case_pct": round(exact_case_ok / len(cases) * 100, 1),
        "avg_latency_ms": round(sum(times_ms) / len(times_ms), 3),
        "p95_latency_ms": round(sorted_times[p95_idx], 3),
    }
    return metrics, rows


def run_experiment() -> dict[str, Any]:
    cases = build_benchmark()

    base_metrics, base_rows = _evaluate_system(
        cases, lambda c: baseline_naive_diff(c.old_spec, c.new_spec)
    )
    canon_metrics, canon_rows = _evaluate_system(
        cases, lambda c: baseline_canonical_structural_diff(c.old_spec, c.new_spec)
    )

    def _cd_runner(c: BenchmarkCase) -> dict[str, Any]:
        res, _ = compute_diff(c.old_spec, c.new_spec, fmt=c.fmt)
        return {
            "breaking_count": res["summary"]["breaking"],
            "breaking_kinds": [ch["kind"] for ch in res["changes"] if ch["level"] == "breaking"],
            "warning_count": res["summary"]["warning"],
            "recommended_semver": res["recommended_semver"],
            "risk_score": res["risk_score"],
        }

    cd_metrics, cd_rows = _evaluate_system(cases, _cd_runner)

    per_case: list[dict[str, Any]] = []
    for idx, case in enumerate(cases):
        per_case.append(
            {
                "case_id": case.case_id,
                "category": case.category,
                "expected_breaking": len(case.expected_breaking_kinds),
                "expected_warning": case.expected_warning_count,
                "expected_semver": case.expected_semver,
                "baseline_naive_breaking": base_rows[idx]["breaking"],
                "baseline_naive_semver": base_rows[idx]["semver"],
                "baseline_canon_breaking": canon_rows[idx]["breaking"],
                "baseline_canon_warning": canon_rows[idx]["warning"],
                "baseline_canon_semver": canon_rows[idx]["semver"],
                "contractdiff_breaking": cd_rows[idx]["breaking"],
                "contractdiff_warning": cd_rows[idx]["warning"],
                "contractdiff_semver": cd_rows[idx]["semver"],
                "contractdiff_risk": cd_rows[idx]["risk"],
                "notes": case.notes,
            }
        )

    return {
        "total_cases": len(cases),
        "non_breaking_cases": sum(1 for c in cases if len(c.expected_breaking_kinds) == 0),
        "direction_sensitive_cases": sum(1 for c in cases if c.direction_sensitive),
        "baseline": base_metrics,
        "canonical_baseline": canon_metrics,
        "contractdiff": cd_metrics,
        "cases": per_case,
    }


if __name__ == "__main__":
    report = run_experiment()
    b = report["baseline"]
    s = report["canonical_baseline"]
    c = report["contractdiff"]
    n = report["total_cases"]
    nb = report["non_breaking_cases"]
    ds = report["direction_sensitive_cases"]
    print("=== Controlled Experiment: Two Baselines vs ContractDiff ===")
    print(f"Benchmark: {n} labeled OpenAPI 3.x / JSON Schema v1->v2 pairs | Cost: $0.00 (local CPU)")
    for name, m in (
        ("Baseline-1 (Naive+Text)", b),
        ("Baseline-2 (Canonical )", s),
        ("ContractDiff (Semantic)", c),
    ):
        kind_str = f" | Kind F1: {m['kind_f1_pct']}%" if m.get("kind_f1_pct") is not None else ""
        print(
            f"{name} -> Breaking P/R/F1: {m['precision_pct']}%/{m['recall_pct']}%/{m['f1_pct']}%{kind_str} "
            f"| Warn F1: {m['warning_f1_pct']}% "
            f"| False-Alarm: {m['non_breaking_false_alarm_pct']}% ({m['non_breaking_false_alarm_cases']}/{nb}) "
            f"| Dir-Aware: {m['direction_aware_pct']}% ({m['direction_aware_correct']}/{ds}) "
            f"| SemVer: {m['semver_accuracy_pct']}% ({m['semver_correct']}/{n}) "
            f"| Exact-Case: {m['exact_case_pct']}% ({m['exact_case_correct']}/{n}) "
            f"| Avg/P95: {m['avg_latency_ms']}/{m['p95_latency_ms']} ms"
        )
    print("\n--- Per-case breakdown ---")
    for row in report["cases"]:
        print(
            f"[{row['case_id']}] exp=({row['expected_breaking']}b,{row['expected_warning']}w,{row['expected_semver']:5s}) | "
            f"naive=({row['baseline_naive_breaking']}b,{row['baseline_naive_semver']:5s}) | "
            f"canon=({row['baseline_canon_breaking']}b,{row['baseline_canon_warning']}w,{row['baseline_canon_semver']:5s}) | "
            f"cd=({row['contractdiff_breaking']}b,{row['contractdiff_warning']}w,{row['contractdiff_semver']:5s},risk={row['contractdiff_risk']})"
        )
