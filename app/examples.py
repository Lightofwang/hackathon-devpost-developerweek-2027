"""Three built-in OpenAPI 3.x example pairs for one-click diffing."""

from __future__ import annotations

EXAMPLES = [
    {
        "id": "orders-payment-v2",
        "title": "订单支付 API v1 → v2",
        "subtitle": "YAML · 高风险破坏性变更",
        "format": "yaml",
        "description": "包含删路径、请求体新增必填字段、金额类型收窄 (number→integer)、枚举删值与新增可选字段。",
        "tags": ["Breaking", "Warning", "Safe"],
        "old": """openapi: 3.0.3
info:
  title: Checkout Orders API
  version: 1.4.0
paths:
  /v1/orders:
    post:
      summary: Create order
      requestBody:
        required: true
        content:
          application/json:
            schema:
              $ref: '#/components/schemas/CreateOrderRequest'
      responses:
        '201':
          description: Created
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/Order'
  /v1/orders/{order_id}/legacy:
    get:
      summary: Legacy order lookup
      parameters:
        - name: order_id
          in: path
          required: true
          schema:
            type: string
      responses:
        '200':
          description: Legacy Order
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/Order'
components:
  schemas:
    CreateOrderRequest:
      type: object
      required:
        - customer_id
        - amount
        - payment_method
      properties:
        customer_id:
          type: string
        amount:
          type: number
          minimum: 1
        payment_method:
          type: string
          enum:
            - CARD
            - ACH
            - WIRE_TRANSFER
    Order:
      type: object
      required:
        - order_id
        - amount
        - status
      properties:
        order_id:
          type: string
        amount:
          type: number
        currency:
          type: string
          default: USD
        status:
          type: string
          enum:
            - pending
            - paid
            - failed
""",
        "new": """openapi: 3.0.3
info:
  title: Checkout Orders API
  version: 2.0.0
paths:
  /v1/orders:
    post:
      summary: Create order
      requestBody:
        required: true
        content:
          application/json:
            schema:
              $ref: '#/components/schemas/CreateOrderRequest'
      responses:
        '201':
          description: Created
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/Order'
components:
  schemas:
    CreateOrderRequest:
      type: object
      required:
        - customer_id
        - amount
        - payment_method
        - idempotency_key
      properties:
        customer_id:
          type: string
        idempotency_key:
          type: string
          format: uuid
        amount:
          type: integer
          minimum: 100
        payment_method:
          type: string
          enum:
            - CARD
            - ACH
        metadata:
          type: object
          properties:
            source:
              type: string
    Order:
      type: object
      required:
        - order_id
        - amount
        - status
      properties:
        order_id:
          type: string
        amount:
          type: integer
        currency:
          type: string
          default: USD
        status:
          type: string
          enum:
            - pending
            - paid
            - failed
        receipt_url:
          type: string
          format: uri
""",
    },
    {
        "id": "users-auth-v2",
        "title": "用户档案服务 v1 → v2",
        "subtitle": "JSON · 字段拆分与状态码变更",
        "format": "json",
        "description": "展示响应必填字段移除、200→201 状态码变更、角色枚举缩减与新增可选 timezone 字段。",
        "tags": ["Breaking", "Status Change", "JSON"],
        "old": """{
  "openapi": "3.0.3",
  "info": { "title": "Identity Profile API", "version": "1.2.0" },
  "paths": {
    "/users": {
      "post": {
        "summary": "Register user",
        "requestBody": {
          "required": true,
          "content": {
            "application/json": {
              "schema": {
                "type": "object",
                "required": ["email", "role"],
                "properties": {
                  "email": { "type": "string", "format": "email" },
                  "role": { "type": "string", "enum": ["admin", "member", "guest"] }
                }
              }
            }
          }
        },
        "responses": {
          "200": {
            "description": "User registered",
            "content": {
              "application/json": {
                "schema": { "$ref": "#/components/schemas/UserProfile" }
              }
            }
          }
        }
      }
    }
  },
  "components": {
    "schemas": {
      "UserProfile": {
        "type": "object",
        "required": ["user_id", "full_name", "email"],
        "properties": {
          "user_id": { "type": "string", "format": "uuid" },
          "full_name": { "type": "string" },
          "email": { "type": "string", "format": "email" },
          "role": { "type": "string", "enum": ["admin", "member", "guest"] }
        }
      }
    }
  }
}""",
        "new": """{
  "openapi": "3.0.3",
  "info": { "title": "Identity Profile API", "version": "2.0.0" },
  "paths": {
    "/users": {
      "post": {
        "summary": "Register user",
        "requestBody": {
          "required": true,
          "content": {
            "application/json": {
              "schema": {
                "type": "object",
                "required": ["email", "role"],
                "properties": {
                  "email": { "type": "string", "format": "email" },
                  "role": { "type": "string", "enum": ["admin", "member"] },
                  "timezone": { "type": "string" }
                }
              }
            }
          }
        },
        "responses": {
          "201": {
            "description": "User created",
            "content": {
              "application/json": {
                "schema": { "$ref": "#/components/schemas/UserProfile" }
              }
            }
          }
        }
      }
    }
  },
  "components": {
    "schemas": {
      "UserProfile": {
        "type": "object",
        "required": ["user_id", "email"],
        "properties": {
          "user_id": { "type": "string", "format": "uuid" },
          "given_name": { "type": "string" },
          "family_name": { "type": "string" },
          "email": { "type": "string", "format": "email" },
          "role": { "type": "string", "enum": ["admin", "member"] },
          "timezone": { "type": "string" }
        }
      }
    }
  }
}""",
    },
    {
        "id": "webhooks-safe-v2",
        "title": "Webhook 事件中心 v1.0 → v1.1",
        "subtitle": "YAML · 零破坏性平滑演进",
        "format": "yaml",
        "description": "完全向后兼容演进：新增投递查询路径、请求新增可选 retry_policy、查询参数由必填放宽为可选。",
        "tags": ["Safe", "Zero Risk", "Minor Bump"],
        "old": """openapi: 3.0.3
info:
  title: Webhook Dispatcher API
  version: 1.0.0
paths:
  /webhooks/events:
    post:
      summary: Dispatch webhook event
      parameters:
        - name: X-Workspace-Id
          in: header
          required: true
          schema:
            type: string
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required:
                - event_type
                - target_url
              properties:
                event_type:
                  type: string
                target_url:
                  type: string
                  format: uri
      responses:
        '202':
          description: Accepted
          content:
            application/json:
              schema:
                type: object
                required:
                  - delivery_id
                  - status
                properties:
                  delivery_id:
                    type: string
                  status:
                    type: string
                    enum:
                      - queued
                      - delivered
""",
        "new": """openapi: 3.0.3
info:
  title: Webhook Dispatcher API
  version: 1.1.0
paths:
  /webhooks/events:
    post:
      summary: Dispatch webhook event
      parameters:
        - name: X-Workspace-Id
          in: header
          required: false
          schema:
            type: string
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required:
                - event_type
                - target_url
              properties:
                event_type:
                  type: string
                target_url:
                  type: string
                  format: uri
                retry_policy:
                  type: object
                  properties:
                    max_attempts:
                      type: integer
                      default: 5
      responses:
        '202':
          description: Accepted
          content:
            application/json:
              schema:
                type: object
                required:
                  - delivery_id
                  - status
                properties:
                  delivery_id:
                    type: string
                  status:
                    type: string
                    enum:
                      - queued
                      - delivered
                  queued_at:
                    type: string
                    format: date-time
  /webhooks/deliveries:
    get:
      summary: List recent webhook deliveries
      responses:
        '200':
          description: Delivery list
          content:
            application/json:
              schema:
                type: object
                properties:
                  items:
                    type: array
                    items:
                      type: object
                      properties:
                        delivery_id:
                          type: string
                        status:
                          type: string
""",
    },
]
