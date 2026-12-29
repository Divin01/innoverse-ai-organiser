"""Connection to Firestore, which stores workspaces and past chats.

On Vercel, the service signs in with a short-lived identity token, so no key is stored. Local
development uses Application Default Credentials or the emulator. Without a configured database,
the app keeps its data in the browser.
"""

import logging
import os

from google.auth import identity_pool
from google.auth.exceptions import GoogleAuthError
from google.cloud import firestore

log = logging.getLogger(__name__)


class VercelIdentity(identity_pool.SubjectTokenSupplier):
    token = ""

    def get_subject_token(self, context, request):
        if not self.token:
            raise GoogleAuthError("Workload identity unavailable")
        return self.token


class Firebase:
    """Holds the database client. `store` is None if no database is configured."""

    def __init__(self):
        self.identity: VercelIdentity | None = None
        self.store: firestore.AsyncClient | None = None
        if any(
            os.getenv(name)
            for name in (
                "FIRESTORE_PROJECT_ID",
                "GOOGLE_APPLICATION_CREDENTIALS",
                "FIRESTORE_EMULATOR_HOST",
            )
        ):
            try:
                self.store = self.open()
            except (GoogleAuthError, OSError, ValueError) as exc:
                log.warning("Firestore is unavailable (%s).", type(exc).__name__)

    def open(self) -> firestore.AsyncClient:
        credentials = None
        if provider := os.getenv("MIRA_WIF_PROVIDER"):
            self.identity = VercelIdentity()
            credentials = identity_pool.Credentials(
                audience="//iam.googleapis.com/" + provider,
                subject_token_type="urn:ietf:params:oauth:token-type:jwt",
                subject_token_supplier=self.identity,
                scopes=["https://www.googleapis.com/auth/datastore"],
            )
        project = os.getenv("FIRESTORE_PROJECT_ID", "mira-c5664")
        return firestore.AsyncClient(project=project, credentials=credentials)

    def close(self):
        if self.store:
            self.store.close()
