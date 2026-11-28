# Tara Flight V2 (web-v2)
Personal dashboard: no Telegram, no LLM. main is preserved.

## Deploy
1. Streamlit Community Cloud: select this repository, branch web-v2, app.py, Python 3.12. Set app to Private before sharing; one private app per workspace. If occupied, run locally or explicitly approve an alternative. Password gate protects all pages but public hosting is not equivalent to a private app.
2. Generate a random owner access code and SHA256 locally: python -c "import secrets,hashlib; s=secrets.token_urlsafe(32); print('Access code:',s); print('SHA256:',hashlib.sha256(s.encode()).hexdigest())". Save code in password manager; only hash goes into Secrets.
3. In Advanced settings / Secrets set SERPAPI_KEY and OWNER_PASSWORD_SHA256 (see .streamlit/secrets.example.toml). Search works without database.
4. Optional private database: create Supabase Free project, run supabase/tara.sql in SQL Editor, add SUPABASE_URL and SUPABASE_KEY (server secret or legacy service_role, never anon). No billing upgrades. Never commit secrets. Free projects may pause.
5. Monitor: set GitHub Actions repository secrets SERPAPI_KEY, SUPABASE_URL, SUPABASE_KEY. The new monitor workflow is on web-v2. GitHub schedule/manual dispatch requires workflow on default branch. To enable, explicitly choose Settings > Branches/default branch > web-v2 (main contents unchanged), or use a separate scheduler repository. Do not enable old Telegram monitor. Run once and verify price rows; schedule is 09:17 Vietnam daily, can be delayed. At most 4 active valid routes per invocation; errors are recorded, not treated as prices. No notifications outside web.
6. Local: from project root pip install -r requirements.txt; copy .streamlit/secrets.example.toml to .streamlit/secrets.toml; edit locally; python -m streamlit run app.py --server.address 127.0.0.1.
7. Tests: python -m unittest discover -s tests -v. Test actual one-way, round-trip (select outbound then fetch return), shopping, filters (no extra API call), access denial, watches and history separately.
8. Quota: Account API checked before each search, only zero-price plan and remaining monthly credits accepted. No purchases or upgrades. SerpAPI caching can reduce consumption; concurrent clients can race, provider quota is final. Keep free plan/no payment. No automatic notification outside dashboard. Data is only a reference, not booking inventory.
