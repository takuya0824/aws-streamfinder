import json
import time

import boto3
from botocore.exceptions import ClientError

from app.config import settings

_client = boto3.client(
    "dynamodb",
    region_name=settings.aws_region,
    endpoint_url=settings.dynamodb_endpoint_url,
)
_resource = boto3.resource(
    "dynamodb",
    region_name=settings.aws_region,
    endpoint_url=settings.dynamodb_endpoint_url,
)
_table = _resource.Table(settings.dynamodb_table_name)


def ensure_table_exists() -> None:
    """Create the cache table if it doesn't exist yet (idempotent).

    In AWS the table is normally provisioned by infra/dynamodb.yml; this exists
    mainly so local dev (DynamoDB Local) doesn't need a separate bootstrap step.
    """
    try:
        _client.describe_table(TableName=settings.dynamodb_table_name)
        return
    except ClientError as e:
        if e.response["Error"]["Code"] != "ResourceNotFoundException":
            raise

    _client.create_table(
        TableName=settings.dynamodb_table_name,
        KeySchema=[{"AttributeName": "cache_key", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "cache_key", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )
    _client.get_waiter("table_exists").wait(TableName=settings.dynamodb_table_name)
    _client.update_time_to_live(
        TableName=settings.dynamodb_table_name,
        TimeToLiveSpecification={"Enabled": True, "AttributeName": "expires_at"},
    )


def get_cached(key: str) -> dict | None:
    item = _table.get_item(Key={"cache_key": key}).get("Item")
    if item is None:
        return None
    # DynamoDB TTL deletion can lag up to ~48h, so re-check expiry ourselves.
    if int(item.get("expires_at", 0)) < int(time.time()):
        return None
    return json.loads(item["payload"])


def put_cached(key: str, payload: dict, ttl_seconds: int) -> None:
    _table.put_item(
        Item={
            "cache_key": key,
            "payload": json.dumps(payload),
            "expires_at": int(time.time()) + ttl_seconds,
        }
    )
