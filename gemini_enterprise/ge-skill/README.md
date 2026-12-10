# Tier 1: BigQuery Connector + GE Skill (Cloud Console Setup)

Query **Places Insights**, **Roads Management Insights**, **Street View Insights** metadata, **Weather Insights\***, **WeatherNext\***, and **Earth AI\*** directly inside the main **Gemini Enterprise web app** by connecting BigQuery in Cloud Console and uploading one grounding `SKILL.md` (no custom backend service to deploy).

*\*Places Insights, Roads Management Insights, and Street View Insights (Cropped & Full-Frame) are GA; 360° Pano is Preview; Street View LiDAR add-on, Weather Insights, WeatherNext, and Earth AI are Preview / Experimental.*

---

## Step 1: Connect BigQuery in Google Cloud Console

1. Subscribe to your target Geospatial Analytics datasets in **BigQuery -> Analytics Hub** (or Sharing) and make sure end users have `roles/bigquery.jobUser` (billing project) and `roles/bigquery.dataViewer` (dataset project).
2. In **Google Cloud Console**, open **Gemini Enterprise -> Data Stores -> Create Data Store**.
3. Select **BigQuery**, choose **Federated Query** (recommended so queries run in-place under each user's BigQuery IAM permissions without copying data), enter your billing project, and create the data store. *(Preview feature; project allowlist may apply.)*
4. Open **Gemini Enterprise -> Apps -> \<Your App\> -> Connected data sources -> Add existing data stores**, select the BigQuery data store, and click **Connect**.

---

## Step 2: Upload the Grounding Skill inside Gemini Enterprise

1. Download [`geospatial-insights-bigquery/SKILL.md`](geospatial-insights-bigquery/SKILL.md).
2. Open your **Gemini Enterprise** web app (`https://business.gemini.google/home/cid/{CID}`).
3. Open the navigation menu -> **Skills -> Add -> Upload** and upload `SKILL.md`.
   *(Optional: If you want a dedicated named tile in the agent gallery, attach the uploaded Skill and BigQuery Data Store inside **Agent Designer**.)*

---

## Step 3: Query in the Gemini Enterprise Web App

In the main Gemini Enterprise prompt bar, click **Manage your data**, authorize BigQuery OAuth if prompted, and toggle the BigQuery connector **ON**.

Sample prompts:
- **Places Insights:** `"Show top 5 restaurant categories within 2 km of downtown Austin using Places Insights."`
- **Roads Management Insights:** `"Which monitored corridors show the highest average traffic delay over the past 24 hours?"`
- **Street View Insights:** `"Summarize Street View observation coverage and traffic sign counts near downtown Austin without returning gs:// links."`

> **Need actual Street View images or interactive Google Maps / charts?** Move to [`../starter-agent/`](../starter-agent/) (1 private Cloud Run deploy, zero OAuth setup).
