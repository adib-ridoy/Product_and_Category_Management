# Product and Category Management API

A standalone REST API for a small shop to manage categories, products, stock
quantities, and basic counts. The project uses FastAPI, Pydantic, SQLAlchemy,
Alembic, and PostgreSQL. There is no frontend.

## Requirements

- Python 3.12 or later and pip
- PostgreSQL and a database user with permission to create tables and indexes
- Git
- Optional: Postman for the included request collection

**All terminal commands in this README are for Windows PowerShell**, not Bash
or Command Prompt. Run them from the project root and use fictional data and
disposable databases when trying the examples.

## Setup

1. Clone the repository and open its root directory.
2. Check the Python 3 version selected by the Windows Python launcher:

   ```powershell
   py -3 --version
   ```

   It must be Python 3.12 or later. If an older version is selected, install a
   compatible version or select an installed newer version explicitly. For
   example, replace `<minor>` with its minor version in
   `py -3.<minor> -m venv .venv`.

   Create a virtual environment and install the application and test
   dependencies:

   ```powershell
   py -3 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -e ".[dev]"
   ```

   If you selected a version explicitly in the previous step, use that command
   instead of `py -3 -m venv .venv`. Newly released Python versions may require
   compatible dependency releases.

3. Create a PostgreSQL database for the application. For example, using a
   PostgreSQL role with permission to create databases:

   ```powershell
   createdb -U YOUR_POSTGRES_USER product_category_management
   ```

   Alternatively, create it using pgAdmin or another PostgreSQL client.
   The application database user needs permission to create and modify its
   tables.

4. Copy the example configuration:

   ```powershell
   Copy-Item .env.example .env
   ```

   Edit `.env` and replace the placeholders in `DATABASE_URL` with your local
   PostgreSQL connection details. Do not commit credentials; `.env` is ignored
   by Git. URL-encode special characters in the username or password.
5. Apply the migrations as described below, then start the API.

## Environment variables

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | Required application and Alembic connection URL, using the `postgresql+psycopg` driver. Read from the process environment or `.env`. |
| `TEST_DATABASE_URL` | Required only for `pytest --postgres`. Set it in the shell process; tests do not load this variable from `.env`. It must point to a separate disposable PostgreSQL database. |

Example format, with placeholders to replace locally:

```text
DATABASE_URL=postgresql+psycopg://YOUR_USER:YOUR_PASSWORD@localhost:5432/product_category_management
```

An environment variable takes precedence over the same setting in `.env`.
Keep real connection details out of source control.

## Migrations

Alembic uses `DATABASE_URL`. Check that it points to the intended database
before running a migration.

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic check
```

The first command applies pending migrations; the others show the current
revision and check for differences between the models and database schema.
To verify a fresh installation, point `DATABASE_URL` to a new disposable
database and run these commands there. Tests create their own tables and do
not replace migration verification.

The category hierarchy migration sets existing categories' `parent_id` to
null. Downgrading it removes parent links and requires category names to be
globally unique again; back up data and resolve duplicate names first.

When models change, generate and review a migration before applying it:

```powershell
.\.venv\Scripts\python.exe -m alembic revision --autogenerate -m "describe change"
```

## Run the API

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

The development server defaults to `http://127.0.0.1:8000`. Interactive API
documentation is available at `http://127.0.0.1:8000/docs`; the OpenAPI
schema is at `http://127.0.0.1:8000/openapi.json`. The reloading server is for
local development.

## High-level design (HLD)

The application is a standalone, layered REST API. A client sends HTTP requests
to FastAPI; the application validates them, applies business rules, and reads
or writes PostgreSQL. There is no frontend or external service.

```mermaid
flowchart LR
    Client["API client"] --> API["FastAPI routes and schemas"]
    API --> Services["Category and product services"]
    Services --> Repos["SQLAlchemy repositories"]
    API -->|"Summary counts"| Repos
    Repos --> DB[("PostgreSQL")]
    Alembic["Alembic migrations"] --> DB
```

- **API layer:** Routes, Pydantic schemas, and error handlers define the HTTP
  contract.
- **Service layer:** Category and product services enforce business rules and
  coordinate writes.
- **Data layer:** Repository classes query through SQLAlchemy; models and
  database constraints represent the stored data.
- **Database changes:** Alembic applies versioned schema migrations.

Authentication, authorization, external APIs, sales, inventory movement
history, and production deployment are outside the project scope.

## Low-level design (LLD)

| Component | Responsibility |
| --- | --- |
| [`app/main.py`](app/main.py) and [`app/api/v1/`](app/api/v1/) | Register versioned routers and expose category, product, and summary endpoints. |
| [`app/schemas/`](app/schemas/) | Validate requests and serialize responses, including decimal prices. |
| [`app/api/dependencies.py`](app/api/dependencies.py) | Create a request-scoped database session and supply repositories and services. |
| [`app/services/`](app/services/) | Enforce rules such as unique SKUs, existing categories, and restricted category deletion; coordinate commits. |
| [`app/repositories/`](app/repositories/) | Encapsulate CRUD, search, filters, and count queries. The summary route uses its repository directly. |
| [`app/models/`](app/models/) | Define the SQLAlchemy tables, relationship, indexes, and constraints. |
| [`app/api/errors.py`](app/api/errors.py) | Convert validation, service, HTTP, and unexpected errors into the common error envelope. |
| [`migrations/`](migrations/) | Maintain the versioned database schema. |

For example, creating a product follows this path:

1. The product route receives `POST /api/v1/products`; Pydantic validates the
   request before the route calls the service.
2. `ProductService` checks the category and SKU through its repositories.
3. `ProductRepository` adds and flushes the product; the service commits the
   transaction. Database constraints remain the final integrity safeguard.
4. The route serializes the product as JSON with status 201. Errors are
   handled centrally; the request-scoped session is closed after the request.

Services receive their dependencies rather than creating them internally,
which supports separation of responsibilities and testing. They depend on
the concrete repository classes and SQLAlchemy session; this is a pragmatic
design rather than a claim of strict dependency inversion.

## Entity-relationship diagram (ERD) and constraints

```mermaid
erDiagram
    CATEGORIES ||--o{ PRODUCTS : contains
    CATEGORIES o|--o{ CATEGORIES : parent_of
    CATEGORIES {
        integer id PK
        varchar name "NOT NULL; unique among siblings ignoring case"
        integer parent_id FK "nullable"
    }
    PRODUCTS {
        integer id PK
        varchar name "NOT NULL"
        varchar sku "NOT NULL; unique ignoring case"
        numeric price "NUMERIC(10,2); NOT NULL; >= 0"
        integer quantity "NOT NULL; >= 0"
        boolean is_active "NOT NULL"
        integer category_id FK "NOT NULL"
    }
```

One category can contain zero or many products and child categories; each
product belongs to exactly one category. A category's parent is optional.
Subcategories can have their own children:

```text
Beverages
`-- Juice
    `-- Orange Juice
```

**Database constraints**

- `categories.id` and `products.id` are generated integer primary keys.
- Unique indexes enforce case-insensitive category name uniqueness among
  siblings (including root categories) and global SKU uniqueness.
- `categories.parent_id` references `categories.id` with `ON DELETE RESTRICT`,
  preventing deletion of a category with children.
- `products.category_id` references `categories.id` with `ON DELETE RESTRICT`,
  so a referenced category cannot be deleted.
- All fields except `parent_id` are non-null. Check constraints require
  `price >= 0` and `quantity >= 0`; price is stored as `NUMERIC(10,2)`.

The API supports creating and moving categories through `parent_id`; category
responses remain flat. Product category filters include the selected category
and all its descendants.

**Additional API validation:** Names and SKUs are trimmed and must not be
blank; IDs must be positive; quantity must be a whole JSON number; and price
must be a non-negative decimal string with at most two fractional digits.
These input-format and nonblank rules are enforced by the application, not
by database check constraints.

## API design and usage

All endpoints use the `/api/v1` prefix.

| Method | Path | Purpose | Success |
| --- | --- | --- | --- |
| POST | `/categories` | Create a category | 201 |
| GET | `/categories` | List categories | 200 |
| GET | `/categories/{category_id}` | Get a category | 200 |
| PATCH | `/categories/{category_id}` | Update a category | 200 |
| DELETE | `/categories/{category_id}` | Delete an empty category | 204 |
| POST | `/products` | Create a product | 201 |
| GET | `/products` | List, search, and filter products | 200 |
| GET | `/products/{product_id}` | Get a product | 200 |
| PATCH | `/products/{product_id}` | Update a product | 200 |
| DELETE | `/products/{product_id}` | Delete a product | 204 |
| GET | `/summary` | Get total product and category counts | 200 |

### Request and response shapes

Request bodies and nonempty responses use JSON; successful DELETE responses
have no body. IDs in paths must be positive integers. Collection GET requests
return JSON arrays; individual GET, POST, and PATCH requests return an object.

| Operation | Request body | Response |
| --- | --- | --- |
| Create category | `{"name": "Fictional Beverages", "parent_id": null}` | Category with `id`, `name`, and `parent_id` |
| Update category | `{"name": "Fictional Drinks"}` or `{"parent_id": 1}` | Updated category |
| Create product | `name`, `sku`, `price`, `quantity`, `is_active`, `category_id` | Created product, including `id` |
| Update product | One or more product fields, for example `{"quantity": 0, "is_active": false}` | Updated product |
| Get summary | No body | `{"total_products": 1, "total_categories": 1}` |

Example product response after creation:

```json
{
  "id": 1,
  "name": "Fictional Orange Juice",
  "sku": "DRINK-001",
  "price": "4.50",
  "quantity": 12,
  "is_active": true,
  "category_id": 1
}
```

### Example requests

The following examples create records; run them only against a disposable
database. First create a category:

```powershell
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/v1/categories" `
  -ContentType "application/json" -Body '{"name":"Fictional Beverages"}'
```

To create a subcategory, pass the returned ID as `parent_id`:

```powershell
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/v1/categories" `
  -ContentType "application/json" -Body '{"name":"Fictional Juice","parent_id":1}'
```

Replace `1` with the actual parent ID. To move a category, send a PATCH request
with its new `parent_id`; send `{"parent_id": null}` to move it to the top
level. Omitting `parent_id` in a PATCH leaves its existing parent unchanged.

For example, replace `2` with the subcategory ID to move it to the top level:

```powershell
Invoke-RestMethod -Method Patch -Uri "http://127.0.0.1:8000/api/v1/categories/2" `
  -ContentType "application/json" -Body '{"parent_id":null}'
```

`GET /api/v1/categories` returns a flat list, for example:

```json
[
  {"id": 1, "name": "Fictional Beverages", "parent_id": null},
  {"id": 2, "name": "Fictional Juice", "parent_id": 1}
]
```

Use the returned category ID in the product request. The `1` below is only
an example:

```powershell
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/v1/products" `
  -ContentType "application/json" `
  -Body '{"name":"Fictional Orange Juice","sku":"DRINK-001","price":"4.50","quantity":12,"is_active":true,"category_id":1}'
```

Search by a case-insensitive name substring and optionally combine it with
category and active-status filters:

```powershell
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/products?name=orange&category_id=1&is_active=true"
```

All three query parameters are optional. `category_id` must be a positive
integer and includes products in that category and all descendant categories.
`is_active` must be `true` or `false`. Summary counts include active and
inactive products and count parent categories and subcategories together.
Products can be assigned directly to any category level.

### Input and business rules

- Category names are unique among siblings, and product SKUs are globally
  unique, ignoring case. Names and SKUs are trimmed and cannot be blank.
- A category's optional `parent_id` must reference an existing category.
  Categories cannot be moved under themselves or their descendants.
- A product requires a name, SKU, price, quantity, active status, and an
  existing category ID.
- Send price as a non-negative decimal **string**, with at most eight digits
  before the decimal point and two after it; for example, `"4.50"` or `"0"`.
  Responses serialize prices with two decimal places.
- Quantity is a non-negative whole number, and `is_active` is a JSON boolean.
- PATCH requests must include at least one valid field. A category's
  `parent_id` can be null to make it top-level; other null values and
  unknown fields are rejected.
- A category containing products, including inactive products, or child
  categories cannot be deleted. Successful deletes return 204 with no body.

### Errors

Errors use an `error` object containing `code`, `message`, and `details`.
For example, attempting to delete a category that contains products returns
409:

```json
{
  "error": {
    "code": "CATEGORY_IN_USE",
    "message": "A category containing products cannot be deleted.",
    "details": []
  }
}
```

Validation errors return 422 with field details. Missing records return 404;
duplicate sibling category names or SKUs and deletion of a category in use
return 409. A nonexistent category supplied for a product returns 422.
Unexpected errors return a generic 500 response and are logged by the
application.

| Status | Error code | Example cause |
| --- | --- | --- |
| 422 | `VALIDATION_ERROR` | Missing field, invalid price, or negative quantity |
| 422 | `INVALID_CATEGORY` | Product refers to a nonexistent category |
| 422 | `INVALID_CATEGORY_PARENT` | Parent does not exist or would create a cycle |
| 404 | `CATEGORY_NOT_FOUND` or `PRODUCT_NOT_FOUND` | Requested record does not exist |
| 409 | `CATEGORY_NAME_CONFLICT` or `SKU_CONFLICT` | Duplicate sibling name or SKU, ignoring case |
| 409 | `CATEGORY_IN_USE` | Attempt to delete a category with products or children |
| 404 or 405 | `NOT_FOUND` or `METHOD_NOT_ALLOWED` | Unknown route or unsupported method |
| 500 | `INTERNAL_SERVER_ERROR` | Unexpected server error |

### Postman collection

Import
[`api-collection/Product-and-Category-Management.postman_collection.json`](api-collection/Product-and-Category-Management.postman_collection.json)
into Postman. Select **No Environment** to avoid overriding collection
variables, set `baseUrl` to an API connected to a disposable database, and run
the requests in order. The collection creates fictional records, captures
their IDs, exercises hierarchy, filtering, and error cases, and deletes the
sample product, subcategory, and parent category at the end. If interrupted,
clean up its sample records before starting again.

## Testing

Install the `dev` dependencies and configure `DATABASE_URL` as described in
setup. The default test run uses an isolated, in-memory SQLite database:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

SQLite is used only for the default tests, not as the application database.
The PostgreSQL-specific isolation and migration tests are skipped in this mode.
SQLite tests do not establish that PostgreSQL constraints or migrations work.

To run against PostgreSQL, first create a **separate disposable** database.
Never use an application database or real data:

```powershell
createdb -U YOUR_POSTGRES_USER product_category_management_pytest
$env:TEST_DATABASE_URL = 'postgresql+psycopg://YOUR_USER:YOUR_PASSWORD@localhost:5432/product_category_management_pytest'
.\.venv\Scripts\python.exe -m pytest --postgres -q
```

Replace the placeholders locally and use a test role with permission to create
schemas and tables. The test URL must use `postgresql+psycopg`, its database
name must end in `_test` or `_pytest`, and its database name must differ from
the one in `DATABASE_URL`. The fixture also checks the actual database name.
Each test creates a unique schema inside a transaction and rolls it back,
including service commits; the fixture verifies that the schema was removed.
Keep the database disposable even with these safeguards. Unset the shell
variable when finished if desired:

```powershell
Remove-Item Env:\TEST_DATABASE_URL
```

## Test plan

**Objective:** Verify the functional requirements, business rules, response
contract, and database integrity using fictional data. Authentication,
performance, advanced concurrency, and deployment testing are out of scope.

**Prerequisites:** Install the dev dependencies and configure the application
as described above. Use isolated SQLite for quick tests and a separate,
disposable PostgreSQL database for PostgreSQL and migration checks. Never run
destructive tests against real data.

| Scenario | Expected result | Coverage |
| --- | --- | --- |
| Create, list, get, update, and delete an empty category | Correct data and success statuses; missing records return 404 | Automated category API and service tests |
| Create, list, get, update, reassign, and delete a product | Changes persist, the category exists, and deleted products return 404 | Automated product API and service tests |
| Duplicate sibling category name or SKU with different letter case | 409 with the relevant conflict code | Automated model, API, and service tests |
| Create or move a category | Parent is valid, sibling names remain unique, and cycles are rejected | Automated schema, API, and service tests |
| Delete a category containing an active or inactive product | 409 `CATEGORY_IN_USE`; the category remains | Automated API and service tests |
| Delete a category containing children | 409 `CATEGORY_IN_USE`; the parent and children remain | Automated model and service tests |
| Search by name and combine category and status filters | Matching products include descendants; name search ignores case | Automated repository and API tests |
| Count products and categories before and after changes | Counts include inactive products and all category levels | Automated API tests |
| Zero, negative, and fractional values; missing, null, or unknown fields | Zero is accepted where valid; invalid input returns 422 without an unintended write | Automated schema and API tests |
| Invalid category, missing record, and malformed request | Relevant 422 or 404 error uses the common envelope | Automated API tests |
| Inspect model constraints and translate database errors | Models declare expected constraints; known database conflicts map to business errors | Automated model and service tests |
| Fresh migration and existing-category upgrade | Upgrade reaches head; existing categories become roots and constraints reject invalid writes | PostgreSQL migration test and manual verification on disposable databases |

**Execution and exit criteria:**

1. Run the default Pytest suite and the PostgreSQL suite using the commands in
   [Testing](#testing). The PostgreSQL-only isolation and migration checks are
   expected to skip in the default SQLite run.
2. On a new disposable PostgreSQL database, apply the migrations and run
   `alembic current` and `alembic check` as described in
   [Migrations](#migrations). Verify the unique indexes, foreign key,
   deletion restriction, and non-negative checks with fictional data inside
   a transaction, then roll it back. Separately, on another disposable
   database, migrate only to `bdea02da5848`, insert fictional categories,
   upgrade to head, and confirm their names and IDs remain unchanged with
   `parent_id` set to null.
3. Optionally run the Postman collection in order against a disposable API
   database. If interrupted, clean up its sample records.
4. The plan passes when both automated suites pass apart from the stated
   SQLite skips, migration and constraint checks succeed, and no test data
   remains outside the disposable databases. Investigate failures and rerun
   the affected checks before considering the work complete.
