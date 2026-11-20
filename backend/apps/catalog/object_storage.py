import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from django.conf import settings


def storage_client():
    return boto3.client(
        "s3",
        endpoint_url=settings.OBJECT_STORAGE_ENDPOINT_URL,
        aws_access_key_id=settings.OBJECT_STORAGE_ACCESS_KEY,
        aws_secret_access_key=settings.OBJECT_STORAGE_SECRET_KEY,
        region_name=settings.OBJECT_STORAGE_REGION,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            connect_timeout=3,
            read_timeout=20,
            retries={"max_attempts": 2, "mode": "standard"},
        ),
    )


def ensure_private_bucket(client):
    try:
        client.head_bucket(Bucket=settings.OBJECT_STORAGE_BUCKET)
    except ClientError as error:
        code = error.response.get("Error", {}).get("Code")
        if code not in {"404", "NoSuchBucket", "NotFound"}:
            raise
        try:
            client.create_bucket(Bucket=settings.OBJECT_STORAGE_BUCKET)
        except ClientError as create_error:
            create_code = create_error.response.get("Error", {}).get("Code")
            if create_code not in {"BucketAlreadyOwnedByYou", "BucketAlreadyExists"}:
                raise


def upload_private_object(*, key, file, content_type):
    client = storage_client()
    ensure_private_bucket(client)
    file.seek(0)
    client.put_object(
        Bucket=settings.OBJECT_STORAGE_BUCKET,
        Key=key,
        Body=file,
        ContentType=content_type,
    )


def get_private_object(key):
    return storage_client().get_object(Bucket=settings.OBJECT_STORAGE_BUCKET, Key=key)


def delete_private_object(key):
    client = storage_client()
    client.delete_object(Bucket=settings.OBJECT_STORAGE_BUCKET, Key=key)
