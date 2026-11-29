"""Preview feature access for synthetic trial accounts in the Flagsmith lab."""

from dataclasses import dataclass
from os import environ

from flagsmith import Flagsmith
from flagsmith.exceptions import FlagsmithAPIError, FlagsmithClientError, FlagsmithFeatureDoesNotExistError
from flask import Flask, Response, abort, make_response, render_template, request
from requests import RequestException
from urllib3.util.retry import Retry


LAB_API = "http://127.0.0.1:38080/api/v1/"
TRIAL_REGIONS = {"US": "United States", "CA": "Canada"}
INVOICE_NUMBER = "INV-1042"
INVOICE_TOTAL = "$48.00"

app = Flask(__name__)


@dataclass(frozen=True)
class FlagState:
    enabled: bool | None
    detail: str = ""

    @property
    def status(self) -> str:
        if self.enabled is None:
            return "unavailable"
        return "on" if self.enabled else "off"


def lab_client(key_variable: str) -> Flagsmith | None:
    key = environ.get(key_variable)
    if not key:
        return None
    return Flagsmith(
        environment_key=key,
        api_url=LAB_API,
        request_timeout_seconds=3,
        retries=Retry(total=0),
    )


staging_client = lab_client("BILLING_STAGING_KEY")
protected_client = lab_client("BILLING_PROTECTED_KEY")


def evaluate(client: Flagsmith | None, flag_name: str, region: str) -> FlagState:
    if client is None:
        return FlagState(None, "Start the portal with start.ps1 to load the lab keys.")

    try:
        flags = client.get_identity_flags(
            f"trial-{region.lower()}",
            traits={"plan": "trial", "region": region},
            transient=True,
        )
        return FlagState(flags.is_feature_enabled(flag_name))
    except FlagsmithFeatureDoesNotExistError:
        return FlagState(None, "Check that this flag exists in the seeded lab environment.")
    except (FlagsmithAPIError, FlagsmithClientError, RequestException):
        return FlagState(None, "Check that the Flagsmith lab is running and refresh the page.")


def trial_region() -> str:
    region = request.args.get("region", "US").upper()
    if region not in TRIAL_REGIONS:
        abort(400, description="Choose a United States or Canada trial profile.")
    return region


@app.get("/")
def billing():
    region = trial_region()
    invoice = evaluate(staging_client, "invoice_preview", region)
    export = evaluate(protected_client, "bulk_export_ui", region)
    page = render_template(
        "billing.html",
        regions=TRIAL_REGIONS,
        region=region,
        invoice=invoice,
        export=export,
        invoice_number=INVOICE_NUMBER,
        invoice_total=INVOICE_TOTAL,
    )
    response = make_response(page)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/bulk-export.csv")
def bulk_export():
    region = trial_region()
    export = evaluate(protected_client, "bulk_export_ui", region)
    if export.enabled is None:
        abort(503, description=export.detail)
    if not export.enabled:
        abort(403, description="Bulk export is off for this trial profile.")

    return Response(
        f"invoice,region,total_usd\n{INVOICE_NUMBER},{region},{INVOICE_TOTAL[1:]}\n",
        mimetype="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="sample-billing-export.csv"',
            "Cache-Control": "no-store",
        },
    )


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5001)
