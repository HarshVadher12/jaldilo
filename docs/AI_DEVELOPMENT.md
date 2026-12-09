# AI development

Whilst Claude was used to aid development of JaldiLo, the code was then analysed and further refined where necessary. Below is detail of how AI was utilised in development and issues that arose and were subsequently resolved.

## Development

Development was split into discrete components and not developed all in one go as would be the case if the AI was solely responsible for development.

1. **Application design** – Firstly, the application database, order division and adapter were designed. These informed the AI of what the application should resemble and so that the produced code reflected this.

2. **Component-wise development** – Database, service, API and front-end development were undertaken sequentially. Component development enabled the resultant code to be more readily analysed.

3. **Code analysis** – Components were manually analysed, with particular attention given to payment, user roles and database functionality. This facilitated the detection of issues that may impact on application functionality and/or security.

4. **Application testing** – A range of 25 tests were conducted using pytest to assess aspects such as product matching, data extraction, authentication, user roles, checkout, commission and order/payout state transitions.

5. **Application execution** – Post-development, test data was inserted into the database. The application was then executed in a browser and functionality was validated for customers, suppliers and administrators. Screenshots were also taken of the application using Playwright.

## Example prompts

Below are some examples of prompts given to the AI.

> Generate a script for `services/orders.py` that divides a basket into sub-orders specific to associated suppliers. Utilise Decimal with ROUND_HALF_UP for financial computation. Employ `with_for_update()` on database inventory records. Merge repeated products and report all stock related errors in one response along with a 409 status code. Sub-orders should each have commission applied at the relevant supplier's then current commission rate.

> Design a JSON data extraction tool to extract product data even if it lies within multiple layers of a API response. The solution must not assume a specific API response structure. Tests should also be written for this, using the two given fixtures.

Such prompts enabled specification of the anticipated functionality of the application components and aided the analysis of whether the generated code adhered to this.

## Issues and resolutions

During the analysis and testing stages of development, several issues were recognised in the AI-produced code. Some concerned data validation, and others concerned data extractions, matching and front-end display.

| No. | Issue | How issue was recognised | Resolution |
|---|---|---|---|
| 1 | `VendorOrderOut.customer_name` was flagged as mandatory, despite being set post-validation via `model_validate(order)`. As a consequence, validation would always fail when a vendor order was accessed. | Recognised during manual analysis of the code prior to application execution. | Default data was added to this field and the customer name was then set post-validation. |
| 2 | Some Zepto API results contained product data spread across differing objects. For example, `product.name`, `productVariant.id` and `sellingPrice`. As the original data extractions script was programmed to locate both name and price within the same dictionary, these products were not successfully extracted. | Recognised via execution of the `test_extract_zepto_shape_...` fixture test. | An extra `_flatten()` method was implemented to merge one layer of child objects with their parent object. Data extraction was then conducted upon the resulting merged object. |
| 3 | The JSON-LD quantity formula comprised both an 'or' and conditional statement but without sufficient parentheses. Based on Python's order of operations, this led to erroneous results in some instances. | Recognised during manual code analysis. | The formula was reformatted into two distinct statements to enhance clarity. |
| 4 | Instamart's "Aashirvaad Whole Wheat Atta 5 kg" and "Shudh Chakki Atta 5 kg" were not recognised as equivalent products. As the match score fell below 82, a second entry for this product was created. | Recognised by examining the `product_prices` table post-initial database seeding. | As merging dissimilar products could present greater complications than duplication, the match score cut-off was not altered. The fixture title was amended and the potential for using barcode and/or GTIN data alongside manual administrator assessment of poor matches was noted in the production documentation. |
| 5 | The newly revised sort feature defaulted to `datetime.min.timestamp()` where no date was specified. On some systems this could result in an `OverflowError`. | Recognised during manual code analysis. | As all comparison results include at least one offer, the `last_updated` property will never be None. The default value was therefore no longer required. |
| 6 | On the table display, a leading character preceded the '10m' text in the label if no discount was applicable for a product. | Recognised during analysis of application screenshots. | The label was altered to generate a list of valid options and then link these together using `join(' · ')`. |

## Git and Version Control

Version control was administered using Git. Changes were generally made in small, targeted increments and tagged with prefixes such as `feat:`, `test:`, `docs:`, `fix:` and `chore:`.

To prevent confidential information being uploaded to the Git repository, the `.env` file is not committed. Instead, an accompanying `.env.example` file illustrates what environment variables are required to execute the application.

A GitHub Actions CI/CD pipeline is also specified in the `.github/workflows/ci.yml` file. This executes the pytest tests and compiles the front-end upon pushing updates to the repository.

## Environment Variables

Application settings are controlled via `app/config.py` using `pydantic-settings`. These can be sourced either from environment variables or from the `backend/.env` file.

In production, confidential information including `JWT_SECRET` and `DATABASE_URL` is not hard coded. Although default values have been included, this is purely to facilitate local execution without further configuration being needed.

## Deployment

Depending on the deployment context, there are various deployment methods available:

| Deployment type | Details |
|---|---|
| Single container Docker deployment | Use `docker build -t jaldilo .` to construct an image and then execute it using `docker run -p 8000:8000 -e JWT_SECRET=… jaldilo`. The React front-end is compiled and is hosted via FastAPI. |
| Docker Compose (with PostgreSQL) | Execute `docker compose up --build` to deploy the application together with PostgreSQL. Sample data is added to the database and the application is executed on port 8000. Price information is refreshed every 30 minutes. |
| Render / Railway (with Supabase) | Firstly, establish a Supabase project and insert its PostgreSQL database URL (formatted as `postgresql+psycopg://`) into the `DATABASE_URL` variable. The repository can then be deployed as a Docker web service on Render or Railway. Appropriate values must also be entered for `JWT_SECRET` and `CORS_ORIGINS`. Finally, execute `python -m app.seed` once within the shell. |
| Discrete front-end deployment on Vercel | The `frontend/` directory can be independently deployed on Vercel. Here, `VITE_API_URL` should be defined as the location of the back-end API. Furthermore, the Vercel domain name must be appended to the back-end's `CORS_ORIGINS`. |

## Pre-production enhancements

Whilst the application largely fulfils the required functionalities, there are still areas that require enhancement ready for production deployment.

- Database migration should be handled using Alembic rather than `create_all`.
- HTTP-only cookies and refresh tokens should be introduced to further secure the authentication process.
- Rate limits should be placed around login endpoints in order to limit the number of potentially unauthorised login attempts.
- Formalised logging and integration of Sentry should be implemented to facilitate investigation of application errors.
- Finally, a genuine payment gateway should be included and webhook signatures verified to confirm that payment alerts are authentic.
