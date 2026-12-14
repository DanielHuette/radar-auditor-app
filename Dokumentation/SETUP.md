# Setting up the services

German version: [SETUP.de.md](SETUP.de.md)

You set this up once, in this order. Running the worker on the server is described in [SERVER.md](SERVER.md), daily work in the [operating manual](BETRIEBSANLEITUNG.md). The click paths match the services' interfaces at the end of 2026; if a button is named slightly differently by now, look for the closest word.

What you have at the end:

| Service | What for | What goes into the `.env` |
|---|---|---|
| Supabase, self-hosted on the same server | database, file storage, job queue | `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `SUPABASE_ROLE_TOKEN` |
| Google Cloud | load-time measurement (PageSpeed Insights), Google profile data (Places), access for audits with customer access | `GOOGLE_API_KEY`, `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET` |
| DataForSEO | search results, Maps, questions to ChatGPT and Gemini, Google AI mode, ads | `DATAFORSEO_LOGIN`, `DATAFORSEO_PASSWORD` |
| Apify | Google search, social media profiles | `APIFY_TOKEN` |
| OpenAI | optional: fallback route for ChatGPT | `OPENAI_API_KEY` |
| Anthropic Console | Claude Code in the container | `ANTHROPIC_API_KEY` |
| ntfy | optional: notice to the phone | `NTFY_SERVER`, `NTFY_TOPIC`, `NTFY_TOKEN` |

All keys go only into the `.env` on the server ([SERVER.md](SERVER.md) section 2), never into the repository and never into a message.

## 1. Supabase on your own server

Supabase runs as a group of containers on the same Hostinger server (`supabase-db`, `supabase-rest`, `supabase-auth`, `supabase-storage`, `supabase-studio` and more). Everything goes through the gateway `supabase-envoy`. The worker sits on the Docker network `supabase_default` and reaches Supabase at `http://supabase-envoy:8000`.

1. **Apply the database changes.** First the tables of the customer management (schema `crm`); they belong to the customer management program, not to this repository. Then the files in `supabase/migrations/` in order, from `001_schema.sql` to `034_kunden_aus_kundenverwaltung.sql`. Some numbers do not exist (008, 026 to 029). How to do it is in [SERVER.md](SERVER.md) section 8.
2. **Check the storage buckets.** In Supabase Studio, on the left **Storage**. You see `raw`, `reports`, `documents` and `exports`, all marked private. If one is missing, `003_security.sql` did not run through.
3. **Make yourself an administrator.** Many functions (starting an audit, for example) may only be called by administrators. Add your user account in Supabase (**Authentication** → **Users**) like this, with your e-mail:

   ```sql
   insert into public.app_admins (user_id)
   select id from auth.users where lower(email) = 'you@example.com'
   on conflict do nothing;
   ```
4. **The role `radar_worker`.** `031_worker_role.sql` creates the database role `radar_worker`. It may only use the tables and functions the worker needs. The worker signs in with the public key (anon) and a signed token of this role:
   - `SUPABASE_SERVICE_KEY` is the public key (`ANON_KEY`) from the settings file of the self-hosted Supabase.
   - `SUPABASE_ROLE_TOKEN` is a token (JWT, JSON Web Token) with `"role": "radar_worker"`, signed with the `JWT_SECRET` from the same settings file.

   On the RepoCity server `/opt/betrieb/radar_zugang.py` creates both and writes them into the `.env` ([SERVER.md](SERVER.md) section 2). If `SUPABASE_ROLE_TOKEN` is empty, the key alone decides the rights; that is not intended.
5. **The address.** `SUPABASE_URL=http://supabase-envoy:8000`. It only works on the Docker network `supabase_default`, that is inside the worker container.

## 2. Google Cloud: PageSpeed and Places

1. **Create a project.** Open https://console.cloud.google.com, the project picker at the top → **New project**, name `radarauditor`, **Create**. Then select this project at the top.
2. **Add a billing account.** The Places interface requires one, even if you stay within the monthly free quota. On the left **Billing** → **Link a billing account** and follow the steps.
3. **Enable the two interfaces.** **APIs & Services** → **Library**. Search for `PageSpeed Insights API`, open it, **Enable**. Go back, search for `Places API (New)`, open it, **Enable**. Careful: not the old "Places API" without "(New)".
4. **Create the key and restrict it.** **APIs & Services** → **Credentials** → **Create credentials** → **API key**. Copy the key, then click it (**Edit API key**), under **API restrictions** choose **Restrict key**, tick **PageSpeed Insights API** and **Places API (New)**, **Save**. It goes into the `.env` as `GOOGLE_API_KEY`. Without it the worker does not start.

## 3. Google access for audits with customer access

An audit with access reads calls, direction requests and website clicks from the business profile, search queries with clicks from Search Console, visits and enquiries from Google Analytics and the owner's replies to reviews. It reads them with **your** Google account, which every customer adds as a manager of the profile and as a user of Search Console and Analytics (instructions for the customer at the end of the [operating manual](BETRIEBSANLEITUNG.md)). You give RadarAuditor permission once; after that the worker renews the access by itself.

1. **Enable the six interfaces.** In the Google Cloud project from section 2: **APIs & Services** → **Library**, search one after the other and **Enable**: `Google Search Console API`, `Google Analytics Data API`, `Business Profile Performance API`, `My Business Account Management API`, `My Business Business Information API`, `Google My Business API`.
2. **Apply for access to the business profile interfaces.** Google only opens them after a short application: open https://developers.google.com/my-business/content/prereqs, follow **Request access to the API** and enter the project number (project overview, **Project info**). Approval takes a few days. Until then the profile figures and the owner's replies show "not measurable" and the audit carries a warning; Search Console and Analytics already work.
3. **Set up the consent screen.** **APIs & Services** → **OAuth consent screen** (newer interface: **Google Auth Platform**). **Get started**: app name `RadarAuditor`, your e-mail as support address, under **Audience** **External**, contact e-mail, agree, **Create**. Under **Audience** add your own Google address as a **Test user**. Under **Data access** → **Add or remove scopes** tick `.../auth/business.manage`, `.../auth/webmasters.readonly` and `.../auth/analytics.readonly`, **Update**, **Save**.
4. **Create the desktop client.** **APIs & Services** → **Credentials** → **Create credentials** → **OAuth client ID**, **Application type** **Desktop app**, name `RadarAuditor`, **Create**. Put **Client ID** and **Client secret** into the `.env` as `GOOGLE_OAUTH_CLIENT_ID` and `GOOGLE_OAUTH_CLIENT_SECRET` and restart the worker.
5. **Grant permission once.** On the server in `/opt/radarauditor`:

   ```
   docker compose -f docker-compose.yml -f docker-compose.server.yml exec -it worker radarauditor google auth --manual
   ```

   The command shows a long address. Open it in your browser, sign in with the Google account the customers add, confirm the warning "Google hasn't verified this app" with **Continue** and allow all three accesses. The browser then shows an error page; copy its full address into the terminal. The terminal reports `stored Google authorisation for 3 scopes`. The refresh token is stored in the database (table `settings`, key `google_oauth`).
6. **Keep the access alive.** While the consent screen is in status **Testing**, Google ends the permission after seven days. Under **Audience** click **Publish app** (status **In production**); Google checks nothing for your own account, the warning from step 5 stays. If an audit reports "Google authorisation was revoked or expired", repeat step 5.

## 4. DataForSEO

DataForSEO supplies search results, Google Maps, the answers of ChatGPT and Gemini, the Google AI mode and ads data. Every request costs money.

1. Create an account at https://app.dataforseo.com and top up credit.
2. Under **API Access** you find the login and the password for the interface (not the account password). They go into the `.env` as `DATAFORSEO_LOGIN` and `DATAFORSEO_PASSWORD`.
3. Leave `DATAFORSEO_EUR_PER_USD=1`; it counts every dollar as a euro against the monthly cap and so errs on the safe side.

The measuring services are switched on and capped in the customer management (monthly limit of the measuring services, entry `sources` in the table `settings`).

## 5. Apify

Apify takes over Google searches of the audits and reads a customer's social media profiles (Instagram, Facebook, LinkedIn, X).

1. Create an account at https://console.apify.com.
2. Under **Settings** → **API & Integrations** copy the personal API token. It goes into the `.env` as `APIFY_TOKEN`.
3. Leave `APIFY_EUR_PER_USD=1`. An empty `APIFY_TOKEN` means: no Apify route.

## 6. OpenAI (fallback route)

ChatGPT is asked through DataForSEO first, then on chatgpt.com in the server browser. If neither gives an answer, the worker asks through the OpenAI interface. This fallback is optional and costs money per request.

1. On https://platform.openai.com/api-keys click **Create new secret key** and copy the key.
2. It goes into the `.env` as `OPENAI_API_KEY`. Leave `OPENAI_MODEL` at the default. Empty means: no fallback.

## 7. Anthropic Console (Claude Code)

Claude Code runs in the worker container and logs in with a key from the Anthropic Console. Costs are drawn from the Console credit.

1. Sign in at https://console.anthropic.com and top up credit under **Billing**.
2. Under **API Keys** → **Create Key** create a key for the server and copy it.
3. The key goes into the `.env` as `ANTHROPIC_API_KEY`. On the RepoCity server it is kept in the Supabase vault under the name `anthropic_api_key`, and `/opt/betrieb/radar_zugang.py` writes it from there into the `.env`. To store it in the vault, in the SQL Editor of Supabase Studio:

   ```sql
   select vault.create_secret('<key>', 'anthropic_api_key');
   ```
4. Leave `ANTHROPIC_EUR_PER_USD=1`. To check that Claude Code is logged in: [SERVER.md](SERVER.md) section 6.

## 8. ntfy (optional)

The worker can send a notice to the phone when an audit starts, finishes (with verdict and points) or fails (with the reason). The notice contains text only.

1. Install the ntfy app on the phone.
2. In the `.env` set `NTFY_TOPIC` to a long, random channel name and subscribe to the same channel in the app. `NTFY_SERVER` stays `https://ntfy.sh`, or the address of your own ntfy server; for your own server with access protection its token goes into `NTFY_TOKEN`.
3. An empty `NTFY_TOPIC` switches the notices off.

## 9. Your company details for quotes and contracts

The letterhead of quotes, service descriptions, contracts and service records shows your company details. They are kept in the table `settings` under the key `supplier`. In the SQL Editor of Supabase Studio paste the following, replace the placeholders and click **Run**:

```sql
insert into settings (key, value) values ('supplier', '{
  "name": "Your company name",
  "owner": "First Last",
  "street": "Street 1",
  "postal_code": "48143",
  "city": "Münster",
  "email": "info@your-domain.de",
  "phone": "0251 000000",
  "tax_number": "336/0000/0000",
  "vat_id": null,
  "iban": "DE00 0000 0000 0000 0000 00",
  "bic": "XXXXDEXXXXX",
  "bank_name": "Name of your bank",
  "small_business": false,
  "payment_terms_days": 14
}'::jsonb)
on conflict (key) do update set value = excluded.value;
```

| Field | Required | Meaning |
|---|---|---|
| `name`, `street`, `postal_code`, `city`, `email` | yes | as it appears at the top of every document |
| `iban`, `bic`, `bank_name` | yes | your bank details |
| `tax_number` or `vat_id` | one of the two | tax number from the tax office or VAT identification number |
| `owner`, `phone` | no | owner and phone |
| `small_business` | no, default `false` | `true` if you are a small business under section 19 of the German VAT Act; then without VAT |
| `payment_terms_days` | no, default 14 | payment term stated in the contract, in days |

Questions: kontakt@repocity.io
