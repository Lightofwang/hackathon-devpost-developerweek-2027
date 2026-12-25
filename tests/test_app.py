"""Unit and integration tests for ContractDiff."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))

from app.diff_engine import SpecParseError, compute_diff  # noqa: E402
from app.mock_gen import generate_mock_responses  # noqa: E402
from main import app  # noqa: E402


def _make_openapi(paths: dict, schemas: dict | None = None) -> str:
    doc = {
        "openapi": "3.0.3",
        "info": {"title": "Test API", "version": "1.0.0"},
        "paths": paths,
    }
    if schemas:
        doc["components"] = {"schemas": schemas}
    return json.dumps(doc)


class TestDiffEngineRules(unittest.TestCase):
    def test_deleted_path_is_breaking(self):
        old_spec = _make_openapi(
            {
                "/items": {"get": {"responses": {"200": {"description": "ok"}}}},
                "/legacy": {"get": {"responses": {"200": {"description": "ok"}}}},
            }
        )
        new_spec = _make_openapi(
            {"/items": {"get": {"responses": {"200": {"description": "ok"}}}}}
        )
        result, _ = compute_diff(old_spec, new_spec, fmt="json")
        self.assertGreaterEqual(result["summary"]["breaking"], 1)
        kinds = [(c["level"], c["kind"], c["path"]) for c in result["changes"]]
        self.assertIn(("breaking", "path_removed", "/legacy"), kinds)
        self.assertGreaterEqual(result["risk_score"], 25)
        self.assertEqual(result["recommended_semver"], "major")

    def test_new_optional_field_is_safe(self):
        old_spec = _make_openapi(
            {
                "/users": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "required": ["email"],
                                        "properties": {"email": {"type": "string"}},
                                    }
                                }
                            },
                        },
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            }
        )
        new_spec = _make_openapi(
            {
                "/users": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "required": ["email"],
                                        "properties": {
                                            "email": {"type": "string"},
                                            "nickname": {"type": "string"},
                                        },
                                    }
                                }
                            },
                        },
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            }
        )
        result, _ = compute_diff(old_spec, new_spec, fmt="json")
        self.assertEqual(result["summary"]["breaking"], 0)
        self.assertEqual(result["summary"]["safe"], 1)
        self.assertEqual(result["changes"][0]["level"], "safe")
        self.assertEqual(result["changes"][0]["kind"], "optional_field_added")
        self.assertEqual(result["risk_score"], 0)

    def test_type_change_and_narrowing_are_breaking(self):
        old_spec = _make_openapi(
            {
                "/orders": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "amount": {"type": "number"},
                                            "code": {"type": "string"},
                                        },
                                    }
                                }
                            },
                        },
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            }
        )
        new_spec = _make_openapi(
            {
                "/orders": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "amount": {"type": "integer"},
                                            "code": {"type": "integer"},
                                        },
                                    }
                                }
                            },
                        },
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            }
        )
        result, _ = compute_diff(old_spec, new_spec, fmt="json")
        self.assertEqual(result["summary"]["breaking"], 2)
        kinds = {c["kind"] for c in result["changes"]}
        self.assertEqual(kinds, {"type_narrowed", "type_changed"})
        for ch in result["changes"]:
            self.assertEqual(ch["migration"]["semver_bump"], "major")
            self.assertTrue(ch["migration"]["client_action"])

    def test_enum_value_removed_and_status_change_are_warning(self):
        old_spec = _make_openapi(
            {
                "/tasks": {
                    "post": {
                        "requestBody": {
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "priority": {
                                                "type": "string",
                                                "enum": ["low", "medium", "high"],
                                            }
                                        },
                                    }
                                }
                            }
                        },
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            }
        )
        new_spec = _make_openapi(
            {
                "/tasks": {
                    "post": {
                        "requestBody": {
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "priority": {
                                                "type": "string",
                                                "enum": ["medium", "high"],
                                            }
                                        },
                                    }
                                }
                            }
                        },
                        "responses": {"201": {"description": "created"}},
                    }
                }
            }
        )
        result, _ = compute_diff(old_spec, new_spec, fmt="json")
        self.assertEqual(result["summary"]["breaking"], 0)
        self.assertEqual(result["summary"]["warning"], 2)
        kinds = {(c["level"], c["kind"]) for c in result["changes"]}
        self.assertIn(("warning", "enum_value_removed"), kinds)
        self.assertIn(("warning", "status_code_changed"), kinds)

    def test_standalone_json_schema_diff(self):
        old_schema = json.dumps(
            {
                "$schema": "https://json-schema.org/draft/2020-12/schema",
                "type": "object",
                "required": ["id"],
                "properties": {"id": {"type": "string"}},
            }
        )
        new_schema = json.dumps(
            {
                "$schema": "https://json-schema.org/draft/2020-12/schema",
                "type": "object",
                "required": ["id", "tenant_id"],
                "properties": {
                    "id": {"type": "string"},
                    "tenant_id": {"type": "string"},
                },
            }
        )
        result, new_doc = compute_diff(old_schema, new_schema, fmt="json")
        self.assertEqual(result["summary"]["breaking"], 1)
        self.assertEqual(result["changes"][0]["kind"], "required_field_added")
        mock = generate_mock_responses(new_doc)
        self.assertIn("tenant_id", mock["sample"])


class TestMockGenerator(unittest.TestCase):
    def test_mock_generation_resolves_refs_enums_and_formats(self):
        spec = _make_openapi(
            {
                "/invoices": {
                    "get": {
                        "responses": {
                            "200": {
                                "description": "Invoice",
                                "content": {
                                    "application/json": {
                                        "schema": {"$ref": "#/components/schemas/Invoice"}
                                    }
                                },
                            }
                        }
                    }
                }
            },
            schemas={
                "Invoice": {
                    "type": "object",
                    "properties": {
                        "invoice_id": {"type": "string", "format": "uuid"},
                        "status": {"type": "string", "enum": ["issued", "paid"]},
                        "amount": {"type": "integer", "minimum": 100},
                        "lines": {
                            "type": "array",
                            "items": {"$ref": "#/components/schemas/LineItem"},
                        },
                    },
                },
                "LineItem": {
                    "type": "object",
                    "properties": {
                        "sku": {"type": "string"},
                        "qty": {"type": "integer"},
                    },
                },
            },
        )
        mock = generate_mock_responses(json.loads(spec))
        self.assertEqual(mock["primary_endpoint"], "GET /invoices")
        sample = mock["sample"]
        self.assertEqual(sample["status"], "issued")
        self.assertIsInstance(sample["amount"], int)
        self.assertGreaterEqual(sample["amount"], 100)
        self.assertEqual(len(sample["invoice_id"]), 36)
        self.assertIsInstance(sample["lines"], list)
        self.assertIn("sku", sample["lines"][0])


class TestInvalidInputAndAPI(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_health_and_frontend_and_examples(self):
        resp = self.client.get("/api/health")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["status"], "ok")

        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn("ContractDiff", page.text)

        exs = self.client.get("/api/examples")
        self.assertEqual(exs.status_code, 200)
        examples = exs.json()["examples"]
        self.assertEqual(len(examples), 3)

        for ex in examples:
            diff_resp = self.client.post(
                "/api/diff",
                json={"old": ex["old"], "new": ex["new"], "format": "auto"},
            )
            self.assertEqual(diff_resp.status_code, 200)
            body = diff_resp.json()
            self.assertIn("risk_score", body)
            self.assertIn("summary", body)
            self.assertIn("changes", body)
            self.assertIn("mock", body)

    def test_invalid_json_returns_line_and_side(self):
        bad_json = '{\n  "openapi": "3.0.3",\n  "paths": {\n}'
        good_json = _make_openapi({"/ping": {"get": {"responses": {"200": {"description": "ok"}}}}})
        resp = self.client.post(
            "/api/diff",
            json={"old": bad_json, "new": good_json, "format": "json"},
        )
        self.assertEqual(resp.status_code, 400)
        err = resp.json()
        self.assertEqual(err["side"], "old")
        self.assertIsNotNone(err["line"])
        self.assertIn("JSON", err["error"])

    def test_invalid_yaml_returns_line_and_side(self):
        good_yaml = "openapi: 3.0.3\npaths:\n  /ping:\n    get:\n      responses:\n        '200':\n          description: ok\n"
        bad_yaml = "openapi: 3.0.3\npaths:\n  /ping:\n    get: [unclosed\n"
        resp = self.client.post(
            "/api/diff",
            json={"old": good_yaml, "new": bad_yaml, "format": "yaml"},
        )
        self.assertEqual(resp.status_code, 400)
        err = resp.json()
        self.assertEqual(err["side"], "new")
        self.assertIsNotNone(err["line"])
        self.assertIn("YAML", err["error"])

    def test_empty_and_non_openapi_input_raise_friendly_error(self):
        with self.assertRaises(SpecParseError) as ctx:
            compute_diff("   ", "openapi: 3.0.3\npaths: {}", fmt="yaml")
        self.assertEqual(ctx.exception.side, "old")

        with self.assertRaises(SpecParseError) as ctx2:
            compute_diff("hello: world\nfoo: bar", "openapi: 3.0.3\npaths: {}", fmt="yaml")
        self.assertEqual(ctx2.exception.side, "old")
        self.assertEqual(ctx2.exception.field, "openapi/paths")

    def test_non_mapping_path_or_operation_returns_400_with_location(self):
        good_yaml = "openapi: 3.0.3\npaths:\n  /ping:\n    get:\n      responses:\n        '200':\n          description: ok\n"
        bad_path_yaml = "openapi: 3.0.3\npaths:\n  /users: 123\n"
        resp1 = self.client.post(
            "/api/diff",
            json={"old": bad_path_yaml, "new": good_yaml, "format": "yaml"},
        )
        self.assertEqual(resp1.status_code, 400)
        err1 = resp1.json()
        self.assertEqual(err1["side"], "old")
        self.assertEqual(err1["field"], "paths./users")
        self.assertEqual(err1["line"], 3)

        bad_op_yaml = "openapi: 3.0.3\npaths:\n  /users:\n    get: 456\n"
        resp2 = self.client.post(
            "/api/diff",
            json={"old": good_yaml, "new": bad_op_yaml, "format": "yaml"},
        )
        self.assertEqual(resp2.status_code, 400)
        err2 = resp2.json()
        self.assertEqual(err2["side"], "new")
        self.assertEqual(err2["field"], "paths./users.get")
        self.assertEqual(err2["line"], 4)


class TestExtendedSemanticRules(unittest.TestCase):
    def test_oneof_variant_removed_is_breaking(self):
        old_spec = _make_openapi(
            {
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
            schemas={
                "Card": {"type": "object", "properties": {"pan": {"type": "string"}}},
                "Bank": {"type": "object", "properties": {"iban": {"type": "string"}}},
            },
        )
        new_spec = _make_openapi(
            {
                "/pay": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "oneOf": [
                                            {"$ref": "#/components/schemas/Card"},
                                        ]
                                    }
                                }
                            },
                        },
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            },
            schemas={
                "Card": {"type": "object", "properties": {"pan": {"type": "string"}}},
            },
        )
        result, _ = compute_diff(old_spec, new_spec, fmt="json")
        kinds = [(c["level"], c["kind"]) for c in result["changes"]]
        self.assertIn(("breaking", "variant_removed"), kinds)

    def test_newly_added_request_constraint_is_breaking(self):
        old_spec = _make_openapi(
            {
                "/notes": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {"title": {"type": "string"}},
                                    }
                                }
                            },
                        },
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            }
        )
        new_spec = _make_openapi(
            {
                "/notes": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "title": {"type": "string", "maxLength": 80}
                                        },
                                    }
                                }
                            },
                        },
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            }
        )
        result, _ = compute_diff(old_spec, new_spec, fmt="json")
        self.assertEqual(result["summary"]["breaking"], 1)
        self.assertEqual(result["changes"][0]["kind"], "constraint_narrowed")

    def test_mixed_2xx_and_non_2xx_status_changes_and_examples_mock(self):
        old_spec = _make_openapi(
            {
                "/jobs": {
                    "post": {
                        "responses": {
                            "200": {"description": "ok"},
                            "404": {"description": "not found"},
                        }
                    }
                }
            }
        )
        new_spec = _make_openapi(
            {
                "/jobs": {
                    "post": {
                        "responses": {
                            "201": {
                                "description": "created",
                                "content": {
                                    "application/json": {
                                        "examples": {
                                            "queued": {"value": {"job_id": "job_123", "queued": True}}
                                        }
                                    }
                                },
                            }
                        }
                    }
                }
            }
        )
        result, new_doc = compute_diff(old_spec, new_spec, fmt="json")
        details = [c["detail"] for c in result["changes"]]
        self.assertTrue(any("200" in d and "201" in d for d in details))
        self.assertTrue(any("404" in d for d in details))
        mock = generate_mock_responses(new_doc)
        self.assertEqual(mock["sample"], {"job_id": "job_123", "queued": True})

    def test_pattern_additional_properties_unique_items_and_multiple_of(self):
        old_spec = _make_openapi(
            {
                "/coupons": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "code": {"type": "string"},
                                            "step": {"type": "number", "multipleOf": 0.5},
                                            "tags": {"type": "array", "items": {"type": "string"}},
                                            "limit": {"type": "integer", "exclusiveMinimum": 0},
                                        },
                                    }
                                }
                            },
                        },
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            }
        )
        new_spec = _make_openapi(
            {
                "/coupons": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "additionalProperties": False,
                                        "properties": {
                                            "code": {"type": "string", "pattern": "^[A-Z]{6}$"},
                                            "step": {"type": "number", "multipleOf": 1.0},
                                            "tags": {"type": "array", "uniqueItems": True, "items": {"type": "string"}},
                                            "limit": {"type": "integer", "exclusiveMinimum": 5},
                                        },
                                    }
                                }
                            },
                        },
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            }
        )
        result, _ = compute_diff(old_spec, new_spec, fmt="json")
        self.assertEqual(result["summary"]["breaking"], 5)
        self.assertTrue(all(c["kind"] == "constraint_narrowed" for c in result["changes"]))

    def test_readonly_writeonly_and_mock_respects_writeonly_const_maxlen(self):
        old_spec = _make_openapi(
            {
                "/accounts": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {"$ref": "#/components/schemas/Account"}
                                }
                            },
                        },
                        "responses": {
                            "200": {
                                "description": "ok",
                                "content": {
                                    "application/json": {
                                        "schema": {"$ref": "#/components/schemas/Account"}
                                    }
                                },
                            }
                        },
                    }
                }
            },
            schemas={
                "Account": {
                    "type": "object",
                    "required": ["email", "password"],
                    "properties": {
                        "email": {"type": "string", "format": "email"},
                        "password": {"type": "string", "writeOnly": True},
                    },
                }
            },
        )
        new_spec = _make_openapi(
            {
                "/accounts": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {"$ref": "#/components/schemas/Account"}
                                }
                            },
                        },
                        "responses": {
                            "200": {
                                "description": "ok",
                                "content": {
                                    "application/json": {
                                        "schema": {"$ref": "#/components/schemas/Account"}
                                    }
                                },
                            }
                        },
                    }
                }
            },
            schemas={
                "Account": {
                    "type": "object",
                    "required": ["id", "email"],
                    "properties": {
                        "id": {"type": "string", "readOnly": True, "maxLength": 6},
                        "email": {"type": "string", "format": "email"},
                        "password": {"type": "string", "writeOnly": True},
                        "kind": {"type": "string", "const": "standard"},
                    },
                }
            },
        )
        result, new_doc = compute_diff(old_spec, new_spec, fmt="json")
        # Adding readOnly required `id` is safe in request; removing `password` from required list
        # only affects request (relaxed -> safe) while writeOnly shields response.
        self.assertEqual(result["summary"]["breaking"], 0)
        mock = generate_mock_responses(new_doc)
        sample = mock["sample"]
        self.assertNotIn("password", sample)
        self.assertEqual(sample["kind"], "standard")
        self.assertLessEqual(len(sample["id"]), 6)

    def test_oneof_matched_variant_inner_change_and_deprecated_warning(self):
        old_spec = _make_openapi(
            {
                "/charge": {
                    "post": {
                        "parameters": [
                            {"name": "X-Trace", "in": "header", "required": False, "schema": {"type": "string"}}
                        ],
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
            schemas={
                "Card": {
                    "type": "object",
                    "required": ["pan"],
                    "properties": {"pan": {"type": "string"}},
                },
                "Bank": {"type": "object", "properties": {"iban": {"type": "string"}}},
            },
        )
        new_spec = _make_openapi(
            {
                "/charge": {
                    "post": {
                        "deprecated": True,
                        "parameters": [
                            {
                                "name": "X-Trace",
                                "in": "header",
                                "required": False,
                                "deprecated": True,
                                "schema": {"type": "string"},
                            }
                        ],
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
            schemas={
                "Card": {
                    "type": "object",
                    "required": ["pan", "cvv"],
                    "properties": {"pan": {"type": "string"}, "cvv": {"type": "string"}},
                },
                "Bank": {"type": "object", "properties": {"iban": {"type": "string"}}},
            },
        )
        result, _ = compute_diff(old_spec, new_spec, fmt="json")
        self.assertEqual(result["summary"]["breaking"], 1)
        self.assertEqual(result["summary"]["warning"], 2)
        kinds = {(c["level"], c["kind"]) for c in result["changes"]}
        self.assertIn(("breaking", "required_field_added"), kinds)
        self.assertIn(("warning", "deprecated_added"), kinds)

    def test_path_param_rename_preserves_inner_operation_diff(self):
        old_spec = _make_openapi(
            {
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
            }
        )
        new_spec = _make_openapi(
            {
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
            }
        )
        result, _ = compute_diff(old_spec, new_spec, fmt="json")
        kinds = [c["kind"] for c in result["changes"]]
        self.assertIn("path_param_renamed", kinds)
        self.assertIn("required_field_removed", kinds)
        self.assertNotIn("path_removed", kinds)
        self.assertNotIn("param_removed", kinds)
        self.assertNotIn("required_param_added", kinds)
        self.assertEqual(result["summary"]["breaking"], 2)

    def test_security_requirements_added_removed_and_scope_narrowed(self):
        old_doc = {
            "openapi": "3.0.3",
            "info": {"title": "Sec API", "version": "1.0.0"},
            "security": [{"OAuth2": ["read"]}],
            "paths": {
                "/public": {"get": {"security": [], "responses": {"200": {"description": "ok"}}}},
                "/reports": {"get": {"responses": {"200": {"description": "ok"}}}},
                "/multi": {
                    "get": {
                        "security": [{"ApiKey": []}, {"OAuth2": ["read"]}],
                        "responses": {"200": {"description": "ok"}},
                    }
                },
                "/flex": {
                    "get": {
                        "security": [{"ApiKey": []}],
                        "responses": {"200": {"description": "ok"}},
                    }
                },
            },
        }
        new_doc = {
            "openapi": "3.0.3",
            "info": {"title": "Sec API", "version": "2.0.0"},
            "security": [{"OAuth2": ["read", "export"]}],
            "paths": {
                "/public": {
                    "get": {
                        "security": [{"BearerAuth": []}],
                        "responses": {"200": {"description": "ok"}},
                    }
                },
                "/reports": {"get": {"responses": {"200": {"description": "ok"}}}},
                "/multi": {
                    "get": {
                        "security": [{"OAuth2": ["read"]}],
                        "responses": {"200": {"description": "ok"}},
                    }
                },
                "/flex": {
                    "get": {
                        "security": [{"ApiKey": []}, {"BearerAuth": []}],
                        "responses": {"200": {"description": "ok"}},
                    }
                },
            },
        }
        result, _ = compute_diff(json.dumps(old_doc), json.dumps(new_doc), fmt="json")
        by_path = {c["path"]: (c["level"], c["kind"]) for c in result["changes"]}
        self.assertEqual(by_path["/public"], ("breaking", "security_requirement_added"))
        self.assertEqual(by_path["/reports"], ("breaking", "security_scope_narrowed"))
        self.assertEqual(by_path["/multi"], ("breaking", "security_scheme_removed"))
        self.assertEqual(by_path["/flex"], ("safe", "security_option_added"))

    def test_response_headers_and_constraint_widening_and_min_max_properties(self):
        old_spec = _make_openapi(
            {
                "/records": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "minProperties": 1,
                                        "maxProperties": 5,
                                        "properties": {"name": {"type": "string"}},
                                    }
                                }
                            },
                        },
                        "responses": {
                            "200": {
                                "description": "ok",
                                "headers": {
                                    "X-RateLimit-Remaining": {"schema": {"type": "integer"}},
                                    "Content-Type": {"schema": {"type": "string"}},
                                },
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "type": "object",
                                            "properties": {
                                                "summary": {"type": "string", "maxLength": 50}
                                            },
                                        }
                                    }
                                },
                            }
                        },
                    }
                }
            }
        )
        new_spec = _make_openapi(
            {
                "/records": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "minProperties": 2,
                                        "maxProperties": 3,
                                        "properties": {"name": {"type": "string"}},
                                    }
                                }
                            },
                        },
                        "responses": {
                            "200": {
                                "description": "ok",
                                "headers": {
                                    "X-Trace-Id": {"schema": {"type": "string", "format": "uuid"}},
                                },
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "type": "object",
                                            "properties": {
                                                "summary": {"type": "string", "maxLength": 200}
                                            },
                                        }
                                    }
                                },
                            }
                        },
                    }
                }
            }
        )
        result, _ = compute_diff(old_spec, new_spec, fmt="json")
        kinds = [(c["level"], c["kind"]) for c in result["changes"]]
        self.assertIn(("breaking", "header_removed"), kinds)
        self.assertIn(("safe", "header_added"), kinds)
        self.assertIn(("warning", "constraint_widened"), kinds)
        self.assertEqual(kinds.count(("breaking", "constraint_narrowed")), 2)

    def test_oneof_ref_rename_equivalence_and_mock_headers_request_unique_items(self):
        old_spec = _make_openapi(
            {
                "/events": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "oneOf": [{"$ref": "#/components/schemas/CardOld"}]
                                    }
                                }
                            },
                        },
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            },
            schemas={
                "CardOld": {
                    "type": "object",
                    "required": ["pan"],
                    "properties": {"pan": {"type": "string"}},
                }
            },
        )
        new_spec = _make_openapi(
            {
                "/events": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "oneOf": [{"$ref": "#/components/schemas/CardNew"}]
                                    }
                                }
                            },
                        },
                        "responses": {
                            "200": {
                                "description": "ok",
                                "headers": {
                                    "X-Request-Id": {"schema": {"type": "string", "format": "uuid"}}
                                },
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "type": "object",
                                            "properties": {
                                                "id": {"type": "string", "readOnly": True},
                                                "tags": {
                                                    "type": "array",
                                                    "minItems": 2,
                                                    "uniqueItems": True,
                                                    "items": {"type": "string"},
                                                },
                                                "attrs": {
                                                    "type": "object",
                                                    "additionalProperties": {"type": "integer"},
                                                },
                                            },
                                        }
                                    }
                                },
                            }
                        },
                    }
                }
            },
            schemas={
                "CardNew": {
                    "type": "object",
                    "required": ["pan"],
                    "properties": {
                        "pan": {"type": "string"},
                        "server_id": {"type": "string", "readOnly": True},
                    },
                }
            },
        )
        # First verify oneOf structural rename equivalence when CardNew matches CardOld
        equiv_new = json.loads(new_spec)
        del equiv_new["components"]["schemas"]["CardNew"]["properties"]["server_id"]
        equiv_new["paths"]["/events"]["post"]["responses"]["200"] = {"description": "ok"}
        equiv_res, _ = compute_diff(old_spec, json.dumps(equiv_new), fmt="json")
        self.assertEqual(equiv_res["summary"]["breaking"], 0)
        self.assertEqual(equiv_res["summary"]["warning"], 0)

        # Now check enhanced mock generation on full new_spec
        mock = generate_mock_responses(json.loads(new_spec))
        ep = mock["endpoints"]["POST /events"]
        self.assertIn("X-Request-Id", ep["headers"])
        self.assertEqual(len(set(ep["body"]["tags"])), 2)
        self.assertIsInstance(ep["body"]["attrs"]["key_1"], int)
        self.assertIn("pan", ep["request_sample"])
        self.assertNotIn("server_id", ep["request_sample"])

    def test_conditional_if_then_else_and_dependent_required(self):
        old_schema = json.dumps(
            {
                "$schema": "https://json-schema.org/draft/2020-12/schema",
                "type": "object",
                "properties": {
                    "country": {"type": "string"},
                    "postal_code": {"type": "string"},
                    "card_number": {"type": "string"},
                    "billing_zip": {"type": "string"},
                },
            }
        )
        new_schema = json.dumps(
            {
                "$schema": "https://json-schema.org/draft/2020-12/schema",
                "type": "object",
                "properties": {
                    "country": {"type": "string"},
                    "postal_code": {"type": "string"},
                    "card_number": {"type": "string"},
                    "billing_zip": {"type": "string"},
                },
                "if": {"properties": {"country": {"const": "US"}}},
                "then": {"required": ["postal_code"]},
                "dependentRequired": {"card_number": ["billing_zip"]},
            }
        )
        result, _ = compute_diff(old_schema, new_schema, fmt="json")
        self.assertEqual(result["summary"]["breaking"], 2)
        breaking = [c for c in result["changes"] if c["level"] == "breaking"]
        self.assertTrue(all(c["kind"] == "required_field_added" for c in breaking))
        details = " ".join(c["detail"] for c in breaking)
        self.assertIn("postal_code", details)
        self.assertIn("billing_zip", details)
        # Standalone schema mirrors the doc to response.200 too, where guaranteeing fields is safe
        self.assertEqual(result["summary"]["safe"], 2)

        # Response dropping an existing conditional guarantee is breaking
        resp_old = _make_openapi(
            {
                "/addresses": {
                    "get": {
                        "responses": {
                            "200": {
                                "description": "ok",
                                "content": {"application/json": {"schema": json.loads(new_schema)}},
                            }
                        }
                    }
                }
            }
        )
        resp_new = _make_openapi(
            {
                "/addresses": {
                    "get": {
                        "responses": {
                            "200": {
                                "description": "ok",
                                "content": {"application/json": {"schema": json.loads(old_schema)}},
                            }
                        }
                    }
                }
            }
        )
        resp_res, _ = compute_diff(resp_old, resp_new, fmt="json")
        self.assertEqual(resp_res["summary"]["breaking"], 2)
        self.assertTrue(all(c["kind"] == "field_became_optional" for c in resp_res["changes"]))

    def test_param_serialization_additional_props_schema_and_discriminator(self):
        old_spec = _make_openapi(
            {
                "/search": {
                    "get": {
                        "parameters": [
                            {
                                "name": "tag",
                                "in": "query",
                                "style": "form",
                                "explode": True,
                                "schema": {"type": "array", "items": {"type": "string"}},
                            }
                        ],
                        "responses": {"200": {"description": "ok"}},
                    }
                },
                "/events": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "additionalProperties": {"type": "number"},
                                        "discriminator": {
                                            "propertyName": "kind",
                                            "mapping": {
                                                "card": "#/components/schemas/Card",
                                                "wire": "#/components/schemas/Wire",
                                            },
                                        },
                                    }
                                }
                            },
                        },
                        "responses": {"200": {"description": "ok"}},
                    }
                },
            }
        )
        new_spec = _make_openapi(
            {
                "/search": {
                    "get": {
                        "parameters": [
                            {
                                "name": "tag",
                                "in": "query",
                                "style": "pipeDelimited",
                                "explode": False,
                                "schema": {"type": "array", "items": {"type": "string"}},
                            }
                        ],
                        "responses": {"200": {"description": "ok"}},
                    }
                },
                "/events": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "additionalProperties": {"type": "integer"},
                                        "discriminator": {
                                            "propertyName": "kind",
                                            "mapping": {
                                                "card": "#/components/schemas/Card",
                                            },
                                        },
                                    }
                                }
                            },
                        },
                        "responses": {"200": {"description": "ok"}},
                    }
                },
            }
        )
        result, _ = compute_diff(old_spec, new_spec, fmt="json")
        kinds = [(c["level"], c["kind"]) for c in result["changes"]]
        self.assertIn(("breaking", "param_serialization_changed"), kinds)
        self.assertIn(("breaking", "type_narrowed"), kinds)
        self.assertIn(("breaking", "variant_removed"), kinds)
        self.assertEqual(result["impact"]["endpoints_affected"], 2)
        self.assertEqual(result["impact"]["breaking_endpoints"], 2)

    def test_deep_allof_nested_merge_and_rename_hints_and_oas31_mock(self):
        old_spec = _make_openapi(
            {
                "/profile": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "allOf": [
                                            {
                                                "type": "object",
                                                "properties": {
                                                    "meta": {
                                                        "type": "object",
                                                        "properties": {"userId": {"type": "string"}},
                                                    }
                                                },
                                            },
                                            {
                                                "type": "object",
                                                "properties": {
                                                    "meta": {
                                                        "type": "object",
                                                        "required": ["region"],
                                                        "properties": {"region": {"type": "string"}},
                                                    }
                                                },
                                            },
                                        ]
                                    }
                                }
                            },
                        },
                        "responses": {"200": {"description": "ok"}},
                    }
                }
            }
        )
        new_spec = _make_openapi(
            {
                "/profile": {
                    "post": {
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "meta": {
                                                "type": "object",
                                                "required": ["region", "user_id"],
                                                "properties": {
                                                    "region": {"type": "string"},
                                                    "user_id": {"type": "string"},
                                                },
                                            }
                                        },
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
                                            "properties": {
                                                "coords": {
                                                    "type": "array",
                                                    "prefixItems": [
                                                        {"type": "number", "examples": [37.77]},
                                                        {"type": "number", "examples": [-122.41]},
                                                    ],
                                                }
                                            },
                                        }
                                    }
                                },
                            }
                        },
                    }
                }
            }
        )
        result, new_doc = compute_diff(old_spec, new_spec, fmt="json")
        # Deep allOf merge preserves meta.userId from branch 1 and meta.region from branch 2
        self.assertEqual(result["summary"]["breaking"], 1)
        self.assertEqual(result["summary"]["warning"], 1)
        self.assertEqual(len(result["impact"]["detected_renames"]), 1)
        rename = result["impact"]["detected_renames"][0]
        self.assertEqual(rename["from"], "userId")
        self.assertEqual(rename["to"], "user_id")
        self.assertEqual(rename["match_type"], "exact_style")
        mock = generate_mock_responses(new_doc)
        self.assertEqual(mock["sample"]["coords"], [37.77, -122.41])


if __name__ == "__main__":
    unittest.main()
