"""Veracis's Azure cost (Certavixx tenant), read with the function's own Google identity.

The function's service account signs in to a user-assigned managed identity
(id-veehive-billing-reader in resource group veracis) through a federated credential:
no secret is stored. That identity has only Cost Management Reader on the subscription.
"""
import datetime
import time

import requests

TENANT = "e79d0fad-4c67-4879-a113-f4c658778184"        # Certavixx
CLIENT = "7d1b0fa3-0771-4ec7-a7d1-a24401ff1a03"        # id-veehive-billing-reader
SUBSCRIPTION = "142b910f-79fc-4d45-a912-f00717fc40a6"  # Veracis, UAE North
START = "2026-11-01"                                   # the subscription's first resources were 13 Nov
PREFIX = "Azure · "                                    # how Azure services are named on the page


def _google_id_token(audience):
    r = requests.get(
        "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/identity",
        params={"audience": audience, "format": "full"},
        headers={"Metadata-Flavor": "Google"}, timeout=10)
    r.raise_for_status()
    return r.text


def _token():
    r = requests.post(
        f"https://login.microsoftonline.com/{TENANT}/oauth2/v2.0/token",
        data={"grant_type": "client_credentials", "client_id": CLIENT,
              "scope": "https://management.azure.com/.default",
              "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
              "client_assertion": _google_id_token("api://AzureADTokenExchange")},
        timeout=30)
    r.raise_for_status()
    return r.json()["access_token"]


def _query(token, body):
    """One Cost Management query, following nextLink. It throttles hard, so wait as asked."""
    url = (f"https://management.azure.com/subscriptions/{SUBSCRIPTION}"
           f"/providers/Microsoft.CostManagement/query?api-version=2023-11-01")
    cols, rows = None, []
    while url:
        for attempt in range(3):
            r = requests.post(url, headers={"Authorization": f"Bearer {token}"}, json=body, timeout=60)
            if r.status_code != 429 or attempt == 2:
                break
            wait = next((v for h, v in r.headers.items() if h.lower().endswith("retry-after")), "20")
            print(f"Azure 429, waiting {wait}s")
            time.sleep(min(int(float(wait)), 40))
        r.raise_for_status()
        props = r.json()["properties"]
        cols = [c["name"] for c in props["columns"]]
        rows += props["rows"]
        url = props.get("nextLink")
    return cols, rows


def to_rows(cols, rows):
    """Azure's rows -> the page's [day, project, service, gross, credits]."""
    out = []
    for row in rows:
        d = dict(zip(cols, row))
        if d.get("Currency", "USD") != "USD":   # the page is all US$; never mix currencies silently
            raise ValueError(f"Azure cost in {d['Currency']}, expected USD")
        day = str(d["UsageDate"])
        cost = round(float(d["Cost"]), 4)
        if cost:
            out.append([f"{day[:4]}-{day[4:6]}-{day[6:]}", "veracis", PREFIX + d["ServiceName"].removeprefix("Azure "), cost, 0.0])
    return out


def veracis_rows(today=None):
    """Every Azure day x service since START. Days are UTC (GCP's are Dubai); a 4-hour shift, fine for a daily view."""
    today = today or datetime.date.today()
    body = {"type": "ActualCost", "timeframe": "Custom",
            "timePeriod": {"from": f"{START}T00:00:00Z", "to": f"{today.isoformat()}T23:59:59Z"},
            "dataset": {"granularity": "Daily",
                        "aggregation": {"c": {"name": "Cost", "function": "Sum"}},
                        "grouping": [{"type": "Dimension", "name": "ServiceName"}]}}
    return to_rows(*_query(_token(), body))
