"""OpenAPI 3.x & JSON Schema parser and semantic diff engine."""

from __future__ import annotations

import difflib
import json
import re
from typing import Any

import yaml

HTTP_METHODS = ("get", "post", "put", "patch", "delete", "head", "options", "trace")

BREAKING_WEIGHTS = {
    "path_removed": 25,
    "path_param_renamed": 16,
    "method_removed": 22,
    "status_code_removed": 20,
    "security_requirement_added": 20,
    "security_scheme_removed": 18,
    "security_scope_narrowed": 16,
    "request_body_removed": 18,
    "media_type_removed": 18,
    "header_removed": 15,
    "param_removed": 16,
    "param_serialization_changed": 15,
    "required_param_added": 16,
    "param_became_required": 16,
    "required_request_body_added": 18,
    "request_body_became_required": 16,
    "required_field_added": 16,
    "required_field_removed": 18,
    "field_removed": 15,
    "field_became_required": 15,
    "field_became_optional": 14,
    "type_changed": 18,
    "type_narrowed": 15,
    "format_narrowed": 12,
    "constraint_narrowed": 10,
    "nullability_changed": 12,
    "variant_removed": 14,
}

_ALLOF_COPY_KEYS = (
    "format",
    "enum",
    "const",
    "pattern",
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "multipleOf",
    "minLength",
    "maxLength",
    "minItems",
    "maxItems",
    "minProperties",
    "maxProperties",
    "uniqueItems",
    "additionalProperties",
    "propertyNames",
    "prefixItems",
    "dependentRequired",
    "dependencies",
    "discriminator",
    "nullable",
    "items",
    "readOnly",
    "writeOnly",
    "deprecated",
    "example",
    "default",
    "oneOf",
    "anyOf",
)


class SpecParseError(Exception):
    """Structured parse/validation error with editor side and line/field location."""

    def __init__(
        self,
        side: str,
        message: str,
        line: int | None = None,
        column: int | None = None,
        field: str | None = None,
    ) -> None:
        super().__init__(message)
        self.side = side
        self.message = message
        self.line = line
        self.column = column
        self.field = field

    def to_dict(self) -> dict[str, Any]:
        return {
            "error": self.message,
            "side": self.side,
            "line": self.line,
            "column": self.column,
            "field": self.field,
        }


def _find_field_line(raw_text: str, field_name: str) -> int | None:
    """Best-effort line lookup for a top-level or nested key in YAML/JSON text."""
    pattern = re.compile(rf'^\s*["\']?{re.escape(field_name)}["\']?\s*:')
    for idx, line in enumerate(raw_text.splitlines(), start=1):
        if pattern.search(line):
            return idx
    return None


def parse_spec_text(
    raw_text: str, fmt: str = "auto", side: str = "old"
) -> tuple[dict[str, Any], str]:
    """Parse YAML or JSON text into a normalized OpenAPI-like dict."""
    if not isinstance(raw_text, str) or not raw_text.strip():
        raise SpecParseError(
            side=side,
            message=f"{side.upper()} 契约文本不能为空，请粘贴 OpenAPI YAML/JSON 或 JSON Schema。",
            line=1,
            column=1,
            field="root",
        )

    fmt_norm = (fmt or "auto").lower().strip()
    if fmt_norm not in ("auto", "yaml", "json"):
        raise SpecParseError(
            side=side,
            message=f"不支持的格式 '{fmt}'，请使用 auto、yaml 或 json。",
            field="format",
        )

    stripped = raw_text.lstrip()
    detected_fmt = fmt_norm
    parsed: Any = None

    if fmt_norm == "json":
        try:
            parsed = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise SpecParseError(
                side=side,
                message=f"{side.upper()} JSON 解析失败 (第 {exc.lineno} 行, 第 {exc.colno} 列): {exc.msg}",
                line=exc.lineno,
                column=exc.colno,
                field="syntax",
            ) from exc
    elif fmt_norm == "yaml":
        try:
            parsed = yaml.safe_load(raw_text)
        except yaml.YAMLError as exc:
            mark = getattr(exc, "problem_mark", None)
            line = (mark.line + 1) if mark else 1
            col = (mark.column + 1) if mark else 1
            problem = getattr(exc, "problem", str(exc))
            raise SpecParseError(
                side=side,
                message=f"{side.upper()} YAML 解析失败 (第 {line} 行, 第 {col} 列): {problem}",
                line=line,
                column=col,
                field="syntax",
            ) from exc
    else:
        # Auto-detect JSON vs YAML while preserving accurate line numbers
        if stripped.startswith(("{", "[")):
            try:
                parsed = json.loads(raw_text)
                detected_fmt = "json"
            except json.JSONDecodeError as json_exc:
                try:
                    parsed = yaml.safe_load(raw_text)
                    detected_fmt = "yaml"
                except yaml.YAMLError as yaml_exc:
                    raise SpecParseError(
                        side=side,
                        message=(
                            f"{side.upper()} JSON 解析失败 (第 {json_exc.lineno} 行, "
                            f"第 {json_exc.colno} 列): {json_exc.msg}"
                        ),
                        line=json_exc.lineno,
                        column=json_exc.colno,
                        field="syntax",
                    ) from yaml_exc
        else:
            try:
                parsed = yaml.safe_load(raw_text)
                detected_fmt = "yaml"
            except yaml.YAMLError as exc:
                mark = getattr(exc, "problem_mark", None)
                line = (mark.line + 1) if mark else 1
                col = (mark.column + 1) if mark else 1
                problem = getattr(exc, "problem", str(exc))
                raise SpecParseError(
                    side=side,
                    message=f"{side.upper()} YAML 解析失败 (第 {line} 行, 第 {col} 列): {problem}",
                    line=line,
                    column=col,
                    field="syntax",
                ) from exc

    if not isinstance(parsed, dict):
        raise SpecParseError(
            side=side,
            message=f"{side.upper()} 文档根节点必须是对象 (mapping)，当前解析为 {type(parsed).__name__}。",
            line=1,
            column=1,
            field="root",
        )

    return _validate_and_normalize_doc(parsed, raw_text, side), detected_fmt


def _validate_and_normalize_doc(
    doc: dict[str, Any], raw_text: str, side: str
) -> dict[str, Any]:
    """Validate OpenAPI 3.x or standalone JSON Schema and normalize schema-only docs."""
    has_openapi_keys = any(k in doc for k in ("openapi", "paths", "components", "swagger"))
    has_schema_keys = any(
        k in doc
        for k in ("$schema", "type", "properties", "items", "allOf", "oneOf", "anyOf", "$defs", "definitions")
    )

    if not has_openapi_keys and not has_schema_keys:
        raise SpecParseError(
            side=side,
            message=(
                f"{side.upper()} 文档缺少 OpenAPI ('openapi'/'paths') 或 JSON Schema ('type'/'properties') 关键字段。"
            ),
            line=1,
            column=1,
            field="openapi/paths",
        )

    if "paths" in doc and not isinstance(doc["paths"], dict):
        raise SpecParseError(
            side=side,
            message=f"{side.upper()} 字段 'paths' 必须是对象映射。",
            line=_find_field_line(raw_text, "paths") or 1,
            column=1,
            field="paths",
        )

    if "components" in doc and doc["components"] is not None and not isinstance(doc["components"], dict):
        raise SpecParseError(
            side=side,
            message=f"{side.upper()} 字段 'components' 必须是对象映射。",
            line=_find_field_line(raw_text, "components") or 1,
            column=1,
            field="components",
        )

    if isinstance(doc.get("paths"), dict):
        for path_key, path_item in doc["paths"].items():
            if path_item is not None and not isinstance(path_item, dict):
                raise SpecParseError(
                    side=side,
                    message=f"{side.upper()} 路径 '{path_key}' 的定义必须是对象映射。",
                    line=_find_field_line(raw_text, str(path_key)) or _find_field_line(raw_text, "paths") or 1,
                    column=1,
                    field=f"paths.{path_key}",
                )
            if isinstance(path_item, dict):
                for method_key in HTTP_METHODS:
                    if method_key in path_item and path_item[method_key] is not None and not isinstance(path_item[method_key], dict):
                        raise SpecParseError(
                            side=side,
                            message=f"{side.upper()} 操作 '{method_key.upper()} {path_key}' 必须是对象映射。",
                            line=_find_field_line(raw_text, method_key) or _find_field_line(raw_text, str(path_key)) or 1,
                            column=1,
                            field=f"paths.{path_key}.{method_key}",
                        )

    if "openapi" in doc:
        version = str(doc.get("openapi", ""))
        if not version.startswith("3."):
            raise SpecParseError(
                side=side,
                message=f"{side.upper()} 仅支持 OpenAPI 3.x 规范，当前版本为 '{version}'。",
                line=_find_field_line(raw_text, "openapi") or 1,
                column=1,
                field="openapi",
            )

    if not has_openapi_keys and has_schema_keys:
        # Wrap standalone JSON Schema as a synthetic endpoint so diff & mock work uniformly
        components: dict[str, Any] = {}
        schemas: dict[str, Any] = {}
        if isinstance(doc.get("$defs"), dict):
            schemas.update(doc["$defs"])
        if isinstance(doc.get("definitions"), dict):
            schemas.update(doc["definitions"])
        if schemas:
            components["schemas"] = schemas
        return {
            "openapi": "3.1.0",
            "info": {"title": doc.get("title", "JSON Schema Contract"), "version": "1.0.0"},
            "components": components,
            "$defs": doc.get("$defs", {}),
            "definitions": doc.get("definitions", {}),
            "_is_standalone_schema": True,
            "paths": {
                "/schema": {
                    "post": {
                        "summary": "Standalone JSON Schema",
                        "requestBody": {
                            "required": True,
                            "content": {"application/json": {"schema": doc}},
                        },
                        "responses": {
                            "200": {
                                "description": "Schema payload",
                                "content": {"application/json": {"schema": doc}},
                            }
                        },
                    }
                }
            },
        }

    return doc


def resolve_ref(
    node: Any,
    root_doc: dict[str, Any],
    seen: frozenset[str] | None = None,
) -> Any:
    """Resolve local JSON Pointer $ref safely with cycle detection."""
    if not isinstance(node, dict):
        return node
    ref = node.get("$ref")
    if not isinstance(ref, str) or not ref.startswith("#/"):
        return node

    visited = seen or frozenset()
    if ref in visited:
        return {k: v for k, v in node.items() if k != "$ref"}

    parts = ref[2:].split("/")
    target: Any = root_doc
    for raw_part in parts:
        part = raw_part.replace("~1", "/").replace("~0", "~")
        if isinstance(target, dict) and part in target:
            target = target[part]
        else:
            return node

    resolved = resolve_ref(target, root_doc, visited | {ref})
    if isinstance(resolved, dict):
        merged = dict(resolved)
        for k, v in node.items():
            if k != "$ref":
                merged[k] = v
        return merged
    return resolved


def _normalize_types(schema: dict[str, Any]) -> tuple[set[str], bool]:
    """Return normalized primary type set and nullable flag."""
    raw_type = schema.get("type")
    nullable = bool(schema.get("nullable", False))
    types: set[str] = set()

    if isinstance(raw_type, str):
        if raw_type == "null":
            nullable = True
        else:
            types.add(raw_type)
    elif isinstance(raw_type, list):
        for item in raw_type:
            if item == "null":
                nullable = True
            elif isinstance(item, str):
                types.add(item)

    if not types:
        if "properties" in schema:
            types.add("object")
        elif "items" in schema:
            types.add("array")

    return types, nullable


def _merge_all_of(
    schema: dict[str, Any], root_doc: dict[str, Any], seen: frozenset[str]
) -> dict[str, Any]:
    """Flatten allOf sub-schemas when present."""
    schema = resolve_ref(schema, root_doc, seen)
    if not isinstance(schema, dict) or "allOf" not in schema:
        return schema if isinstance(schema, dict) else {}

    merged: dict[str, Any] = {k: v for k, v in schema.items() if k != "allOf"}
    merged_props: dict[str, Any] = dict(merged.get("properties") or {})
    merged_required: list[str] = list(merged.get("required") or [])
    merged_conditionals: list[dict[str, Any]] = list(merged.get("_conditional_rules") or [])
    if "if" in merged and ("then" in merged or "else" in merged):
        merged_conditionals.append(
            {
                "if": merged["if"],
                "then": merged.get("then"),
                "else": merged.get("else"),
            }
        )

    def _deep_merge_prop(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
        combined = dict(base)
        for pk, pv in override.items():
            if pk == "properties" and isinstance(combined.get("properties"), dict) and isinstance(pv, dict):
                nested = dict(combined["properties"])
                for nk, nv in pv.items():
                    if isinstance(nested.get(nk), dict) and isinstance(nv, dict):
                        nested[nk] = _deep_merge_prop(nested[nk], nv)
                    else:
                        nested[nk] = nv
                combined["properties"] = nested
            elif pk == "required" and isinstance(combined.get("required"), list) and isinstance(pv, list):
                req_union = list(combined["required"])
                for r in pv:
                    if r not in req_union:
                        req_union.append(r)
                combined["required"] = req_union
            else:
                combined[pk] = pv
        return combined

    for sub in schema.get("allOf", []):
        sub_res = _merge_all_of(sub, root_doc, seen)
        if "type" in sub_res and "type" not in merged:
            merged["type"] = sub_res["type"]
        if isinstance(sub_res.get("properties"), dict):
            for prop_k, prop_v in sub_res["properties"].items():
                if isinstance(merged_props.get(prop_k), dict) and isinstance(prop_v, dict):
                    merged_props[prop_k] = _deep_merge_prop(merged_props[prop_k], prop_v)
                else:
                    merged_props[prop_k] = prop_v
        for req in sub_res.get("required", []) or []:
            if req not in merged_required:
                merged_required.append(req)
        if isinstance(sub_res.get("dependentRequired"), dict):
            dr_merged = dict(merged.get("dependentRequired") or {})
            for dk, dv in sub_res["dependentRequired"].items():
                if isinstance(dv, list):
                    existing = list(dr_merged.get(dk) or [])
                    for item in dv:
                        if item not in existing:
                            existing.append(item)
                    dr_merged[dk] = existing
            merged["dependentRequired"] = dr_merged
        for cond in sub_res.get("_conditional_rules") or []:
            if cond not in merged_conditionals:
                merged_conditionals.append(cond)
        if "if" in sub_res and ("then" in sub_res or "else" in sub_res):
            cond_entry = {
                "if": sub_res["if"],
                "then": sub_res.get("then"),
                "else": sub_res.get("else"),
            }
            if cond_entry not in merged_conditionals:
                merged_conditionals.append(cond_entry)
        for key in _ALLOF_COPY_KEYS:
            if key == "dependentRequired":
                continue
            if key in sub_res and key not in merged:
                merged[key] = sub_res[key]

    if merged_props:
        merged["properties"] = merged_props
    if merged_required:
        merged["required"] = merged_required
    if merged_conditionals:
        merged["_conditional_rules"] = merged_conditionals
    return merged


def _build_migration(
    level: str,
    kind: str,
    path: str,
    method: str,
    detail: str,
    field_loc: str = "",
) -> dict[str, Any]:
    """Generate actionable migration guidance (client action, compat strategy, semver bump)."""
    target = f"{method} {path}" if method != "SCHEMA" else path
    loc_label = f" ({field_loc})" if field_loc else ""
    loc_mid = f" ({field_loc}) " if field_loc else " "

    if level == "breaking":
        templates = {
            "path_removed": (
                f"下线或迁移 {target} 调用方",
                "将客户端请求切换至新版替代端点，或移除已废弃路径的调用逻辑。",
                "服务端可先保留旧路径 1-2 个迭代并返回 Deprecation / Sunset 响应头，或通过网关路由别名做过渡。",
            ),
            "method_removed": (
                f"停止使用 {target}",
                f"更新客户端不再发起 {method} 请求，改用新版支持的 HTTP 方法。",
                "旧版本发布过渡期内在网关层记录调用方来源，通知全部消费者升级后再下线。",
            ),
            "status_code_removed": (
                f"适配 {target} 响应状态码变更",
                "更新客户端状态码判断分支与错误重试逻辑，匹配新版返回码。",
                "在旧版本 API 路由中维持原状态码映射，避免直接破坏既有 SDK 断言。",
            ),
            "required_param_added": (
                f"为 {target} 补全必填参数{loc_label}",
                f"在所有调用 {target} 的客户端请求中显式传入新增的必填参数{loc_label}。",
                "服务端可先设为可选并提供安全默认值，待全部客户端发版后再收紧为必填。",
            ),
            "param_became_required": (
                f"确保传参{loc_mid}不为空",
                f"检查客户端构造 {target} 请求的代码，保证{loc_mid}始终携带有效值。",
                "短期内在服务端注入兼容默认值并输出告警日志，避免存量调用直接 400。",
            ),
            "param_removed": (
                f"移除已删除参数{loc_label}",
                f"清理客户端向 {target} 发送的废弃参数{loc_label}。",
                "服务端在过渡期忽略未知参数（避免严格校验拒绝请求），并标注 deprecated。",
            ),
            "param_serialization_changed": (
                f"调整参数序列化格式{loc_label}",
                f"按新版 style / explode 规则重新序列化 {target} 的参数{loc_label}。",
                "服务端在过渡期内同时兼容旧版分隔/展开格式解析，避免数组或对象参数报错。",
            ),
            "required_request_body_added": (
                f"为 {target} 补充请求体",
                f"更新调用方为 {target} 提供符合新版 Schema 的 JSON 请求体。",
                "在服务端对空请求体提供向后兼容的默认结构或分版本路由 /v2。",
            ),
            "request_body_removed": (
                f"停止发送 {target} 请求体",
                "移除客户端序列化请求体逻辑并更新 SDK 签名。",
                "服务端在兼容期内继续接受并忽略多余请求体。",
            ),
            "request_body_became_required": (
                f"强制传递 {target} 请求体",
                "确保所有调用均附带合法请求体，不可再发送空 body。",
                "服务端在旧版本周期内对缺失 body 兜底默认对象。",
            ),
            "media_type_removed": (
                f"切换 {target} Content-Type",
                "更新客户端请求/响应协商头（Content-Type / Accept）至新版支持的媒体类型。",
                "服务端在过渡期同时支持新旧媒体类型反序列化。",
            ),
            "required_field_added": (
                f"请求体补充必填字段{loc_label}",
                f"修改客户端 Payload 构造器，为{loc_mid}填充合规值后再发送请求。",
                "建议服务端先将该字段设为 optional 并提供默认值，或升级路径至 /v2。",
            ),
            "required_field_removed": (
                f"移除对响应字段{loc_mid}的强依赖",
                f"更新客户端反序列化与业务逻辑，不再读取已删除的必填字段{loc_label}。",
                "采用双写/冗余返回策略：保留旧字段一段时间（标记 deprecated），同时返回新字段。",
            ),
            "field_removed": (
                f"清理已移除字段{loc_mid}的引用",
                f"从客户端模型与 UI 绑定中移除{loc_label}，或提供前端兜底回退逻辑。",
                "服务端保留兼容字段至下个大版本窗口期，并通过契约测试监控消费者使用率。",
            ),
            "field_became_required": (
                f"确保请求字段{loc_mid}必传",
                f"在客户端表单校验与 DTO 构造阶段强制要求{loc_mid}非空。",
                "服务端在兼容期为缺失该字段的请求填充默认兼容值并记录警告。",
            ),
            "field_became_optional": (
                f"响应字段{loc_mid}需做空值保护",
                f"客户端读取{loc_mid}时改为可空类型（Optional/Nullable），增加缺省分支处理。",
                "若下游强依赖该字段，服务端尽量维持非空保证或给出明确默认值。",
            ),
            "type_changed": (
                f"重构字段{loc_mid}的数据类型解析",
                f"更新客户端模型定义与序列化逻辑以匹配{loc_mid}的新类型。",
                "避免原地修改字段类型；推荐新增新类型字段（如 amount_cents）并保留旧字段过渡。",
            ),
            "type_narrowed": (
                f"收窄字段{loc_mid}输入范围或精度",
                f"在客户端校验并转换{loc_mid}格式/精度以符合收窄后的类型约束。",
                "服务端兼容期尝试做宽松转换（如 float 转 int 四舍五入或双字段并行）。",
            ),
            "format_narrowed": (
                f"按新格式约束生成{loc_label}",
                f"确保客户端传出的{loc_mid}严格满足新版 format（如 uuid/date-time）。",
                "服务端兼容期内同时接受旧格式输入并做规范化解析。",
            ),
            "constraint_narrowed": (
                f"检查{loc_mid}边界值校验",
                f"同步更新客户端长度/数值边界校验，防止提交超限数据被服务端拒绝。",
                "在边界校验收紧前先通过观测日志确认存量流量未超出新阈值。",
            ),
            "nullability_changed": (
                f"调整{loc_mid}可空性处理",
                f"更新客户端空值检查与序列化注解以匹配新版 nullability 语义。",
                "对外部消费者保留宽松反序列化能力，逐步收敛内部契约。",
            ),
            "variant_removed": (
                f"更新{loc_mid}多态联合分支",
                f"移除或迁移客户端对已删除 schema 变体的构造/解析代码。",
                "服务端在兼容期内继续支持已下线变体的反序列化映射。",
            ),
            "path_param_renamed": (
                f"同步 {target} 路径参数占位符名称",
                "重新生成客户端 SDK 或更新按参数名绑定的路由调用代码。",
                "在服务端网关保留旧参数别名映射，或在文档发布窗口期提前公告。",
            ),
            "security_requirement_added": (
                f"为 {target} 配置认证凭证",
                f"更新客户端请求拦截器，按新版鉴权方案附加 Token/API Key。",
                "服务端可先以宽松/影子鉴权模式运行（记录未认证请求告警），再强制拦截。",
            ),
            "security_scheme_removed": (
                f"切换 {target} 已下线的认证方式",
                "将客户端鉴权头/凭据迁移至新版保留的认证方案。",
                "在兼容期继续接受旧认证方式并下发迁移告警响应头。",
            ),
            "security_scope_narrowed": (
                f"扩展 {target} 所需 OAuth Scope / 权限",
                "在客户端申请凭据与授权引导中补充新增的 Scope 权限。",
                "服务端在过渡期对持有旧 Scope 的既有 Token 放行并提示续签升级。",
            ),
            "header_removed": (
                f"移除对响应头{loc_label}的依赖",
                f"更新客户端响应解析逻辑，不再读取已删除的响应头{loc_label}。",
                "服务端在过渡期内保留该响应头并标注 deprecated。",
            ),
        }
        title, client_action, compat_strategy = templates.get(
            kind,
            (
                f"处理 {target} 破坏性变更{loc_label}",
                f"根据变更详情更新客户端调用与模型定义：{detail}",
                "通过 API 版本号隔离（Major Bump）或过渡期双兼容层平滑迁移。",
            ),
        )
        return {
            "title": title,
            "client_action": client_action,
            "compat_strategy": compat_strategy,
            "semver_bump": "major",
        }

    if level == "warning":
        if kind == "enum_value_removed":
            return {
                "title": f"检查枚举值依赖{loc_label}",
                "client_action": f"核对客户端下拉选项、状态机与 switch 分支，移除或映射已下线的枚举值{loc_label}。",
                "compat_strategy": "服务端可在反序列化层将旧枚举值临时映射至新值并记录告警，待调用方清零后彻底移除。",
                "semver_bump": "minor",
            }
        if kind == "status_code_changed":
            return {
                "title": f"确认 {target} 状态码处理逻辑",
                "client_action": "检查客户端响应拦截器、重试策略与 HTTP 状态码判断分支是否覆盖新版状态码。",
                "compat_strategy": "在 API 文档与 Release Notes 中高亮状态码调整，并在 SDK 中兼容新旧成功/错误码。",
                "semver_bump": "minor",
            }
        if kind == "deprecated_added":
            return {
                "title": f"规划弃用项迁移时间表{loc_label}",
                "client_action": f"避免新代码继续依赖已标记 deprecated 的接口/字段{loc_label}，并规划调用方切换至推荐替代方案。",
                "compat_strategy": "在响应头补充 Deprecation / Sunset 日期并跟踪存量调用方流量清零后再下线。",
                "semver_bump": "minor",
            }
        if kind == "constraint_widened":
            return {
                "title": f"检查响应上限放宽兼容性{loc_label}",
                "client_action": f"确认客户端存储列宽、缓冲区与表单校验可容纳放宽后的响应边界{loc_label}。",
                "compat_strategy": "在发布说明中标注字段长度/数值上限变化，排查下游定长截断风险。",
                "semver_bump": "minor",
            }
        return {
            "title": f"复核潜在行为变更{loc_label}",
            "client_action": f"评估该变更对现有消费者边界条件的影响：{detail}",
            "compat_strategy": "建议在预发环境运行契约回归测试，确认无隐式假设冲突。",
            "semver_bump": "minor",
        }

    return {
        "title": f"无破坏性新增：{target}{loc_label}",
        "client_action": "存量客户端无需强制修改；如需使用新能力可按需接入。",
        "compat_strategy": "完全向后兼容，可随常规次版本发布。",
        "semver_bump": "minor",
    }


def _add_change(
    changes: list[dict[str, Any]],
    level: str,
    path: str,
    method: str,
    kind: str,
    detail: str,
    field_loc: str = "",
) -> None:
    changes.append(
        {
            "level": level,
            "path": path,
            "method": method,
            "kind": kind,
            "detail": detail,
            "migration": _build_migration(level, kind, path, method, detail, field_loc),
        }
    )


def _variant_signature(variant: Any, root_doc: dict[str, Any]) -> str:
    """Compute a readable canonical identifier for a oneOf/anyOf variant."""
    if not isinstance(variant, dict):
        return str(variant)
    ref = variant.get("$ref")
    if isinstance(ref, str) and ref.startswith("#/"):
        return ref.split("/")[-1]
    resolved = _merge_all_of(variant, root_doc, frozenset())
    t = resolved.get("type")
    fmt = resolved.get("format")
    props = resolved.get("properties")
    if isinstance(props, dict) and props:
        keys = ",".join(sorted(props.keys())[:4])
        return f"object({keys})"
    if t and fmt:
        return f"{t}<{fmt}>"
    if t:
        return str(t)
    return json.dumps(resolved, sort_keys=True, ensure_ascii=False)[:64]


def _structural_variant_signature(variant: Any, root_doc: dict[str, Any]) -> str:
    """Compute a structural fingerprint independent of component $ref naming."""
    if not isinstance(variant, dict):
        return str(variant)
    resolved = _merge_all_of(variant, root_doc, frozenset())
    t = resolved.get("type")
    fmt = resolved.get("format")
    props = resolved.get("properties")
    if isinstance(props, dict) and props:
        prop_parts: list[str] = []
        for k in sorted(props):
            sub = _merge_all_of(props[k] or {}, root_doc, frozenset()) if isinstance(props[k], dict) else {}
            sub_t = sub.get("type")
            if "const" in sub:
                prop_parts.append(f"{k}={sub['const']!r}")
            elif isinstance(sub.get("enum"), list) and len(sub["enum"]) <= 3:
                prop_parts.append(f"{k}:enum({','.join(map(str, sub['enum']))})")
            elif sub_t:
                prop_parts.append(f"{k}:{sub_t}")
            else:
                prop_parts.append(k)
        req = ",".join(sorted(resolved.get("required") or []))
        return f"struct({';'.join(prop_parts)}|req:{req})"
    if t and fmt:
        return f"struct({t}<{fmt}>)"
    if t:
        return f"struct({t})"
    return f"struct({json.dumps(resolved, sort_keys=True, ensure_ascii=False)[:80]})"


def _canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False)


def _format_if_condition(if_schema: Any) -> str:
    if not isinstance(if_schema, dict):
        return str(if_schema)[:48]
    props = if_schema.get("properties")
    if isinstance(props, dict) and props:
        parts = []
        for k, v in sorted(props.items()):
            if isinstance(v, dict):
                if "const" in v:
                    parts.append(f"{k}={v['const']!r}")
                elif isinstance(v.get("enum"), list):
                    parts.append(f"{k} in {v['enum']}")
                elif "type" in v:
                    parts.append(f"{k}:{v['type']}")
                else:
                    parts.append(k)
            else:
                parts.append(k)
        return ", ".join(parts)
    if "required" in if_schema and isinstance(if_schema["required"], list):
        return f"has({','.join(map(str, if_schema['required']))})"
    return _canonical_json(if_schema)[:48]


def _extract_conditional_rules(schema: dict[str, Any]) -> list[dict[str, Any]]:
    rules: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    candidates = list(schema.get("_conditional_rules") or [])
    if "if" in schema and ("then" in schema or "else" in schema):
        candidates.append(
            {"if": schema["if"], "then": schema.get("then"), "else": schema.get("else")}
        )
    for item in candidates:
        if not isinstance(item, dict) or "if" not in item:
            continue
        key = _canonical_json(item)
        if key not in seen_keys:
            seen_keys.add(key)
            rules.append(item)
    return rules


def _compare_conditionals(
    old_s: dict[str, Any],
    new_s: dict[str, Any],
    old_root: dict[str, Any],
    new_root: dict[str, Any],
    path: str,
    method: str,
    location: str,
    direction: str,
    changes: list[dict[str, Any]],
    depth: int,
    visited: frozenset[tuple[str, str]],
) -> None:
    """Compare JSON Schema if/then/else conditional requirements and branch constraints."""
    old_rules = _extract_conditional_rules(old_s)
    new_rules = _extract_conditional_rules(new_s)
    if not old_rules and not new_rules:
        return

    old_by_if = {_canonical_json(r["if"]): r for r in old_rules}
    new_by_if = {_canonical_json(r["if"]): r for r in new_rules}
    old_base_req = set(old_s.get("required") or [])
    new_base_req = set(new_s.get("required") or [])

    def _check_added_branch(branch_name: str, cond_label: str, branch_raw: Any) -> None:
        if not isinstance(branch_raw, dict):
            return
        branch = _merge_all_of(branch_raw, new_root, frozenset())
        b_req = [r for r in (branch.get("required") or []) if r not in old_base_req]
        if direction == "request":
            for req_field in b_req:
                _add_change(
                    changes,
                    "breaking",
                    path,
                    method,
                    "required_field_added",
                    f"条件分支 if({cond_label}) -> {branch_name} 新增必填字段 {location}.{req_field}。",
                    f"{location}.{req_field}",
                )
            b_props = branch.get("properties") if isinstance(branch.get("properties"), dict) else {}
            parent_old_props = old_s.get("properties") if isinstance(old_s.get("properties"), dict) else {}
            for pk in sorted(b_props):
                if pk in parent_old_props and isinstance(b_props[pk], dict):
                    _compare_schemas(
                        parent_old_props[pk],
                        b_props[pk],
                        old_root,
                        new_root,
                        path,
                        method,
                        f"{location}.{pk}",
                        direction,
                        changes,
                        depth + 1,
                        visited,
                    )
        else:
            for req_field in b_req:
                _add_change(
                    changes,
                    "safe",
                    path,
                    method,
                    "field_became_required",
                    f"条件分支 if({cond_label}) -> {branch_name} 保证响应返回 {location}.{req_field}。",
                    f"{location}.{req_field}",
                )

    for if_key, new_rule in new_by_if.items():
        cond_label = _format_if_condition(new_rule["if"])
        if if_key not in old_by_if:
            _check_added_branch("then", cond_label, new_rule.get("then"))
            _check_added_branch("else", cond_label, new_rule.get("else"))
            continue

        old_rule = old_by_if[if_key]
        for branch_name in ("then", "else"):
            old_b_raw = old_rule.get(branch_name)
            new_b_raw = new_rule.get(branch_name)
            if not old_b_raw and new_b_raw:
                _check_added_branch(branch_name, cond_label, new_b_raw)
            elif old_b_raw and not new_b_raw:
                old_b = _merge_all_of(old_b_raw, old_root, frozenset())
                dropped = [r for r in (old_b.get("required") or []) if r not in new_base_req]
                if direction == "response":
                    for req_field in dropped:
                        _add_change(
                            changes,
                            "breaking",
                            path,
                            method,
                            "field_became_optional",
                            f"条件分支 if({cond_label}) -> {branch_name} 移除必返保证 {location}.{req_field}。",
                            f"{location}.{req_field}",
                        )
            elif isinstance(old_b_raw, dict) and isinstance(new_b_raw, dict):
                old_b = _merge_all_of(old_b_raw, old_root, frozenset())
                new_b = _merge_all_of(new_b_raw, new_root, frozenset())
                old_b_req = set(old_b.get("required") or [])
                new_b_req = set(new_b.get("required") or [])
                if direction == "request":
                    for req_field in sorted(new_b_req - old_b_req - old_base_req):
                        _add_change(
                            changes,
                            "breaking",
                            path,
                            method,
                            "required_field_added",
                            f"条件分支 if({cond_label}) -> {branch_name} 新增必填字段 {location}.{req_field}。",
                            f"{location}.{req_field}",
                        )
                else:
                    for req_field in sorted(old_b_req - new_b_req - new_base_req):
                        _add_change(
                            changes,
                            "breaking",
                            path,
                            method,
                            "field_became_optional",
                            f"条件分支 if({cond_label}) -> {branch_name} 取消必返约束 {location}.{req_field}。",
                            f"{location}.{req_field}",
                        )
                if isinstance(old_b.get("properties"), dict) or isinstance(new_b.get("properties"), dict):
                    _compare_schemas(
                        old_b,
                        new_b,
                        old_root,
                        new_root,
                        path,
                        method,
                        f"{location}[if({cond_label}).{branch_name}]",
                        direction,
                        changes,
                        depth + 1,
                        visited,
                    )

    for if_key, old_rule in old_by_if.items():
        if if_key in new_by_if:
            continue
        cond_label = _format_if_condition(old_rule["if"])
        if direction == "response":
            for branch_name in ("then", "else"):
                old_b_raw = old_rule.get(branch_name)
                if isinstance(old_b_raw, dict):
                    old_b = _merge_all_of(old_b_raw, old_root, frozenset())
                    for req_field in sorted(set(old_b.get("required") or []) - new_base_req):
                        _add_change(
                            changes,
                            "breaking",
                            path,
                            method,
                            "field_became_optional",
                            f"响应移除条件分支 if({cond_label}) -> {branch_name} 对 {location}.{req_field} 的必返保证。",
                            f"{location}.{req_field}",
                        )


def _extract_dependent_required(schema: dict[str, Any]) -> dict[str, set[str]]:
    """Extract Draft 2020-12 dependentRequired and Draft-07 property-list dependencies."""
    out: dict[str, set[str]] = {}
    dr = schema.get("dependentRequired")
    if isinstance(dr, dict):
        for k, vals in dr.items():
            if isinstance(vals, list):
                out.setdefault(str(k), set()).update(str(v) for v in vals)
    deps = schema.get("dependencies")
    if isinstance(deps, dict):
        for k, vals in deps.items():
            if isinstance(vals, list):
                out.setdefault(str(k), set()).update(str(v) for v in vals)
    return out


def _compare_dependent_required(
    old_s: dict[str, Any],
    new_s: dict[str, Any],
    path: str,
    method: str,
    location: str,
    direction: str,
    changes: list[dict[str, Any]],
) -> None:
    old_dep = _extract_dependent_required(old_s)
    new_dep = _extract_dependent_required(new_s)
    if not old_dep and not new_dep:
        return
    old_base_req = set(old_s.get("required") or [])
    new_base_req = set(new_s.get("required") or [])

    for trigger in sorted(set(old_dep) | set(new_dep)):
        old_set = old_dep.get(trigger, set())
        new_set = new_dep.get(trigger, set())
        if direction == "request":
            for req_field in sorted(new_set - old_set - old_base_req):
                _add_change(
                    changes,
                    "breaking",
                    path,
                    method,
                    "required_field_added",
                    f"依赖约束 dependentRequired 要求：当提供 {location}.{trigger} 时，{location}.{req_field} 变为必填。",
                    f"{location}.{req_field}",
                )
            for req_field in sorted(old_set - new_set - new_base_req):
                _add_change(
                    changes,
                    "safe",
                    path,
                    method,
                    "field_became_optional",
                    f"请求放宽依赖约束：提供 {location}.{trigger} 时不再强制要求 {location}.{req_field}。",
                    f"{location}.{req_field}",
                )
        else:
            for req_field in sorted(old_set - new_set - new_base_req):
                _add_change(
                    changes,
                    "breaking",
                    path,
                    method,
                    "field_became_optional",
                    f"响应移除依赖必返约束：返回 {location}.{trigger} 时不再保证包含 {location}.{req_field}。",
                    f"{location}.{req_field}",
                )
            for req_field in sorted(new_set - old_set - old_base_req):
                _add_change(
                    changes,
                    "safe",
                    path,
                    method,
                    "field_became_required",
                    f"响应新增依赖必返保证：返回 {location}.{trigger} 时将保证包含 {location}.{req_field}。",
                    f"{location}.{req_field}",
                )


def _compare_discriminator(
    old_s: dict[str, Any],
    new_s: dict[str, Any],
    path: str,
    method: str,
    location: str,
    direction: str,
    changes: list[dict[str, Any]],
) -> None:
    old_d = old_s.get("discriminator")
    new_d = new_s.get("discriminator")
    if not isinstance(old_d, dict) and not isinstance(new_d, dict):
        return
    old_prop = old_d.get("propertyName") if isinstance(old_d, dict) else None
    new_prop = new_d.get("propertyName") if isinstance(new_d, dict) else None
    if old_prop and new_prop and old_prop != new_prop:
        _add_change(
            changes,
            "breaking",
            path,
            method,
            "type_changed",
            f"{location} discriminator.propertyName 由 {old_prop} 变更为 {new_prop}。",
            f"{location}.discriminator",
        )
    old_map = old_d.get("mapping") if isinstance(old_d, dict) and isinstance(old_d.get("mapping"), dict) else {}
    new_map = new_d.get("mapping") if isinstance(new_d, dict) and isinstance(new_d.get("mapping"), dict) else {}
    if old_map:
        for mk in sorted(set(old_map) - set(new_map)):
            _add_change(
                changes,
                "breaking" if direction == "request" else "warning",
                path,
                method,
                "variant_removed",
                f"{location} discriminator.mapping 移除多态映射键：{mk}。",
                f"{location}.discriminator.mapping.{mk}",
            )


def _compare_schemas(
    old_raw: Any,
    new_raw: Any,
    old_root: dict[str, Any],
    new_root: dict[str, Any],
    path: str,
    method: str,
    location: str,
    direction: str,
    changes: list[dict[str, Any]],
    depth: int = 0,
    seen_pairs: frozenset[tuple[str, str]] | None = None,
) -> None:
    """Recursively compare two schemas in request or response direction."""
    if depth > 12:
        return

    old_ref = old_raw.get("$ref", "") if isinstance(old_raw, dict) else ""
    new_ref = new_raw.get("$ref", "") if isinstance(new_raw, dict) else ""
    visited = seen_pairs or frozenset()
    if old_ref and new_ref:
        pair = (old_ref, new_ref)
        if pair in visited:
            return
        visited = visited | {pair}

    old_s = _merge_all_of(old_raw or {}, old_root, frozenset())
    new_s = _merge_all_of(new_raw or {}, new_root, frozenset())

    old_types, old_nullable = _normalize_types(old_s)
    new_types, new_nullable = _normalize_types(new_s)

    # 0. Deprecation notice
    if not old_s.get("deprecated") and new_s.get("deprecated") is True:
        _add_change(
            changes,
            "warning",
            path,
            method,
            "deprecated_added",
            f"{location} 已标记为 deprecated。",
            location,
        )

    # 1. Type & narrowing checks
    if old_types and new_types and old_types != new_types:
        if old_types == {"number"} and new_types == {"integer"}:
            _add_change(
                changes,
                "breaking",
                path,
                method,
                "type_narrowed",
                f"{location} 类型从 number 收窄为 integer（浮点数不再合法）。",
                location,
            )
        elif old_types == {"integer"} and new_types == {"number"}:
            if direction == "request":
                _add_change(
                    changes,
                    "safe",
                    path,
                    method,
                    "type_widened",
                    f"{location} 请求类型从 integer 放宽为 number。",
                    location,
                )
            else:
                _add_change(
                    changes,
                    "warning",
                    path,
                    method,
                    "type_widened",
                    f"{location} 响应类型从 integer 变为 number，强整型解析器可能出现浮点精度差异。",
                    location,
                )
        else:
            old_label = "|".join(sorted(old_types))
            new_label = "|".join(sorted(new_types))
            _add_change(
                changes,
                "breaking",
                path,
                method,
                "type_changed",
                f"{location} 类型由 {old_label} 变更为 {new_label}。",
                location,
            )
            return

    # 2. Nullability checks
    if old_nullable != new_nullable:
        if direction == "request" and old_nullable and not new_nullable:
            _add_change(
                changes,
                "breaking",
                path,
                method,
                "nullability_changed",
                f"{location} 在请求中不再允许 null。",
                location,
            )
        elif direction == "response" and not old_nullable and new_nullable:
            _add_change(
                changes,
                "breaking",
                path,
                method,
                "nullability_changed",
                f"{location} 在响应中新增允许返回 null。",
                location,
            )

    # 3. Format checks
    old_fmt = old_s.get("format")
    new_fmt = new_s.get("format")
    if old_fmt != new_fmt:
        if direction == "request" and not old_fmt and new_fmt:
            _add_change(
                changes,
                "breaking",
                path,
                method,
                "format_narrowed",
                f"{location} 请求字段新增格式约束 format={new_fmt}。",
                location,
            )
        elif direction == "response" and old_fmt and not new_fmt:
            _add_change(
                changes,
                "warning",
                path,
                method,
                "format_removed",
                f"{location} 响应字段移除了格式约束 format={old_fmt}。",
                location,
            )
        elif old_fmt and new_fmt:
            _add_change(
                changes,
                "breaking",
                path,
                method,
                "format_narrowed",
                f"{location} 格式由 {old_fmt} 变更为 {new_fmt}。",
                location,
            )

    # 3b. Polymorphic oneOf / anyOf variant checks
    for poly_key in ("oneOf", "anyOf"):
        old_vars = old_s.get(poly_key)
        new_vars = new_s.get(poly_key)
        if isinstance(old_vars, list) and isinstance(new_vars, list):
            old_map: dict[str, Any] = {}
            old_sigs: list[str] = []
            for v in old_vars:
                sig = _variant_signature(v, old_root)
                old_sigs.append(sig)
                old_map.setdefault(sig, v)

            new_map: dict[str, Any] = {}
            new_sigs: list[str] = []
            for v in new_vars:
                sig = _variant_signature(v, new_root)
                new_sigs.append(sig)
                new_map.setdefault(sig, v)

            removed_sigs = [s for s in old_sigs if s not in new_map]
            added_sigs = [s for s in new_sigs if s not in old_map]

            # Match $ref-renamed variants that share an identical structural fingerprint
            paired_renames: list[tuple[str, str]] = []
            if removed_sigs and added_sigs:
                added_by_struct: dict[str, list[str]] = {}
                for sig in added_sigs:
                    if isinstance(new_map[sig], dict) and "$ref" in new_map[sig]:
                        st = _structural_variant_signature(new_map[sig], new_root)
                        added_by_struct.setdefault(st, []).append(sig)
                remaining_removed: list[str] = []
                matched_added: set[str] = set()
                for sig in removed_sigs:
                    if isinstance(old_map[sig], dict) and "$ref" in old_map[sig]:
                        st = _structural_variant_signature(old_map[sig], old_root)
                        candidates = [c for c in added_by_struct.get(st, []) if c not in matched_added]
                        if len(candidates) == 1:
                            matched_added.add(candidates[0])
                            paired_renames.append((sig, candidates[0]))
                            continue
                    remaining_removed.append(sig)
                removed_sigs = remaining_removed
                added_sigs = [s for s in added_sigs if s not in matched_added]

            for sig in removed_sigs:
                lvl = "breaking" if direction == "request" else "warning"
                _add_change(
                    changes,
                    lvl,
                    path,
                    method,
                    "variant_removed",
                    f"{location} {poly_key} 移除联合变体：{sig}。",
                    location,
                )
            for sig in added_sigs:
                lvl = "safe" if direction == "request" else "warning"
                _add_change(
                    changes,
                    lvl,
                    path,
                    method,
                    "variant_added",
                    f"{location} {poly_key} 新增联合变体：{sig}。",
                    location,
                )
            for old_sig, new_sig in paired_renames:
                _compare_schemas(
                    old_map[old_sig],
                    new_map[new_sig],
                    old_root,
                    new_root,
                    path,
                    method,
                    f"{location}.{poly_key}[{new_sig}]",
                    direction,
                    changes,
                    depth + 1,
                    visited,
                )
            for sig in old_sigs:
                if sig in new_map:
                    _compare_schemas(
                        old_map[sig],
                        new_map[sig],
                        old_root,
                        new_root,
                        path,
                        method,
                        f"{location}.{poly_key}[{sig}]",
                        direction,
                        changes,
                        depth + 1,
                        visited,
                    )
        elif isinstance(old_vars, list) and not isinstance(new_vars, list):
            _add_change(
                changes,
                "breaking",
                path,
                method,
                "variant_removed",
                f"{location} 移除了 {poly_key} 多态联合定义。",
                location,
            )
        elif not isinstance(old_vars, list) and isinstance(new_vars, list):
            _add_change(
                changes,
                "warning",
                path,
                method,
                "variant_added",
                f"{location} 新增了 {poly_key} 多态联合定义。",
                location,
            )

    # 4. Enum value checks
    old_enum = old_s.get("enum")
    new_enum = new_s.get("enum")
    if isinstance(old_enum, list) and isinstance(new_enum, list):
        removed_vals = [v for v in old_enum if v not in new_enum]
        added_vals = [v for v in new_enum if v not in old_enum]
        if removed_vals:
            _add_change(
                changes,
                "warning",
                path,
                method,
                "enum_value_removed",
                f"{location} 枚举移除取值：{', '.join(map(str, removed_vals))}。",
                location,
            )
        if added_vals:
            if direction == "response":
                _add_change(
                    changes,
                    "warning",
                    path,
                    method,
                    "enum_value_added",
                    f"{location} 响应枚举新增取值：{', '.join(map(str, added_vals))}。",
                    location,
                )
            else:
                _add_change(
                    changes,
                    "safe",
                    path,
                    method,
                    "enum_value_added",
                    f"{location} 请求枚举新增可用取值：{', '.join(map(str, added_vals))}。",
                    location,
                )
    elif old_enum is None and isinstance(new_enum, list):
        _add_change(
            changes,
            "breaking" if direction == "request" else "warning",
            path,
            method,
            "constraint_narrowed",
            f"{location} 新增枚举限制：{', '.join(map(str, new_enum))}。",
            location,
        )

    # 4b. JSON Schema `const` checks
    if "const" in old_s or "const" in new_s:
        if "const" not in old_s and "const" in new_s:
            _add_change(
                changes,
                "breaking" if direction == "request" else "safe",
                path,
                method,
                "constraint_narrowed" if direction == "request" else "const_added",
                f"{location} 新增固定值约束 (const: {new_s['const']!r})。",
                location,
            )
        elif "const" in old_s and "const" not in new_s:
            if direction == "response":
                _add_change(
                    changes,
                    "warning",
                    path,
                    method,
                    "enum_value_removed",
                    f"{location} 响应移除固定值约束 (原 const: {old_s['const']!r})。",
                    location,
                )
            else:
                _add_change(
                    changes,
                    "safe",
                    path,
                    method,
                    "constraint_relaxed",
                    f"{location} 请求放宽固定值约束 (原 const: {old_s['const']!r})。",
                    location,
                )
        elif old_s["const"] != new_s["const"]:
            _add_change(
                changes,
                "breaking",
                path,
                method,
                "type_changed",
                f"{location} 固定值 const 由 {old_s['const']!r} 变更为 {new_s['const']!r}。",
                location,
            )

    # 5. Numeric / string / array / regex / additionalProperties constraint checks
    old_pat = old_s.get("pattern")
    new_pat = new_s.get("pattern")
    if old_pat != new_pat:
        if direction == "request":
            if not old_pat and isinstance(new_pat, str):
                _add_change(
                    changes,
                    "breaking",
                    path,
                    method,
                    "constraint_narrowed",
                    f"{location} 新增请求正则约束 (pattern: {new_pat})。",
                    location,
                )
            elif isinstance(old_pat, str) and isinstance(new_pat, str):
                _add_change(
                    changes,
                    "breaking",
                    path,
                    method,
                    "constraint_narrowed",
                    f"{location} 请求正则约束变更 (pattern: {old_pat} -> {new_pat})。",
                    location,
                )
            elif isinstance(old_pat, str) and not new_pat:
                _add_change(
                    changes,
                    "safe",
                    path,
                    method,
                    "constraint_relaxed",
                    f"{location} 请求移除正则约束 (pattern: {old_pat})。",
                    location,
                )
        elif isinstance(old_pat, str) and not new_pat:
            _add_change(
                changes,
                "warning",
                path,
                method,
                "format_removed",
                f"{location} 响应移除正则约束 (pattern: {old_pat})。",
                location,
            )

    if direction == "request":
        for key, op, label in (
            ("minLength", "gt", "最小长度收紧"),
            ("maxLength", "lt", "最大长度收紧"),
            ("minimum", "gt", "最小值收紧"),
            ("maximum", "lt", "最大值收紧"),
            ("minItems", "gt", "最小元素数收紧"),
            ("maxItems", "lt", "最大元素数收紧"),
            ("minProperties", "gt", "最小属性数收紧"),
            ("maxProperties", "lt", "最大属性数收紧"),
        ):
            if key not in old_s and key in new_s and isinstance(new_s[key], (int, float)):
                _add_change(
                    changes,
                    "breaking",
                    path,
                    method,
                    "constraint_narrowed",
                    f"{location} 新增请求约束 ({key}: {new_s[key]})。",
                    location,
                )
            elif key in old_s and key in new_s and isinstance(old_s[key], (int, float)) and isinstance(new_s[key], (int, float)):
                tightened = (new_s[key] > old_s[key]) if op == "gt" else (new_s[key] < old_s[key])
                if tightened:
                    _add_change(
                        changes,
                        "breaking",
                        path,
                        method,
                        "constraint_narrowed",
                        f"{location} {label} ({key}: {old_s[key]} -> {new_s[key]})。",
                        location,
                    )

        for key, op, label in (
            ("exclusiveMinimum", "gt", "开区间下界收紧"),
            ("exclusiveMaximum", "lt", "开区间上界收紧"),
        ):
            old_v = old_s.get(key)
            new_v = new_s.get(key)
            if isinstance(new_v, bool):
                if new_v is True and old_v is not True:
                    _add_change(
                        changes,
                        "breaking",
                        path,
                        method,
                        "constraint_narrowed",
                        f"{location} 新增开区间边界约束 ({key}: true)。",
                        location,
                    )
            elif isinstance(new_v, (int, float)):
                if not isinstance(old_v, (int, float)) or isinstance(old_v, bool):
                    _add_change(
                        changes,
                        "breaking",
                        path,
                        method,
                        "constraint_narrowed",
                        f"{location} 新增请求约束 ({key}: {new_v})。",
                        location,
                    )
                else:
                    tightened = (new_v > old_v) if op == "gt" else (new_v < old_v)
                    if tightened:
                        _add_change(
                            changes,
                            "breaking",
                            path,
                            method,
                            "constraint_narrowed",
                            f"{location} {label} ({key}: {old_v} -> {new_v})。",
                            location,
                        )

        if not old_s.get("uniqueItems") and new_s.get("uniqueItems") is True:
            _add_change(
                changes,
                "breaking",
                path,
                method,
                "constraint_narrowed",
                f"{location} 新增数组元素唯一性约束 (uniqueItems: true)。",
                location,
            )

        old_mult = old_s.get("multipleOf")
        new_mult = new_s.get("multipleOf")
        if isinstance(new_mult, (int, float)) and not isinstance(new_mult, bool):
            if not isinstance(old_mult, (int, float)) or isinstance(old_mult, bool):
                _add_change(
                    changes,
                    "breaking",
                    path,
                    method,
                    "constraint_narrowed",
                    f"{location} 新增步长倍数约束 (multipleOf: {new_mult})。",
                    location,
                )
            elif old_mult > 0 and new_mult > 0 and old_mult != new_mult:
                ratio = new_mult / old_mult
                if abs(ratio - round(ratio)) > 1e-9:
                    _add_change(
                        changes,
                        "breaking",
                        path,
                        method,
                        "constraint_narrowed",
                        f"{location} 步长倍数约束收紧/不兼容 (multipleOf: {old_mult} -> {new_mult})。",
                        location,
                    )
                elif ratio > 1:
                    _add_change(
                        changes,
                        "breaking",
                        path,
                        method,
                        "constraint_narrowed",
                        f"{location} 步长倍数约束收紧 (multipleOf: {old_mult} -> {new_mult})。",
                        location,
                    )

        if old_s.get("additionalProperties", True) is not False and new_s.get("additionalProperties") is False:
            _add_change(
                changes,
                "breaking",
                path,
                method,
                "constraint_narrowed",
                f"{location} 请求对象禁止未声明额外字段 (additionalProperties: false)。",
                location,
            )

        if isinstance(new_s.get("propertyNames"), dict):
            old_pn = old_s.get("propertyNames") if isinstance(old_s.get("propertyNames"), dict) else {}
            _compare_schemas(
                old_pn,
                new_s["propertyNames"],
                old_root,
                new_root,
                path,
                method,
                f"{location}.<key>",
                "request",
                changes,
                depth + 1,
                visited,
            )

    old_add_props = old_s.get("additionalProperties")
    new_add_props = new_s.get("additionalProperties")
    if isinstance(new_add_props, dict):
        if isinstance(old_add_props, dict):
            _compare_schemas(
                old_add_props,
                new_add_props,
                old_root,
                new_root,
                path,
                method,
                f"{location}.*",
                direction,
                changes,
                depth + 1,
                visited,
            )
        elif direction == "request" and old_add_props is not False:
            _add_change(
                changes,
                "breaking",
                path,
                method,
                "constraint_narrowed",
                f"{location} 请求对象额外属性新增类型约束 (additionalProperties schema)。",
                f"{location}.*",
            )

    if direction == "response":
        for key, label in (
            ("maxLength", "最大长度上限放宽"),
            ("maximum", "数值上限放宽"),
            ("maxItems", "最大元素数上限放宽"),
            ("maxProperties", "最大属性数上限放宽"),
        ):
            old_v = old_s.get(key)
            new_v = new_s.get(key)
            if isinstance(old_v, (int, float)) and not isinstance(old_v, bool):
                if key not in new_s:
                    _add_change(
                        changes,
                        "warning",
                        path,
                        method,
                        "constraint_widened",
                        f"{location} 响应移除上限约束 ({key}: {old_v} -> 无限制)，定长接收方需检查截断风险。",
                        location,
                    )
                elif isinstance(new_v, (int, float)) and not isinstance(new_v, bool) and new_v > old_v:
                    _add_change(
                        changes,
                        "warning",
                        path,
                        method,
                        "constraint_widened",
                        f"{location} 响应{label} ({key}: {old_v} -> {new_v})，定长接收方需检查截断风险。",
                        location,
                    )

    # 6. Object properties comparison
    old_props = old_s.get("properties") if isinstance(old_s.get("properties"), dict) else {}
    new_props = new_s.get("properties") if isinstance(new_s.get("properties"), dict) else {}
    old_req = set(old_s.get("required") or [])
    new_req = set(new_s.get("required") or [])

    if old_props or new_props:
        for prop_name in sorted(set(old_props) | set(new_props)):
            prop_loc = f"{location}.{prop_name}"
            if prop_name not in old_props:
                new_prop_s = _merge_all_of(new_props[prop_name] or {}, new_root, frozenset())
                is_req = prop_name in new_req
                if direction == "request" and is_req and not new_prop_s.get("readOnly"):
                    _add_change(
                        changes,
                        "breaking",
                        path,
                        method,
                        "required_field_added",
                        f"请求体新增必填字段 {prop_loc}。",
                        prop_loc,
                    )
                else:
                    _add_change(
                        changes,
                        "safe",
                        path,
                        method,
                        "optional_field_added",
                        f"{'请求' if direction == 'request' else '响应'}新增{'必填' if is_req else '可选'}字段 {prop_loc}。",
                        prop_loc,
                    )
            elif prop_name not in new_props:
                old_prop_s = _merge_all_of(old_props[prop_name] or {}, old_root, frozenset())
                was_req = prop_name in old_req
                if direction == "response":
                    if old_prop_s.get("writeOnly"):
                        continue
                    kind = "required_field_removed" if was_req else "field_removed"
                    _add_change(
                        changes,
                        "breaking",
                        path,
                        method,
                        kind,
                        f"响应删除{'必填' if was_req else ''}字段 {prop_loc}。",
                        prop_loc,
                    )
                else:
                    if was_req and not old_prop_s.get("readOnly"):
                        _add_change(
                            changes,
                            "breaking",
                            path,
                            method,
                            "required_field_removed",
                            f"请求体删除原必填字段 {prop_loc}。",
                            prop_loc,
                        )
                    elif not old_prop_s.get("readOnly"):
                        _add_change(
                            changes,
                            "warning",
                            path,
                            method,
                            "field_removed",
                            f"请求体移除可选字段 {prop_loc}。",
                            prop_loc,
                        )
            else:
                old_prop_s = _merge_all_of(old_props[prop_name] or {}, old_root, frozenset())
                new_prop_s = _merge_all_of(new_props[prop_name] or {}, new_root, frozenset())
                was_req = prop_name in old_req
                is_req = prop_name in new_req
                if not was_req and is_req:
                    if direction == "request" and not new_prop_s.get("readOnly"):
                        _add_change(
                            changes,
                            "breaking",
                            path,
                            method,
                            "field_became_required",
                            f"请求字段 {prop_loc} 由可选变为必填。",
                            prop_loc,
                        )
                    elif direction == "response" and not new_prop_s.get("writeOnly"):
                        _add_change(
                            changes,
                            "safe",
                            path,
                            method,
                            "field_became_required",
                            f"响应字段 {prop_loc} 由可选变为必返。",
                            prop_loc,
                        )
                elif was_req and not is_req:
                    if direction == "response" and not old_prop_s.get("writeOnly"):
                        _add_change(
                            changes,
                            "breaking",
                            path,
                            method,
                            "field_became_optional",
                            f"响应字段 {prop_loc} 由必填降级为可选（可能缺失）。",
                            prop_loc,
                        )
                    elif direction == "request" and not old_prop_s.get("readOnly"):
                        _add_change(
                            changes,
                            "safe",
                            path,
                            method,
                            "field_became_optional",
                            f"请求字段 {prop_loc} 由必填放宽为可选。",
                            prop_loc,
                        )

                if direction == "request" and old_prop_s.get("readOnly") and new_prop_s.get("readOnly"):
                    continue
                if direction == "response" and old_prop_s.get("writeOnly") and new_prop_s.get("writeOnly"):
                    continue

                _compare_schemas(
                    old_props[prop_name],
                    new_props[prop_name],
                    old_root,
                    new_root,
                    path,
                    method,
                    prop_loc,
                    direction,
                    changes,
                    depth + 1,
                    visited,
                )

    # 7. Array items & tuple prefixItems comparison
    if "items" in old_s and "items" in new_s:
        _compare_schemas(
            old_s["items"],
            new_s["items"],
            old_root,
            new_root,
            path,
            method,
            f"{location}[]",
            direction,
            changes,
            depth + 1,
            visited,
        )

    # 8. Conditional schemas (if/then/else), dependentRequired & discriminator
    _compare_conditionals(
        old_s,
        new_s,
        old_root,
        new_root,
        path,
        method,
        location,
        direction,
        changes,
        depth,
        visited,
    )
    _compare_dependent_required(old_s, new_s, path, method, location, direction, changes)
    _compare_discriminator(old_s, new_s, path, method, location, direction, changes)


def _extract_parameters(
    path_item: dict[str, Any], op_item: dict[str, Any], root_doc: dict[str, Any]
) -> dict[tuple[str, str], dict[str, Any]]:
    """Merge path-level and operation-level parameters keyed by (in, name)."""
    params: dict[tuple[str, str], dict[str, Any]] = {}
    for raw_list in (path_item.get("parameters") or [], op_item.get("parameters") or []):
        for raw_param in raw_list:
            param = resolve_ref(raw_param, root_doc)
            if isinstance(param, dict) and param.get("name") and param.get("in"):
                params[(str(param["in"]), str(param["name"]))] = param
    return params


def _param_schema(param: dict[str, Any]) -> Any:
    """Extract parameter schema directly or via OpenAPI 3.x content media map."""
    if "schema" in param:
        return param.get("schema", {})
    content = param.get("content")
    if isinstance(content, dict) and content:
        media = content.get("application/json") or next(iter(content.values()), None)
        if isinstance(media, dict):
            return media.get("schema", {})
    return {}


def _normalize_path_template(path: str) -> str:
    """Replace OpenAPI path parameter placeholders with '{}' for structural matching."""
    return re.sub(r"\{[^/}]+\}", "{}", path)


def _extract_path_param_names(path: str) -> list[str]:
    """Return ordered placeholder names in an OpenAPI path template."""
    return re.findall(r"\{([^/}]+)\}", path)


def _normalize_security_options(raw_security: Any) -> list[dict[str, frozenset[str]]]:
    """Normalize OpenAPI security requirement objects into a list of scheme->scopes dicts."""
    if not isinstance(raw_security, list):
        return []
    options: list[dict[str, frozenset[str]]] = []
    for entry in raw_security:
        if isinstance(entry, dict) and entry:
            norm = {
                str(scheme): frozenset(str(s) for s in (scopes or []))
                for scheme, scopes in entry.items()
            }
            if norm not in options:
                options.append(norm)
    return options


def _format_security_option(opt: dict[str, frozenset[str]]) -> str:
    parts = []
    for scheme in sorted(opt):
        scopes = sorted(opt[scheme])
        parts.append(f"{scheme}[{', '.join(scopes)}]" if scopes else scheme)
    return " + ".join(parts)


def _compare_security(
    old_op: dict[str, Any],
    new_op: dict[str, Any],
    old_root: dict[str, Any],
    new_root: dict[str, Any],
    path: str,
    method: str,
    changes: list[dict[str, Any]],
) -> None:
    """Compare effective OpenAPI security requirements (operation overrides top-level)."""
    old_raw = old_op["security"] if "security" in old_op else old_root.get("security")
    new_raw = new_op["security"] if "security" in new_op else new_root.get("security")

    old_opts = _normalize_security_options(old_raw)
    new_opts = _normalize_security_options(new_raw)

    if not old_opts and not new_opts:
        return
    if not old_opts and new_opts:
        desc = " 或 ".join(_format_security_option(o) for o in new_opts)
        _add_change(
            changes,
            "breaking",
            path,
            method,
            "security_requirement_added",
            f"端点新增鉴权要求：{desc}。",
            "security",
        )
        return
    if old_opts and not new_opts:
        _add_change(
            changes,
            "safe",
            path,
            method,
            "security_requirement_removed",
            "端点取消鉴权要求（允许匿名访问）。",
            "security",
        )
        return

    broken_count = 0
    for old_opt in old_opts:
        satisfied = any(
            set(new_opt.keys()).issubset(set(old_opt.keys()))
            and all(new_opt[s].issubset(old_opt[s]) for s in new_opt)
            for new_opt in new_opts
        )
        if satisfied:
            continue
        broken_count += 1
        same_scheme_narrowed = any(
            set(new_opt.keys()) == set(old_opt.keys())
            and any(not new_opt[s].issubset(old_opt[s]) for s in new_opt)
            for new_opt in new_opts
        )
        if same_scheme_narrowed:
            _add_change(
                changes,
                "breaking",
                path,
                method,
                "security_scope_narrowed",
                f"端点鉴权权限收紧（原方案 {_format_security_option(old_opt)} 需要更多 Scope）。",
                "security",
            )
        else:
            _add_change(
                changes,
                "breaking",
                path,
                method,
                "security_scheme_removed",
                f"端点不再支持原鉴权方案：{_format_security_option(old_opt)}。",
                "security",
            )

    if broken_count == 0:
        for new_opt in new_opts:
            already_covered = any(
                set(new_opt.keys()).issubset(set(old_opt.keys()))
                and all(new_opt[s].issubset(old_opt[s]) for s in new_opt)
                for old_opt in old_opts
            )
            if not already_covered:
                _add_change(
                    changes,
                    "safe",
                    path,
                    method,
                    "security_option_added",
                    f"端点新增可选鉴权方案：{_format_security_option(new_opt)}。",
                    "security",
                )


def _compare_operations(
    path: str,
    method: str,
    old_path_item: dict[str, Any],
    new_path_item: dict[str, Any],
    old_op: dict[str, Any],
    new_op: dict[str, Any],
    old_root: dict[str, Any],
    new_root: dict[str, Any],
    changes: list[dict[str, Any]],
    renamed_path_params: dict[str, str] | None = None,
) -> None:
    """Compare security, parameters, requestBody, and responses for a single HTTP operation."""
    if not old_op.get("deprecated") and new_op.get("deprecated") is True:
        _add_change(
            changes,
            "warning",
            path,
            method,
            "deprecated_added",
            f"端点 {method} {path} 已标记为 deprecated。",
            f"{method} {path}",
        )

    _compare_security(old_op, new_op, old_root, new_root, path, method, changes)

    # 1. Parameters
    old_params = _extract_parameters(old_path_item, old_op, old_root)
    new_params = _extract_parameters(new_path_item, new_op, new_root)
    handled_keys: set[tuple[str, str]] = set()

    if renamed_path_params:
        for old_name, new_name in renamed_path_params.items():
            old_key = ("path", old_name)
            new_key = ("path", new_name)
            if old_key in old_params and new_key in new_params:
                handled_keys.add(old_key)
                handled_keys.add(new_key)
                _compare_schemas(
                    _param_schema(old_params[old_key]),
                    _param_schema(new_params[new_key]),
                    old_root,
                    new_root,
                    path,
                    method,
                    f"param.path.{new_name}",
                    "request",
                    changes,
                )

    for key in sorted(set(old_params) | set(new_params)):
        if key in handled_keys:
            continue
        p_in, p_name = key
        loc = f"param.{p_in}.{p_name}"
        if key not in old_params:
            is_req = bool(new_params[key].get("required", p_in == "path"))
            if is_req:
                _add_change(
                    changes,
                    "breaking",
                    path,
                    method,
                    "required_param_added",
                    f"新增必填 {p_in} 参数 {p_name}。",
                    loc,
                )
            else:
                _add_change(
                    changes,
                    "safe",
                    path,
                    method,
                    "optional_param_added",
                    f"新增可选 {p_in} 参数 {p_name}。",
                    loc,
                )
        elif key not in new_params:
            _add_change(
                changes,
                "breaking",
                path,
                method,
                "param_removed",
                f"移除 {p_in} 参数 {p_name}。",
                loc,
            )
        else:
            op = old_params[key]
            np = new_params[key]
            old_req = bool(op.get("required", p_in == "path"))
            new_req = bool(np.get("required", p_in == "path"))
            if not old_req and new_req:
                _add_change(
                    changes,
                    "breaking",
                    path,
                    method,
                    "param_became_required",
                    f"{p_in} 参数 {p_name} 由可选变为必填。",
                    loc,
                )
            elif old_req and not new_req:
                _add_change(
                    changes,
                    "safe",
                    path,
                    method,
                    "param_became_optional",
                    f"{p_in} 参数 {p_name} 由必填放宽为可选。",
                    loc,
                )
            if not op.get("deprecated") and np.get("deprecated") is True:
                _add_change(
                    changes,
                    "warning",
                    path,
                    method,
                    "deprecated_added",
                    f"{p_in} 参数 {p_name} 已标记为 deprecated。",
                    loc,
                )
            if p_in in ("query", "header", "path"):
                default_style = "form" if p_in == "query" else "simple"
                old_style = op.get("style", default_style)
                new_style = np.get("style", default_style)
                default_explode = old_style == "form"
                old_explode = op.get("explode", default_explode)
                new_explode = np.get("explode", new_style == "form")
                if old_style != new_style or old_explode != new_explode:
                    _add_change(
                        changes,
                        "breaking",
                        path,
                        method,
                        "param_serialization_changed",
                        f"{p_in} 参数 {p_name} 序列化方式变更 (style: {old_style}->{new_style}, explode: {old_explode}->{new_explode})。",
                        loc,
                    )
            _compare_schemas(
                _param_schema(op),
                _param_schema(np),
                old_root,
                new_root,
                path,
                method,
                loc,
                "request",
                changes,
            )

    # 2. Request Body
    old_rb = resolve_ref(old_op.get("requestBody"), old_root) if old_op.get("requestBody") else None
    new_rb = resolve_ref(new_op.get("requestBody"), new_root) if new_op.get("requestBody") else None

    if not old_rb and new_rb:
        if new_rb.get("required"):
            _add_change(
                changes,
                "breaking",
                path,
                method,
                "required_request_body_added",
                "端点新增必填 requestBody。",
                "requestBody",
            )
        else:
            _add_change(
                changes,
                "safe",
                path,
                method,
                "optional_request_body_added",
                "端点新增可选 requestBody。",
                "requestBody",
            )
    elif old_rb and not new_rb:
        _add_change(
            changes,
            "breaking",
            path,
            method,
            "request_body_removed",
            "端点移除了 requestBody 定义。",
            "requestBody",
        )
    elif isinstance(old_rb, dict) and isinstance(new_rb, dict):
        if not old_rb.get("required") and new_rb.get("required"):
            _add_change(
                changes,
                "breaking",
                path,
                method,
                "request_body_became_required",
                "requestBody 由可选变为必填。",
                "requestBody",
            )
        elif old_rb.get("required") and not new_rb.get("required"):
            _add_change(
                changes,
                "safe",
                path,
                method,
                "request_body_became_optional",
                "requestBody 由必填放宽为可选。",
                "requestBody",
            )

        old_content = old_rb.get("content") or {}
        new_content = new_rb.get("content") or {}
        for mt in sorted(set(old_content) | set(new_content)):
            if mt not in new_content:
                _add_change(
                    changes,
                    "breaking",
                    path,
                    method,
                    "media_type_removed",
                    f"请求体不再支持媒体类型 {mt}。",
                    f"requestBody.{mt}",
                )
            elif mt not in old_content:
                _add_change(
                    changes,
                    "safe",
                    path,
                    method,
                    "media_type_added",
                    f"请求体新增支持媒体类型 {mt}。",
                    f"requestBody.{mt}",
                )
            else:
                _compare_schemas(
                    (old_content[mt] or {}).get("schema", {}),
                    (new_content[mt] or {}).get("schema", {}),
                    old_root,
                    new_root,
                    path,
                    method,
                    "body",
                    "request",
                    changes,
                )

    # 3. Responses & status code changes
    old_resps = old_op.get("responses") or {}
    new_resps = new_op.get("responses") or {}
    old_codes = {str(k) for k in old_resps}
    new_codes = {str(k) for k in new_resps}

    removed_codes = sorted(old_codes - new_codes)
    added_codes = sorted(new_codes - old_codes)

    old_2xx = {c for c in old_codes if c.startswith("2")}
    new_2xx = {c for c in new_codes if c.startswith("2")}

    # Handle 2xx replacement (e.g. 200 -> 201) as status_code_changed (warning),
    # and complete removal of all 2xx responses as status_code_removed (breaking).
    if removed_codes or added_codes:
        removed_2xx = [c for c in removed_codes if c.startswith("2")]
        added_2xx = [c for c in added_codes if c.startswith("2")]

        if old_2xx and not new_2xx:
            for code in removed_2xx:
                _add_change(
                    changes,
                    "breaking",
                    path,
                    method,
                    "status_code_removed",
                    f"移除成功响应状态码 {code} 且无替代 2xx 响应。",
                    f"response.{code}",
                )
        elif removed_2xx and added_2xx:
            _add_change(
                changes,
                "warning",
                path,
                method,
                "status_code_changed",
                f"成功响应状态码由 {', '.join(removed_2xx)} 变更为 {', '.join(added_2xx)}。",
                f"response.{','.join(added_2xx)}",
            )
            # Compare primary 2xx response schemas across the status code change
            old_r = resolve_ref(old_resps[removed_2xx[0]], old_root)
            new_r = resolve_ref(new_resps[added_2xx[0]], new_root)
            _compare_response_content(
                old_r, new_r, old_root, new_root, path, method, added_2xx[0], changes
            )
            for code in [c for c in removed_codes if not c.startswith("2")]:
                _add_change(
                    changes,
                    "warning",
                    path,
                    method,
                    "status_code_changed",
                    f"响应状态码 {code} 已移除。",
                    f"response.{code}",
                )
            for code in [c for c in added_codes if not c.startswith("2")]:
                _add_change(
                    changes,
                    "warning",
                    path,
                    method,
                    "status_code_changed",
                    f"新增响应状态码 {code}。",
                    f"response.{code}",
                )
        else:
            for code in removed_codes:
                _add_change(
                    changes,
                    "warning",
                    path,
                    method,
                    "status_code_changed",
                    f"响应状态码 {code} 已移除。",
                    f"response.{code}",
                )
            for code in added_codes:
                _add_change(
                    changes,
                    "warning" if not code.startswith("2") else "safe",
                    path,
                    method,
                    "status_code_changed" if not code.startswith("2") else "status_code_added",
                    f"新增响应状态码 {code}。",
                    f"response.{code}",
                )

    for code in sorted(old_codes & new_codes):
        old_r = resolve_ref(old_resps[code], old_root)
        new_r = resolve_ref(new_resps[code], new_root)
        _compare_response_content(
            old_r, new_r, old_root, new_root, path, method, code, changes
        )


def _compare_response_headers(
    old_r: dict[str, Any],
    new_r: dict[str, Any],
    old_root: dict[str, Any],
    new_root: dict[str, Any],
    path: str,
    method: str,
    code: str,
    changes: list[dict[str, Any]],
) -> None:
    """Compare OpenAPI response headers case-insensitively (ignoring Content-Type per spec)."""
    raw_old = old_r.get("headers") or {}
    raw_new = new_r.get("headers") or {}
    if not isinstance(raw_old, dict) and not isinstance(raw_new, dict):
        return

    old_map: dict[str, tuple[str, dict[str, Any]]] = {}
    if isinstance(raw_old, dict):
        for k, v in raw_old.items():
            if str(k).lower() == "content-type":
                continue
            resolved = resolve_ref(v, old_root)
            if isinstance(resolved, dict):
                old_map[str(k).lower()] = (str(k), resolved)

    new_map: dict[str, tuple[str, dict[str, Any]]] = {}
    if isinstance(raw_new, dict):
        for k, v in raw_new.items():
            if str(k).lower() == "content-type":
                continue
            resolved = resolve_ref(v, new_root)
            if isinstance(resolved, dict):
                new_map[str(k).lower()] = (str(k), resolved)

    for lk in sorted(set(old_map) | set(new_map)):
        if lk not in new_map:
            disp_name, old_h = old_map[lk]
            loc = f"response.{code}.header.{disp_name}"
            lvl = "breaking" if (old_h.get("required") or code.startswith("2")) else "warning"
            _add_change(
                changes,
                lvl,
                path,
                method,
                "header_removed",
                f"响应 {code} 移除响应头 {disp_name}。",
                loc,
            )
        elif lk not in old_map:
            disp_name, _ = new_map[lk]
            loc = f"response.{code}.header.{disp_name}"
            _add_change(
                changes,
                "safe",
                path,
                method,
                "header_added",
                f"响应 {code} 新增响应头 {disp_name}。",
                loc,
            )
        else:
            _, old_h = old_map[lk]
            disp_name, new_h = new_map[lk]
            loc = f"response.{code}.header.{disp_name}"
            if old_h.get("required") and not new_h.get("required"):
                _add_change(
                    changes,
                    "breaking",
                    path,
                    method,
                    "field_became_optional",
                    f"响应头 {disp_name} ({code}) 由必填降级为可选。",
                    loc,
                )
            elif not old_h.get("deprecated") and new_h.get("deprecated") is True:
                _add_change(
                    changes,
                    "warning",
                    path,
                    method,
                    "deprecated_added",
                    f"响应头 {disp_name} ({code}) 已标记为 deprecated。",
                    loc,
                )
            _compare_schemas(
                old_h.get("schema", {}),
                new_h.get("schema", {}),
                old_root,
                new_root,
                path,
                method,
                loc,
                "response",
                changes,
            )


def _compare_response_content(
    old_r: Any,
    new_r: Any,
    old_root: dict[str, Any],
    new_root: dict[str, Any],
    path: str,
    method: str,
    code: str,
    changes: list[dict[str, Any]],
) -> None:
    if not isinstance(old_r, dict) or not isinstance(new_r, dict):
        return
    _compare_response_headers(old_r, new_r, old_root, new_root, path, method, code, changes)
    old_content = old_r.get("content") or {}
    new_content = new_r.get("content") or {}
    for mt in sorted(set(old_content) | set(new_content)):
        if mt not in new_content:
            _add_change(
                changes,
                "breaking",
                path,
                method,
                "media_type_removed",
                f"响应 {code} 不再返回媒体类型 {mt}。",
                f"response.{code}.{mt}",
            )
        elif mt not in old_content:
            _add_change(
                changes,
                "safe",
                path,
                method,
                "media_type_added",
                f"响应 {code} 新增媒体类型 {mt}。",
                f"response.{code}.{mt}",
            )
        else:
            _compare_schemas(
                (old_content[mt] or {}).get("schema", {}),
                (new_content[mt] or {}).get("schema", {}),
                old_root,
                new_root,
                path,
                method,
                f"response.{code}",
                "response",
                changes,
            )


def _compute_risk(changes: list[dict[str, Any]]) -> tuple[int, str, dict[str, int], str]:
    """Compute 0-100 risk score, risk badge level, summary counts, and semver recommendation."""
    summary = {"breaking": 0, "warning": 0, "safe": 0}
    breaking_pts = 0
    warning_pts = 0

    for ch in changes:
        lvl = ch["level"]
        summary[lvl] = summary.get(lvl, 0) + 1
        if lvl == "breaking":
            breaking_pts += BREAKING_WEIGHTS.get(ch["kind"], 12)
        elif lvl == "warning":
            warning_pts += 7

    warning_pts = min(35, warning_pts)
    if summary["breaking"] > 0:
        # Ensure at least 35 when any breaking change is present
        risk_score = max(35, min(100, breaking_pts + warning_pts))
        recommended_semver = "major"
    elif summary["warning"] > 0:
        risk_score = min(45, warning_pts)
        recommended_semver = "minor"
    elif summary["safe"] > 0:
        risk_score = 0
        recommended_semver = "minor"
    else:
        risk_score = 0
        recommended_semver = "none"

    if risk_score >= 60 or summary["breaking"] >= 2:
        risk_level = "high"
    elif risk_score >= 20 or summary["breaking"] == 1 or summary["warning"] > 0:
        risk_level = "medium"
    else:
        risk_level = "low"

    return risk_score, risk_level, summary, recommended_semver


def _normalize_field_name(name: str) -> str:
    return re.sub(r"[_\-\s]+", "", name).lower()


def _extract_field_from_detail(detail: str, kind: str) -> tuple[str, str] | None:
    """Extract (scope_prefix, field_name) from field-add / field-remove change details."""
    m = re.search(r"(body|response\.[0-9]+|param\.[a-z]+\.[A-Za-z0-9_\-]+)((?:\.[A-Za-z0-9_\-\[\]]+)+)", detail)
    if not m:
        return None
    full_loc = f"{m.group(1)}{m.group(2)}"
    if "." not in full_loc:
        return None
    scope, leaf = full_loc.rsplit(".", 1)
    if not leaf or "[" in leaf:
        return None
    return scope, leaf


def _annotate_field_renames(changes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Pair likely renamed fields within the same (path, method, scope) and attach hints."""
    removed_entries: list[tuple[dict[str, Any], str, str]] = []
    added_entries: list[tuple[dict[str, Any], str, str]] = []

    for ch in changes:
        kind = ch.get("kind", "")
        if kind in ("field_removed", "required_field_removed"):
            parsed = _extract_field_from_detail(ch.get("detail", ""), kind)
            if parsed:
                removed_entries.append((ch, parsed[0], parsed[1]))
        elif kind in ("optional_field_added", "required_field_added"):
            parsed = _extract_field_from_detail(ch.get("detail", ""), kind)
            if parsed:
                added_entries.append((ch, parsed[0], parsed[1]))

    detected: list[dict[str, Any]] = []
    used_added: set[int] = set()

    for rem_ch, rem_scope, rem_leaf in removed_entries:
        norm_rem = _normalize_field_name(rem_leaf)
        best_idx = -1
        best_score = 0.0
        best_match_type = ""
        best_leaf = ""
        for idx, (add_ch, add_scope, add_leaf) in enumerate(added_entries):
            if idx in used_added:
                continue
            if (
                add_ch.get("path") != rem_ch.get("path")
                or add_ch.get("method") != rem_ch.get("method")
                or add_scope != rem_scope
                or add_leaf == rem_leaf
            ):
                continue
            norm_add = _normalize_field_name(add_leaf)
            if norm_rem and norm_rem == norm_add:
                score = 1.0
                match_type = "exact_style"
            else:
                ratio = difflib.SequenceMatcher(None, norm_rem, norm_add).ratio()
                if ratio < 0.78:
                    continue
                score = ratio
                match_type = "similar_name"
            if score > best_score:
                best_score = score
                best_idx = idx
                best_match_type = match_type
                best_leaf = add_leaf

        if best_idx >= 0:
            used_added.add(best_idx)
            hint = {
                "from": rem_leaf,
                "to": best_leaf,
                "scope": rem_scope,
                "match_type": best_match_type,
                "similarity": round(best_score, 2),
            }
            rem_ch["rename_suggestion"] = hint
            mig = rem_ch.get("migration")
            if isinstance(mig, dict) and mig.get("client_action"):
                label = "命名风格疑似变更" if best_match_type == "exact_style" else "字段名称高度相似"
                mig["client_action"] = (
                    f"{mig['client_action']}（{label}：可能重命名为 {best_leaf}，请核对后映射。）"
                )
            detected.append(
                {
                    "path": rem_ch.get("path", ""),
                    "method": rem_ch.get("method", ""),
                    **hint,
                }
            )
    return detected


def _count_operations(doc: dict[str, Any]) -> int:
    total = 0
    paths = doc.get("paths") or {}
    if isinstance(paths, dict):
        for path_item in paths.values():
            if isinstance(path_item, dict):
                total += sum(1 for m in HTTP_METHODS if m in path_item)
    return total


def _compute_impact_summary(
    old_doc: dict[str, Any],
    new_doc: dict[str, Any],
    changes: list[dict[str, Any]],
    detected_renames: list[dict[str, Any]],
) -> dict[str, Any]:
    """Aggregate per-endpoint PR impact, rename hints, and contract inventory counts."""
    ep_map: dict[tuple[str, str], dict[str, Any]] = {}
    for ch in changes:
        key = (ch.get("method", "ALL"), ch.get("path", "/"))
        if key not in ep_map:
            ep_map[key] = {
                "method": key[0],
                "path": key[1],
                "breaking": 0,
                "warning": 0,
                "safe": 0,
            }
        lvl = ch.get("level", "safe")
        if lvl in ("breaking", "warning", "safe"):
            ep_map[key][lvl] += 1

    endpoints: list[dict[str, Any]] = []
    for item in ep_map.values():
        if item["breaking"] > 0:
            max_level = "breaking"
            semver_bump = "major"
        elif item["warning"] > 0:
            max_level = "warning"
            semver_bump = "minor"
        else:
            max_level = "safe"
            semver_bump = "minor"
        endpoints.append({**item, "max_level": max_level, "semver_bump": semver_bump})

    endpoints.sort(key=lambda e: (-e["breaking"], -e["warning"], -e["safe"], e["path"], e["method"]))

    old_schemas = len(((old_doc.get("components") or {}).get("schemas") or {}))
    new_schemas = len(((new_doc.get("components") or {}).get("schemas") or {}))

    return {
        "endpoints_affected": len(endpoints),
        "breaking_endpoints": sum(1 for e in endpoints if e["breaking"] > 0),
        "warning_endpoints": sum(1 for e in endpoints if e["breaking"] == 0 and e["warning"] > 0),
        "safe_endpoints": sum(1 for e in endpoints if e["breaking"] == 0 and e["warning"] == 0 and e["safe"] > 0),
        "endpoints": endpoints,
        "detected_renames": detected_renames,
        "contract_stats": {
            "old_endpoints": _count_operations(old_doc),
            "new_endpoints": _count_operations(new_doc),
            "old_schemas": old_schemas,
            "new_schemas": new_schemas,
        },
    }


def compute_diff(
    old_text: str, new_text: str, fmt: str = "auto"
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Parse both specs and compute semantic diff + metadata.

    Returns (diff_result_dict, parsed_new_doc).
    """
    old_doc, old_fmt = parse_spec_text(old_text, fmt=fmt, side="old")
    new_doc, new_fmt = parse_spec_text(new_text, fmt=fmt, side="new")

    changes: list[dict[str, Any]] = []
    old_paths = old_doc.get("paths") or {}
    new_paths = new_doc.get("paths") or {}

    is_standalone = bool(old_doc.get("_is_standalone_schema") or new_doc.get("_is_standalone_schema"))

    exact_paths = sorted(set(old_paths) & set(new_paths))
    old_only = sorted(set(old_paths) - set(new_paths))
    new_only = sorted(set(new_paths) - set(old_paths))

    # Pair paths whose templates differ only in {paramName} placeholders (unique 1-to-1 match)
    old_by_tpl: dict[str, list[str]] = {}
    for p in old_only:
        old_by_tpl.setdefault(_normalize_path_template(p), []).append(p)
    new_by_tpl: dict[str, list[str]] = {}
    for p in new_only:
        new_by_tpl.setdefault(_normalize_path_template(p), []).append(p)

    paired_paths: list[tuple[str, str, dict[str, str] | None]] = [(p, p, None) for p in exact_paths]
    matched_old: set[str] = set()
    matched_new: set[str] = set()

    for tpl, o_list in old_by_tpl.items():
        n_list = new_by_tpl.get(tpl, [])
        if "{}" in tpl and len(o_list) == 1 and len(n_list) == 1:
            op_path, np_path = o_list[0], n_list[0]
            matched_old.add(op_path)
            matched_new.add(np_path)
            old_names = _extract_path_param_names(op_path)
            new_names = _extract_path_param_names(np_path)
            param_map = {
                on: nn for on, nn in zip(old_names, new_names) if on != nn
            }
            _add_change(
                changes,
                "breaking",
                np_path,
                "ALL",
                "path_param_renamed",
                f"路径参数模板由 {op_path} 重命名为 {np_path}。",
                np_path,
            )
            paired_paths.append((op_path, np_path, param_map or None))

    for path in sorted(p for p in old_only if p not in matched_old):
        _add_change(
            changes,
            "breaking",
            path,
            "ALL",
            "path_removed",
            f"路径 {path} 已从新版契约中完全删除。",
            path,
        )

    for path in sorted(p for p in new_only if p not in matched_new):
        _add_change(
            changes,
            "safe",
            path,
            "ALL",
            "path_added",
            f"新增端点路径 {path}。",
            path,
        )

    for old_path_key, new_path_key, renamed_params in sorted(paired_paths, key=lambda x: x[1]):
        old_item = resolve_ref(old_paths[old_path_key] or {}, old_doc)
        new_item = resolve_ref(new_paths[new_path_key] or {}, new_doc)
        old_methods = {m for m in HTTP_METHODS if m in old_item}
        new_methods = {m for m in HTTP_METHODS if m in new_item}

        for m in sorted(old_methods | new_methods):
            method_label = "SCHEMA" if is_standalone else m.upper()
            if m not in new_methods:
                _add_change(
                    changes,
                    "breaking",
                    new_path_key,
                    method_label,
                    "method_removed",
                    f"端点 {method_label} {new_path_key} 已移除。",
                    f"{method_label} {new_path_key}",
                )
            elif m not in old_methods:
                _add_change(
                    changes,
                    "safe",
                    new_path_key,
                    method_label,
                    "method_added",
                    f"端点 {new_path_key} 新增 {method_label} 方法。",
                    f"{method_label} {new_path_key}",
                )
            else:
                _compare_operations(
                    new_path_key,
                    method_label,
                    old_item,
                    new_item,
                    old_item[m] or {},
                    new_item[m] or {},
                    old_doc,
                    new_doc,
                    changes,
                    renamed_path_params=renamed_params,
                )

    # Sort breaking first, then warning, then safe
    order = {"breaking": 0, "warning": 1, "safe": 2}
    changes.sort(key=lambda c: (order.get(c["level"], 9), c["path"], c["method"]))

    detected_renames = _annotate_field_renames(changes)
    impact = _compute_impact_summary(old_doc, new_doc, changes, detected_renames)
    risk_score, risk_level, summary, recommended_semver = _compute_risk(changes)

    result = {
        "risk_score": risk_score,
        "risk_level": risk_level,
        "recommended_semver": recommended_semver,
        "detected_formats": {"old": old_fmt, "new": new_fmt},
        "summary": summary,
        "impact": impact,
        "changes": changes,
    }
    return result, new_doc
