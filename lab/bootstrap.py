"""Create the empty demo project from inside the disposable Flagsmith container."""

import json
import os
from secrets import token_urlsafe
from urllib.parse import urlsplit

from django.contrib.auth import get_user_model
from django.db import transaction

from api_keys.models import MasterAPIKey
from environments.models import Environment
from organisations.models import Organisation, OrganisationRole
from projects.models import Project


ORIGIN = "http://127.0.0.1:38080"
LAB_NAME = "Segment Change Review Lab"
OPERATOR_EMAIL = "segment-review@example.invalid"


def bootstrap():
    database = urlsplit(os.environ.get("DATABASE_URL", ""))
    if (
        os.environ.get("FLAGSMITH_DOMAIN") != "127.0.0.1:38080"
        or database.hostname != "127.0.0.1"
        or database.path != "/flagsmith"
    ):
        raise RuntimeError("Run this only in the shipped disposable Flagsmith lab.")

    with transaction.atomic():
        organisation, _ = Organisation.objects.get_or_create(name=LAB_NAME)
        project, _ = Project.objects.get_or_create(name=LAB_NAME, organisation=organisation)
        unexpected = project.environments.exclude(name__in=["lab-staging", "lab-protected"])
        if unexpected.exists():
            raise RuntimeError("The project contains environments outside the demo.")
        environments = []
        for name in ("lab-staging", "lab-protected"):
            environment, _ = Environment.objects.get_or_create(
                project=project, name=name, defaults={"use_v2_feature_versioning": True}
            )
            environments.append({"id": environment.id, "alias": name, "key": environment.api_key})

        password = token_urlsafe(24)
        users = get_user_model().objects
        operator = users.filter(email=OPERATOR_EMAIL).first()
        if operator is None:
            operator = users.create_superuser(email=OPERATOR_EMAIL, password=password)
        else:
            operator.set_password(password)
            operator.save(update_fields=["password"])
        operator.organisations.add(organisation, through_defaults={"role": OrganisationRole.ADMIN})

        # Keep the generated lab key within the ignored local state file.
        _, key = MasterAPIKey.objects.create_key(name="Segment review lab operator", organisation=organisation)
        return {
            "api_origin": ORIGIN,
            "project_id": project.id,
            "environments": environments,
            "management_key": key,
            "operator_email": OPERATOR_EMAIL,
            "operator_password": password,
        }


print("LAB_BOOTSTRAP_JSON=" + json.dumps(bootstrap()))
