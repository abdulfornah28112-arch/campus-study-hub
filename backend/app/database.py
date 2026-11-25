from functools import lru_cache
import logging

from supabase import Client, create_client

from app.config import get_settings

logger = logging.getLogger(__name__)


@lru_cache
def get_supabase_admin() -> Client:
    settings = get_settings()
    try:
        url, _, service_key = settings.require_supabase_admin()
    except RuntimeError as error:
        logger.error(
            "Supabase configuration is incomplete (url_present=%s, anon_key_present=%s, service_role_key_present=%s).",
            bool(settings.supabase_url),
            bool(settings.supabase_anon_key),
            bool(settings.supabase_service_role_key),
        )
        from fastapi import HTTPException

        raise HTTPException(status_code=503, detail=str(error)) from error
    try:
        return create_client(url, service_key)
    except Exception as error:
        # Do not include URLs or keys in logs; Render logs should still identify initialization failures.
        logger.exception("Supabase administrator client initialization failed.")
        from fastapi import HTTPException

        raise HTTPException(status_code=503, detail="Could not initialize the Supabase database client.") from error
