# Tier 2: 1-Command Cloud Run A2A + A2UI v0.9 Starter

Deploy a single private Cloud Run service that connects **Gemini Enterprise** to:
- **BigQuery** Geospatial Analytics datasets (Places Insights, Roads Management Insights, Street View Insights, Weather Insights\*, WeatherNext\*, Earth AI\*) via bounded read-only SQL
- **Street View imagery previews** resized in-memory as `< 150 KiB` inline JPEG data URIs (Zero-URI compliant, zero raw `gs://` exposure)
- **Split-screen interactive visuals** using GA **A2UI v0.9** (`GoogleMap` + `VegaChart` Canvas) with **zero OAuth server setup**

---

## 1. Deploy in 1 Command

```bash
chmod +x deploy.sh
./deploy.sh --project "{PROJECT_ID}" --region us-central1
```

Optional flags:
- `--allowed-gcs-prefix "gs://{YOUR_SUBSCRIBED_BUCKET}/"` to enable Street View image previews from an allowlisted bucket
- `--engine-id "{ENGINE_ID}"` (plus `--ge-location global|us|eu`) to register the agent automatically via Discovery Engine `v1alpha` API
- `--model "gemini-3.5-flash"` if `gemini-4-hydrogen` is not enabled on your project yet

`deploy.sh` deploys Cloud Run with `--no-allow-unauthenticated` and grants `roles/run.invoker` exclusively to `service-{PROJECT_NUMBER}@gcp-sa-discoveryengine.iam.gserviceaccount.com`.

Ensure the Cloud Run runtime service account holds `roles/bigquery.jobUser`, `roles/bigquery.dataViewer`, `roles/aiplatform.user`, and `roles/storage.objectViewer` (if using Street View imagery previews).

---

## 2. Register in Gemini Enterprise

If you omitted `--engine-id` during deploy:
1. Open **Google Cloud Console -> Gemini Enterprise -> Apps -> \<Your App\> -> Agents -> Add Agent -> A2A**.
2. Paste `{SERVICE_URL}/.well-known/agent-card.json` printed by `deploy.sh`.
3. Save and open your **Gemini Enterprise** web app to query the agent directly.

---

## 3. Run Unit Tests Locally

```bash
python3 -B -m unittest discover -s tests -v
```
