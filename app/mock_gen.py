"""Generate realistic example JSON mock responses from OpenAPI 3.x / JSON Schema."""

from __future__ import annotations

from typing import Any

from app.diff_engine import HTTP_METHODS, _merge_all_of, resolve_ref


def _base_sample_string(prop_name: str, schema: dict[str, Any]) -> str:
    fmt = str(schema.get("format") or "").lower()
    name = prop_name.lower()

    if fmt == "uuid":
        return "550e8400-e29b-41d4-a716-446655440000"
    if fmt == "email":
        return "dev@contractdiff.dev"
    if fmt == "date-time":
        return "2027-02-11T09:30:00Z"
    if fmt == "date":
        return "2027-02-11"
    if fmt in ("uri", "url"):
        return "https://api.example.com/v2/resources/res_01"
    if fmt == "ipv4":
        return "203.0.113.42"

    if "email" in name:
        return "alex.rivera@example.com"
    if name in ("id", "order_id", "user_id", "event_id", "delivery_id") or name.endswith("_id"):
        prefix = name.replace("_id", "")[:3] or "res"
        return f"{prefix}_9f82a1"
    if "currency" in name:
        return "USD"
    if "status" in name or "state" in name:
        return "active"
    if "token" in name or "key" in name:
        return "idem_k93m18x7"
    if "timezone" in name:
        return "America/Los_Angeles"
    if "name" in name:
        return "Elena Vance"
    if "url" in name or "uri" in name:
        return "https://hooks.example.com/events"
    if "created" in name or "updated" in name or "timestamp" in name or name.endswith("_at"):
        return "2027-02-11T09:30:00Z"
    if "description" in name or "message" in name:
        return "Sample payload generated from v2 OpenAPI schema"
    return "sample_value"


def _sample_string(prop_name: str, schema: dict[str, Any]) -> str:
    base = _base_sample_string(prop_name, schema)
    min_len = int(schema.get("minLength") or 0)
    max_len = schema.get("maxLength")
    if min_len > len(base):
        base = (base + "_" * min_len)[:min_len]
    if isinstance(max_len, int) and max_len >= 0 and len(base) > max_len:
        base = base[:max_len]
    return base


def _sample_number(prop_name: str, schema: dict[str, Any], is_int: bool) -> int | float:
    name = prop_name.lower()
    minimum = schema.get("minimum")
    maximum = schema.get("maximum")
    exc_min = schema.get("exclusiveMinimum")
    exc_max = schema.get("exclusiveMaximum")
    multiple_of = schema.get("multipleOf")

    if "amount" in name or "price" in name or "total" in name:
        val: float = 12900 if is_int else 129.95
    elif "count" in name or "limit" in name or "attempt" in name or "retry" in name:
        val = 3
    elif "port" in name:
        val = 8000
    elif "id" in name:
        val = 1042
    else:
        val = 42 if is_int else 42.5

    step = 1 if is_int else 0.1
    if isinstance(exc_min, (int, float)) and not isinstance(exc_min, bool):
        if val <= exc_min:
            val = exc_min + step
    elif isinstance(minimum, (int, float)) and (val < minimum or (exc_min is True and val <= minimum)):
        val = minimum + (step if exc_min is True else 0)

    if isinstance(exc_max, (int, float)) and not isinstance(exc_max, bool):
        if val >= exc_max:
            val = exc_max - step
    elif isinstance(maximum, (int, float)) and (val > maximum or (exc_max is True and val >= maximum)):
        val = maximum - (step if exc_max is True else 0)

    if isinstance(multiple_of, (int, float)) and not isinstance(multiple_of, bool) and multiple_of > 0:
        snapped = round(val / multiple_of) * multiple_of
        if isinstance(minimum, (int, float)) and snapped < minimum:
            snapped += multiple_of
        if isinstance(maximum, (int, float)) and snapped > maximum:
            snapped -= multiple_of
        val = snapped

    return int(round(val)) if is_int else round(float(val), 2)


def generate_schema_sample(
    raw_schema: Any,
    root_doc: dict[str, Any],
    prop_name: str = "root",
    depth: int = 0,
    seen_refs: frozenset[str] | None = None,
    direction: str = "response",
    variant_index: int = 0,
) -> Any:
    """Recursively generate a deterministic JSON sample matching the given schema."""
    if depth > 6 or not isinstance(raw_schema, dict):
        return None

    visited = seen_refs or frozenset()
    ref = raw_schema.get("$ref")
    if isinstance(ref, str):
        if ref in visited:
            return {}
        visited = visited | {ref}

    schema = _merge_all_of(raw_schema, root_doc, frozenset())

    if "example" in schema:
        return schema["example"]
    if isinstance(schema.get("examples"), list) and schema["examples"]:
        return schema["examples"][variant_index % len(schema["examples"])]
    if "const" in schema:
        return schema["const"]
    if "default" in schema:
        return schema["default"]
    if isinstance(schema.get("enum"), list) and schema["enum"]:
        return schema["enum"][variant_index % len(schema["enum"])]

    for poly_key in ("oneOf", "anyOf"):
        variants = schema.get(poly_key)
        if isinstance(variants, list) and variants:
            return generate_schema_sample(
                variants[0], root_doc, prop_name, depth + 1, visited, direction, variant_index
            )

    raw_type = schema.get("type")
    if isinstance(raw_type, list):
        non_null = [t for t in raw_type if t != "null"]
        primary_type = non_null[0] if non_null else "string"
    elif isinstance(raw_type, str):
        primary_type = raw_type
    elif "properties" in schema:
        primary_type = "object"
    elif "items" in schema:
        primary_type = "array"
    else:
        primary_type = "string"

    if primary_type == "object":
        props = schema.get("properties")
        if not isinstance(props, dict) or not props:
            add_props = schema.get("additionalProperties")
            if isinstance(add_props, dict):
                count = max(1, min(2, int(schema.get("minProperties") or 1)))
                return {
                    f"key_{i + 1}": generate_schema_sample(
                        add_props, root_doc, f"{prop_name}_val", depth + 1, visited, direction, i
                    )
                    for i in range(count)
                }
            return {"key": "value"}
        result: dict[str, Any] = {}
        for k, sub in props.items():
            resolved_sub = _merge_all_of(sub, root_doc, frozenset()) if isinstance(sub, dict) else {}
            if direction == "response" and resolved_sub.get("writeOnly") is True:
                continue
            if direction == "request" and resolved_sub.get("readOnly") is True:
                continue
            result[k] = generate_schema_sample(sub, root_doc, k, depth + 1, visited, direction)
        return result

    if primary_type == "array" or isinstance(schema.get("prefixItems"), list):
        prefix_items = schema.get("prefixItems")
        if isinstance(prefix_items, list) and prefix_items:
            return [
                generate_schema_sample(
                    item_s, root_doc, f"{prop_name}_{i}", depth + 1, visited, direction, i
                )
                for i, item_s in enumerate(prefix_items)
            ]
        items = schema.get("items") or {"type": "string"}
        count = max(1, min(2, int(schema.get("minItems") or 1)))
        unique = bool(schema.get("uniqueItems"))
        arr = []
        for i in range(count):
            sample_item = generate_schema_sample(
                items,
                root_doc,
                prop_name,
                depth + 1,
                visited,
                direction,
                variant_index=i if unique else 0,
            )
            if unique and i > 0 and sample_item in arr:
                if isinstance(sample_item, str):
                    sample_item = f"{sample_item}_{i + 1}"
                elif isinstance(sample_item, (int, float)) and not isinstance(sample_item, bool):
                    sample_item = sample_item + i
            arr.append(sample_item)
        return arr

    if primary_type == "integer":
        val = _sample_number(prop_name, schema, is_int=True)
        return val + variant_index if variant_index and "maximum" not in schema else val
    if primary_type == "number":
        val = _sample_number(prop_name, schema, is_int=False)
        return round(val + variant_index, 2) if variant_index and "maximum" not in schema else val
    if primary_type == "boolean":
        return True if variant_index % 2 == 0 else False
    if primary_type == "null":
        return None
    base_str = _sample_string(prop_name, schema)
    if variant_index > 0 and "format" not in schema and "maxLength" not in schema:
        return f"{base_str}_{variant_index + 1}"
    return base_str


def _pick_success_response(responses: dict[str, Any], root_doc: dict[str, Any]) -> tuple[str, dict[str, Any]] | None:
    """Pick preferred 2xx response status code and resolved response object."""
    if not isinstance(responses, dict) or not responses:
        return None
    preferred = ["200", "201", "202", "204", "default"]
    ordered_codes = [c for c in preferred if c in responses] + [
        str(c) for c in sorted(responses) if str(c) not in preferred and str(c).startswith("2")
    ]
    for code in ordered_codes:
        resp_obj = resolve_ref(responses[code], root_doc)
        if isinstance(resp_obj, dict):
            return str(code), resp_obj
    return None


def _pick_media_entry(content: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
    """Prefer application/json, then any +json media type, else the first entry."""
    if not isinstance(content, dict) or not content:
        return "application/json", None
    if isinstance(content.get("application/json"), dict):
        return "application/json", content["application/json"]
    for mt, val in content.items():
        if "+json" in str(mt).lower() and isinstance(val, dict):
            return str(mt), val
    first_mt = next(iter(content))
    val = content[first_mt]
    return str(first_mt), val if isinstance(val, dict) else None


def _extract_media_sample(
    media: dict[str, Any] | None,
    root_doc: dict[str, Any],
    direction: str = "response",
) -> tuple[bool, Any]:
    """Extract or synthesize a sample payload from an OpenAPI Media Type object."""
    if not isinstance(media, dict):
        return False, None
    if "schema" in media:
        return True, generate_schema_sample(media["schema"], root_doc, prop_name="root", direction=direction)
    if "example" in media:
        return True, media["example"]
    if isinstance(media.get("examples"), dict) and media["examples"]:
        first_ex = next(iter(media["examples"].values()))
        if isinstance(first_ex, dict) and "value" in first_ex:
            return True, first_ex["value"]
        return True, first_ex
    return False, None


def _synthesize_response_headers(resp_obj: dict[str, Any], root_doc: dict[str, Any]) -> dict[str, Any]:
    """Generate sample values for declared OpenAPI response headers."""
    raw_headers = resp_obj.get("headers")
    if not isinstance(raw_headers, dict) or not raw_headers:
        return {}
    out: dict[str, Any] = {}
    for hdr_name, hdr_raw in raw_headers.items():
        if str(hdr_name).lower() == "content-type":
            continue
        hdr_obj = resolve_ref(hdr_raw, root_doc)
        if not isinstance(hdr_obj, dict):
            continue
        if "example" in hdr_obj:
            out[str(hdr_name)] = hdr_obj["example"]
        elif isinstance(hdr_obj.get("schema"), dict):
            out[str(hdr_name)] = generate_schema_sample(
                hdr_obj["schema"], root_doc, prop_name=str(hdr_name), direction="response"
            )
    return out


def generate_mock_responses(new_doc: dict[str, Any]) -> dict[str, Any]:
    """Generate mock JSON responses (and optional headers/request payloads) for all endpoints."""
    paths = new_doc.get("paths") or {}
    is_standalone = bool(new_doc.get("_is_standalone_schema"))
    endpoints: dict[str, dict[str, Any]] = {}
    primary_key: str | None = None
    primary_sample: Any = {}

    for path in sorted(paths):
        path_item = resolve_ref(paths[path] or {}, new_doc)
        if not isinstance(path_item, dict):
            continue
        for method in HTTP_METHODS:
            if method not in path_item:
                continue
            op = path_item[method] or {}
            picked = _pick_success_response(op.get("responses") or {}, new_doc)
            if not picked:
                continue
            status_code, resp_obj = picked
            content = resp_obj.get("content") or {}
            media_type, media = _pick_media_entry(content)
            found, body = _extract_media_sample(media, new_doc, direction="response")
            if not found:
                body = {"status": "ok"} if status_code != "204" else None

            entry: dict[str, Any] = {
                "status": status_code,
                "media_type": media_type,
                "body": body,
            }
            headers = _synthesize_response_headers(resp_obj, new_doc)
            if headers:
                entry["headers"] = headers

            rb_obj = resolve_ref(op.get("requestBody"), new_doc) if op.get("requestBody") else None
            if isinstance(rb_obj, dict) and isinstance(rb_obj.get("content"), dict):
                req_mt, req_media = _pick_media_entry(rb_obj["content"])
                req_found, req_body = _extract_media_sample(req_media, new_doc, direction="request")
                if req_found:
                    entry["request_media_type"] = req_mt
                    entry["request_sample"] = req_body

            label = "SCHEMA" if is_standalone else f"{method.upper()} {path}"
            endpoints[label] = entry
            if primary_key is None:
                primary_key = label
                primary_sample = body

    return {
        "primary_endpoint": primary_key or "N/A",
        "sample": primary_sample,
        "endpoints": endpoints,
    }
