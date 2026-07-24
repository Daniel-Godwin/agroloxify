"""Cloudflare R2 storage client.

R2 speaks the S3 API, so we use boto3 with an R2-specific endpoint. Two things
that differ from AWS S3 and are documented here so you don't spend an afternoon
debugging them:

    1. Endpoint URL is https://<account_id>.r2.cloudflarestorage.com — a per-
       account custom endpoint, not the AWS-style region-based one.
    2. Region parameter must be exactly "auto". Any other value silently
       succeeds on some SDK versions and fails on others; "auto" is the only
       value R2 promises to accept.

Usage:
    r2 = R2Client()
    url = r2.presign_upload(key="media/<uuid>.jpg", content_type="image/jpeg")
    body = r2.download(key)
    r2.delete(key)
"""

from __future__ import annotations

from functools import lru_cache

import boto3
from botocore.client import Config

from app.core.config import settings


@lru_cache(maxsize=1)
def _s3_client():
    """One shared, memoised boto3 client. Rebuilt only if settings change,
    which doesn't happen at runtime."""
    return boto3.client(
        "s3",
        endpoint_url=f"https://{settings.r2_account_id}.r2.cloudflarestorage.com",
        aws_access_key_id=settings.r2_access_key_id,
        aws_secret_access_key=settings.r2_secret_access_key,
        region_name="auto",
        config=Config(
            signature_version="s3v4",
            retries={"max_attempts": 3, "mode": "standard"},
        ),
    )


class R2Client:
    """Object-level operations on the configured R2 bucket."""

    def __init__(self) -> None:
        self.bucket = settings.r2_bucket
        self._client = _s3_client()

    def presign_upload(
        self, *, key: str, content_type: str, ttl_seconds: int = 900
    ) -> str:
        """Return a presigned PUT URL the client can use to upload directly."""
        return self._client.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": self.bucket,
                "Key": key,
                "ContentType": content_type,
            },
            ExpiresIn=ttl_seconds,
            HttpMethod="PUT",
        )

    def presign_download(self, *, key: str, ttl_seconds: int = 900) -> str:
        """Return a presigned GET URL the client can use to fetch the object."""
        return self._client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": key},
            ExpiresIn=ttl_seconds,
            HttpMethod="GET",
        )

    def download(self, key: str) -> bytes:
        """Fetch object bytes. Used server-side for hashing and EXIF extraction."""
        response = self._client.get_object(Bucket=self.bucket, Key=key)
        return response["Body"].read()

    def head(self, key: str) -> dict:
        """Return object metadata without downloading the body.

        Used to verify the client actually uploaded before we spend money and
        time downloading a nonexistent object.
        """
        return self._client.head_object(Bucket=self.bucket, Key=key)

    def delete(self, key: str) -> None:
        self._client.delete_object(Bucket=self.bucket, Key=key)
