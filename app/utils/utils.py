# App context
from flask import current_app

# Timezone control
from pytz import timezone

# Logging
from core import get_logger

# secretmanager: Library to retrieve secret variables within GCP.
# bigquery: Library that allows access to GCP BigQuery.
from google.cloud import secretmanager, bigquery

from os import getenv

# Mexico City timezone
CDMX_TZ = timezone('America/Mexico_City')
"""
Constant representing the Mexico City (CDMX) timezone using `pytz` timezone format.

Usage:
------
Used to standardize timestamps in processes related to logs and records.

Example:
--------
fecha_hora = datetime.now().astimezone(CDMX_TZ)
"""

# Logger for this module
logger = get_logger(__name__)

# Initialize BigQuery client
BQ_CLIENT = bigquery.Client()
"""
BQ_CLIENT is an instance of `google.cloud.bigquery.Client` used to interact with Google BigQuery.

This client allows executing queries, inserting data, managing datasets, and performing other
operations within a Google Cloud BigQuery project.

Usage Example:
```
    query_job = BQ_CLIENT.query("SELECT * FROM dataset.table")
    results = query_job.result()  # Fetch query results
```
"""

# Initialize the Secrets client
SECRET_CLIENT = secretmanager.SecretManagerServiceClient()
"""
Google Cloud Secret Manager client.

Description:
------------
This client is used to access Google Cloud Secret Manager, allowing retrieval of secrets
such as passwords, tokens, and other credentials that need to be securely stored.
"""

def get_secret(secret_name: str, project_id: str | None = None, version: str = "latest") -> str:
    """
    Retrieves the value of a secret stored in Google Cloud Secret Manager.

    Args:
        secret_name (str): Name of the secret in Google Cloud Secret Manager.
        project_id (str | None): GCP Project ID. If None, tries to get from environment.
        version (str): Version of the secret to retrieve. Defaults to "latest".

    Returns:
        str: Value of the requested secret.

    Raises:
        Exception: If project_id is not provided and cannot be determined from environment.
    """
    if project_id is None:
        project_id = getenv("GOOGLE_CLOUD_PROJECT")

    if not project_id:
        raise Exception("GOOGLE_CLOUD_PROJECT not set. Cannot access Secret Manager.")

    name = f"projects/{project_id}/secrets/{secret_name}/versions/{version}"
    try:
        logger.debug(f"Retrieving secret: {secret_name} from project: {project_id}")
        response = SECRET_CLIENT.access_secret_version(name=name)
        logger.debug(f"Successfully retrieved secret: {secret_name}")
        return response.payload.data.decode('UTF-8')
    except Exception as e:
        logger.error(f"Error retrieving secret '{secret_name}' from GCP: {e}")
        raise

def format_payload_data(payload_data):
        formatted = {}

        if not payload_data:
            return formatted

        for item in payload_data:
            key = item.get('key')
            values = item.get('value', [{}])[0]  # Take the first element in the array

            # Getting the value that is not None
            value = (
                values.get('string_value')
                or values.get('int_value')
                or values.get('float_value')
                or values.get('double_value')
            )

            formatted[key] = value

        return formatted
