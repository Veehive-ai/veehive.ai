# billing-admin functions

Backend for veehive.ai/admin/billing. One source, two Cloud Functions in `unified-chess-449404-n1` (us-central1):

- `billing-admin-snapshot` (entry `snapshot`, private): Cloud Scheduler `billing-admin-snapshot-8am` calls it daily.
  It reads GCP billing from BigQuery, adds Veracis's Azure cost, and writes `snapshot.json` to the bucket.
- `billing-admin-api` (entry `api`, public): the page posts the team password and gets `snapshot.json` back.

Both run as `billing-bot-reader@unified-chess-449404-n1.iam.gserviceaccount.com`.

## Azure (Veracis, Certavixx tenant)

`azure.py` signs in with no stored secret. The function's Google identity token is exchanged for
the managed identity `id-veehive-billing-reader` (resource group `veracis`, subscription
`142b910f-79fc-4d45-a912-f00717fc40a6`) through a federated credential (issuer `https://accounts.google.com`,
subject = the service account's unique id `106404882739209485537`). That identity holds only
Cost Management Reader on the subscription. If Azure fails, the snapshot keeps the previous day's Azure rows.

## Deploy

```bash
gcloud functions deploy billing-admin-snapshot --project unified-chess-449404-n1 --region us-central1 --gen2 \
  --runtime python312 --entry-point snapshot --source . --trigger-http --no-allow-unauthenticated \
  --service-account billing-bot-reader@unified-chess-449404-n1.iam.gserviceaccount.com --memory 512Mi --timeout 300 \
  --set-env-vars BUCKET=unified-chess-449404-n1-billing-admin
```

`billing-admin-api` deploys the same way with `--entry-point api --allow-unauthenticated`,
plus `--set-secrets ADMIN_PASSWORD=billing-admin-password:latest`.
