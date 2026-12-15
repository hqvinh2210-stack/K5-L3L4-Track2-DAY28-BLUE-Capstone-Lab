import json
import os
from collections.abc import Mapping
from pathlib import Path
from typing import TypeAlias

import boto3
import pyarrow as pa
from botocore.config import Config
from botocore.exceptions import ClientError
from deltalake import DeltaTable, write_deltalake
from deltalake.exceptions import TableNotFoundError

JsonObject: TypeAlias = dict[str, object]


class Lake:
    def __init__(self, local: Path | None = None) -> None:
        self.local = local
        self.options: dict[str, str] = {}
        if local is None:
            endpoint = os.getenv("S3_URL", "http://minio:9000")
            user = os.getenv("S3_USER", "day28storage")
            password = os.environ["MINIO_ROOT_PASSWORD"]
            self.options = {
                "AWS_ENDPOINT_URL": endpoint,
                "AWS_ACCESS_KEY_ID": user,
                "AWS_SECRET_ACCESS_KEY": password,
                "AWS_REGION": "us-east-1",
                "AWS_ALLOW_HTTP": str(endpoint.startswith("http:")).lower(),
                "AWS_S3_ALLOW_UNSAFE_RENAME": "true",
            }
            self.s3 = boto3.client(
                "s3",
                endpoint_url=endpoint,
                aws_access_key_id=user,
                aws_secret_access_key=password,
                region_name="us-east-1",
                config=Config(connect_timeout=3, read_timeout=10, s3={"addressing_style": "path"}),
            )

    def initialize(self) -> None:
        if self.local is not None:
            return
        for bucket in ("lake", "artifacts", "langfuse"):
            try:
                self.s3.head_bucket(Bucket=bucket)
            except ClientError as error:
                if error.response["Error"]["Code"] not in {"404", "NoSuchBucket"}:
                    raise
                self.s3.create_bucket(Bucket=bucket)

    def delta(self, name: str, version: int | None = None) -> DeltaTable | None:
        url = str(self.local / name) if self.local is not None else "s3://lake/" + name
        try:
            return DeltaTable(url, version=version, storage_options=self.options)
        except TableNotFoundError:
            return None

    def read(self, name: str, version: int | None = None) -> pa.Table:
        table = self.delta(name, version)
        if table is None:
            raise LookupError(name)
        return table.to_pyarrow_table()

    def write(self, name: str, data: pa.Table, *, append: bool = False) -> tuple[int, bool]:
        target = self.delta(name)
        if target is not None and not append:
            current = target.to_pyarrow_table().cast(data.schema)
            if current.equals(data):
                return target.version(), False
        url = str(self.local / name) if self.local is not None else "s3://lake/" + name
        write_deltalake(
            url, data, mode="append" if append else "overwrite", storage_options=self.options
        )
        committed = self.delta(name)
        if committed is None:
            raise RuntimeError(f"Delta commit for {name} is missing")
        return committed.version(), True

    def get(self, key: str) -> JsonObject | None:
        if self.local is not None:
            path = self.local / key
            return json.loads(path.read_bytes()) if path.exists() else None
        try:
            response = self.s3.get_object(Bucket="lake", Key=key)
            with response["Body"] as body:
                return json.loads(body.read())
        except ClientError as error:
            if error.response["Error"]["Code"] in {"NoSuchKey", "404"}:
                return None
            raise

    def put(self, key: str, data: Mapping[str, object]) -> None:
        body = json.dumps(dict(data), ensure_ascii=False, sort_keys=True).encode("utf-8")
        if self.local is not None:
            path = self.local / key
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(".tmp")
            temporary.write_bytes(body)
            temporary.replace(path)
        else:
            self.s3.put_object(Bucket="lake", Key=key, Body=body, ContentType="application/json")

    def keys(self, prefix: str) -> list[str]:
        if self.local is not None:
            return [
                p.relative_to(self.local).as_posix()
                for p in self.local.glob(prefix + "**/*")
                if p.is_file()
            ]
        pages = self.s3.get_paginator("list_objects_v2").paginate(Bucket="lake", Prefix=prefix)
        return [item["Key"] for page in pages for item in page.get("Contents", [])]
