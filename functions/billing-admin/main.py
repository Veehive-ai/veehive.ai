import datetime
import gzip
import hmac
import json
import os
import re
import time

import functions_framework
from google.cloud import bigquery, storage

import azure

JOB_PROJECT = "unified-chess-449404-n1"
START = "2026-01-01"
# old table is frozen at 2026-08-11 and lives in us-central1; the current one is in US
OLD = ("unified-chess-449404-n1.billingdata.gcp_billing_export_resource_v1_0145D3_B89C7B_F40EBA", "us-central1")
NEW = ("snapapro-vp.billing_export.gcp_billing_export_resource_v1_0145D3_B89C7B_F40EBA", "US")
ALLOWED_ORIGINS = {"https://veehive.ai", "https://www.veehive.ai"}
# Firebase preview channels of the same site, so a page change can be checked before it goes live.
# They still need the team password; this only lets the browser make the call.
PREVIEW_ORIGIN = re.compile(r"https://veehivewebsite--[a-z0-9-]+\.web\.app")
SNAPSHOT = os.environ.get("SNAPSHOT_BLOB", "snapshot.json")  # a test deploy writes elsewhere

# One row per Dubai day x project x service, gross cost and credits (credits are negative).
# CRM-QC takes its staging slice of snapapro-vp: same rule as the Teams cards (CRM_IN_SNAPAPRO).
QUERY = """
SELECT
  FORMAT_DATE('%Y-%m-%d', DATE(usage_start_time, 'Asia/Dubai')) AS d,
  CASE
    WHEN project.id LIKE 'crm-qc%' THEN 'crm-qc'
    WHEN project.id = 'snapapro-vp' AND (
         resource.name IN ('crm-qc-staging', 'crm-qc-app')
      OR resource.name LIKE 'devapp-%'
      OR service.description IN ('Firebase App Hosting', 'Gemini API', 'Networking')
      OR EXISTS (SELECT 1 FROM UNNEST(labels) l WHERE
             (l.key = 'goog-managed-by' AND l.value = 'firebase-app-hosting')
          OR (l.key = 'firebase-managed' AND l.value = 'apphosting')
          OR l.key = 'crm-stage-db')) THEN 'crm-qc'
    WHEN project.id = 'snapapro-vp' THEN 'snapapro'
    WHEN project.id = 'mpliphi' THEN 'mpliphi'
    WHEN project.id = 'veehive-link' THEN 'hivelink'
    WHEN project.id = 'mind-platform-494514' THEN 'hivemind'
    WHEN project.id = 'agen-platform-prod' THEN 'agen'
    WHEN project.id = 'jetaviation-aerodocs' THEN 'aerodocs'
    WHEN project.id = 'veracis-500908' THEN 'veracis'
  END AS p,
  service.description AS s,
  ROUND(SUM(cost), 4) AS g,
  ROUND(SUM(IFNULL((SELECT SUM(c.amount) FROM UNNEST(credits) c), 0)), 4) AS c
FROM `{table}`
WHERE usage_start_time >= TIMESTAMP(@start, 'Asia/Dubai')
  AND project.id IN ('crm-qc', 'crm-qc-staging-489707', 'snapapro-vp', 'mpliphi', 'veehive-link',
                     'mind-platform-494514', 'agen-platform-prod', 'jetaviation-aerodocs', 'veracis-500908')
GROUP BY d, p, s
HAVING g != 0 OR c != 0
"""

_bq = None
_gcs = None
_snap = {"at": 0.0, "raw": b"", "gz": b""}
SNAP_TTL = 300  # seconds; the file changes once a day at 08:00, so a 5-minute copy is at most 5 minutes stale


def _snapshot_bytes():
    """snapshot.json, raw and gzipped, read from the bucket at most once per SNAP_TTL per instance."""
    if time.time() - _snap["at"] > SNAP_TTL:
        raw = _bucket().blob(SNAPSHOT).download_as_bytes()
        _snap.update(at=time.time(), raw=raw, gz=gzip.compress(raw, 6))
    return _snap["raw"], _snap["gz"]


def _bucket():
    global _gcs
    _gcs = _gcs or storage.Client()
    return _gcs.bucket(os.environ["BUCKET"])


def read_table(table, location):
    global _bq
    _bq = _bq or bigquery.Client(project=JOB_PROJECT)
    cfg = bigquery.QueryJobConfig(
        maximum_bytes_billed=3_000_000_000,
        query_parameters=[bigquery.ScalarQueryParameter("start", "STRING", START)])
    job = _bq.query(QUERY.format(table=table), job_config=cfg, location=location)
    return [[r["d"], r["p"], r["s"], float(r["g"]), float(r["c"])] for r in job.result()]


def azure_or_last(bucket):
    """Veracis's Azure rows. If Azure is down, keep yesterday's Azure rows rather than dropping them."""
    try:
        rows = azure.veracis_rows()
        print(f"azure rows={len(rows)}")
        return rows
    except Exception as e:  # noqa: BLE001 - Azure failing must not stop the GCP snapshot
        status = getattr(getattr(e, "response", None), "status_code", None)
        print(f"Azure unavailable: {type(e).__name__} status={status}; keeping the last snapshot's Azure rows")
        blob = bucket.blob(SNAPSHOT)
        if not blob.exists():
            return []
        last = json.loads(blob.download_as_text())
        return [[d, p, last["services"][s], g, c] for d, p, s, g, c in last["rows"]
                if last["services"][s].startswith(azure.PREFIX)]


def build(old_rows, new_rows):
    """Merge both tables into the page's shape: services listed once, rows point at them."""
    rows = old_rows + new_rows  # 2026-08-11 is split across both tables; the page sums, so no double count
    services = sorted({r[2] for r in rows})
    si = {s: i for i, s in enumerate(services)}
    return {
        "generated": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "services": services,
        "rows": [[d, p, si[s], g, c] for d, p, s, g, c in rows],
    }


@functions_framework.http
def snapshot(request):
    """Scheduler only (private). Reads BigQuery, writes snapshot.json."""
    bucket = _bucket()
    old_blob = bucket.blob("old-table.json")
    if old_blob.exists():
        old_rows = json.loads(old_blob.download_as_text())
    else:
        old_rows = read_table(*OLD)
        old_blob.upload_from_string(json.dumps(old_rows), content_type="application/json")
    data = build(old_rows, read_table(*NEW) + azure_or_last(bucket))
    bucket.blob(SNAPSHOT).upload_from_string(
        json.dumps(data, separators=(",", ":")), content_type="application/json")
    msg = f"rows={len(data['rows'])} services={len(data['services'])} generated={data['generated']}"
    print(msg)
    return msg, 200


@functions_framework.http
def api(request):
    """Public. veehive.ai posts the team password; a right one gets snapshot.json."""
    origin = request.headers.get("Origin", "")
    headers = {"Vary": "Origin"}
    if origin in ALLOWED_ORIGINS or PREVIEW_ORIGIN.fullmatch(origin):
        headers.update({"Access-Control-Allow-Origin": origin,
                        "Access-Control-Allow-Methods": "POST, OPTIONS",
                        "Access-Control-Allow-Headers": "Content-Type",
                        "Access-Control-Max-Age": "3600"})
    if request.method == "OPTIONS":
        return "", 204, headers
    if request.method != "POST":
        return "", 405, headers
    pw = (request.get_json(silent=True) or {}).get("password", "")
    if not isinstance(pw, str) or not hmac.compare_digest(pw.encode(), os.environ["ADMIN_PASSWORD"].encode()):
        time.sleep(1)  # ponytail: slows guessing per request; add a lockout if the page is ever attacked
        return "", 401, headers
    raw, gz = _snapshot_bytes()
    headers.update({"Content-Type": "application/json", "Cache-Control": "no-store"})
    body = raw
    if "gzip" in request.headers.get("Accept-Encoding", ""):  # 463 KB of JSON -> ~76 KB; Cloud Run does not compress for us
        body = gz
        headers["Content-Encoding"] = "gzip"
    return body, 200, headers


def _selfcheck():
    d = build([["2026-08-11", "mpliphi", "Cloud SQL", 1.0, -0.5]],
              [["2026-08-11", "mpliphi", "Cloud SQL", 2.0, 0.0], ["2026-08-12", "agen", "Vertex AI", 3.0, 0.0]])
    assert d["services"] == ["Cloud SQL", "Vertex AI"]
    assert d["rows"][0][:3] == ["2026-08-11", "mpliphi", 0] and d["rows"][2][2] == 1
    assert sum(r[3] for r in d["rows"] if r[0] == "2026-08-11") == 3.0  # split day keeps both halves
    print("build ok")


if __name__ == "__main__":
    _selfcheck()
