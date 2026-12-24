#!/usr/bin/env bash
set -euo pipefail

PROJECT_ID=""
REGION="us-central1"
SERVICE="geospatial-insights-agent"
ENGINE_ID=""
GE_LOCATION="global"
ALLOWED_GCS_PREFIX=""
MODEL="gemini-4-hydrogen"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project) PROJECT_ID="$2"; shift 2 ;;
    --region) REGION="$2"; shift 2 ;;
    --service) SERVICE="$2"; shift 2 ;;
    --engine-id) ENGINE_ID="$2"; shift 2 ;;
    --ge-location) GE_LOCATION="$2"; shift 2 ;;
    --allowed-gcs-prefix) ALLOWED_GCS_PREFIX="$2"; shift 2 ;;
    --model) MODEL="$2"; shift 2 ;;
    -h|--help)
      echo "Usage: $0 --project <PROJECT_ID> [--region us-central1] [--service geospatial-insights-agent] [--engine-id <ENGINE_ID>] [--ge-location global|us|eu] [--allowed-gcs-prefix gs://bucket/prefix/] [--model gemini-4-hydrogen]"
      exit 0
      ;;
    *)
      echo "Unknown flag: $1" >&2
      exit 2
      ;;
  esac
done

if [[ -z "${PROJECT_ID}" ]]; then
  echo "Error: --project <PROJECT_ID> is required." >&2
  exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_NUMBER="$(gcloud projects describe "${PROJECT_ID}" --format="value(projectNumber)")"

echo "1/4 Enabling required APIs on ${PROJECT_ID}..."
gcloud services enable \
  run.googleapis.com \
  bigquery.googleapis.com \
  aiplatform.googleapis.com \
  discoveryengine.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  --project="${PROJECT_ID}" \
  --quiet

ENV_VARS="GOOGLE_CLOUD_PROJECT=${PROJECT_ID},BQ_BILLING_PROJECT=${PROJECT_ID},GEMINI_MODEL=${MODEL}"
if [[ -n "${ALLOWED_GCS_PREFIX}" ]]; then
  ENV_VARS="${ENV_VARS},ALLOWED_GCS_PREFIX=${ALLOWED_GCS_PREFIX}"
fi

echo "2/4 Deploying private Cloud Run service ${SERVICE}..."
gcloud run deploy "${SERVICE}" \
  --source="${SCRIPT_DIR}" \
  --region="${REGION}" \
  --project="${PROJECT_ID}" \
  --no-allow-unauthenticated \
  --set-env-vars="${ENV_VARS}" \
  --quiet

SERVICE_URL="$(gcloud run services describe "${SERVICE}" --region="${REGION}" --project="${PROJECT_ID}" --format="value(status.url)")"
gcloud run services update "${SERVICE}" \
  --region="${REGION}" \
  --project="${PROJECT_ID}" \
  --update-env-vars="PUBLIC_BASE_URL=${SERVICE_URL}" \
  --quiet >/dev/null

echo "3/4 Granting Cloud Run invoker exclusively to Discovery Engine service agent..."
gcloud beta services identity create --service=discoveryengine.googleapis.com --project="${PROJECT_ID}" >/dev/null 2>&1 || true
gcloud run services add-iam-policy-binding "${SERVICE}" \
  --region="${REGION}" \
  --project="${PROJECT_ID}" \
  --member="serviceAccount:service-${PROJECT_NUMBER}@gcp-sa-discoveryengine.iam.gserviceaccount.com" \
  --role="roles/run.invoker" \
  --quiet >/dev/null

echo "4/4 Registration details:"
echo "  Agent Card URL: ${SERVICE_URL}/.well-known/agent-card.json"

if [[ -n "${ENGINE_ID}" ]]; then
  if [[ "${GE_LOCATION}" == "us" || "${GE_LOCATION}" == "eu" ]]; then
    BASE_URL="https://${GE_LOCATION}-discoveryengine.googleapis.com"
  else
    BASE_URL="https://discoveryengine.googleapis.com"
  fi
  PAYLOAD="$(
    cd "${SCRIPT_DIR}" && SERVICE_URL="${SERVICE_URL}" python3 - <<'PY'
import json
import os
import core

card = json.dumps(core.build_agent_card_dict(os.environ["SERVICE_URL"]))
print(json.dumps({
    "displayName": "Geospatial Insights Studio",
    "description": "BigQuery Geospatial Analytics + GoogleMap A2UI v0.9 Canvas agent.",
    "a2aAgentDefinition": {"jsonAgentCard": card},
    "sharingConfig": {"scope": "ALL_USERS"},
}))
PY
  )"
  TOKEN="$(gcloud auth application-default print-access-token)"
  curl -fsS -X POST \
    -H "Authorization: Bearer ${TOKEN}" \
    -H "Content-Type: application/json" \
    -H "X-Goog-User-Project: ${PROJECT_ID}" \
    "${BASE_URL}/v1alpha/projects/${PROJECT_ID}/locations/${GE_LOCATION}/collections/default_collection/engines/${ENGINE_ID}/assistants/default_assistant/agents" \
    -d "${PAYLOAD}"
  echo ""
else
  echo "  In Cloud Console -> Gemini Enterprise -> Agents -> Add Agent -> A2A, paste the Agent Card URL above."
fi
