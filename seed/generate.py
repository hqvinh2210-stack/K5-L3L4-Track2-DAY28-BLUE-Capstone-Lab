import argparse
import hashlib
import random
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TypeAlias

SeedValue: TypeAlias = int | str
REGIONS = (
    "Đông Bắc",
    "Tây Bắc",
    "Đồng bằng sông Hồng",
    "Bắc Trung Bộ",
    "Nam Trung Bộ",
    "Tây Nguyên",
    "Đông Nam Bộ",
    "Đồng bằng sông Cửu Long",
)
CAPS_MILLION = {"sme": 400, "mid": 2_000, "enterprise": 10_000}
BASE = datetime(2025, 1, 1, tzinfo=UTC)
NAMES = ("Minh", "An", "Phú", "Tân", "Hải", "Hoàng", "Đại", "Nam", "Việt", "Thanh")
ENDINGS = ("Sơn", "Hà", "Long", "Thịnh", "Phát", "Hưng", "Xuân", "Thành", "Châu", "Lâm")
LINES = ("Văn phòng phẩm", "Thiết bị", "Phân phối", "Nội thất", "Thương mại", "Dịch vụ")


def sql_value(value: SeedValue) -> str:
    return str(value) if isinstance(value, int) else "'" + value.replace("'", "''") + "'"


def insert(table: str, columns: str, rows: Sequence[tuple[SeedValue, ...]]) -> str:
    values = [", ".join(map(sql_value, row)) for row in rows]
    return f"INSERT INTO {table} ({columns}) VALUES\n(" + "),\n(".join(values) + ");\n"


def generate(seed: int) -> bytes:
    rng = random.Random(seed)
    accounts: list[tuple[SeedValue, ...]] = []
    stamp = lambda: (BASE + timedelta(minutes=rng.randrange(100_000))).isoformat()
    names = [f"{line} {first} {last}" for line in LINES for first in NAMES for last in ENDINGS]
    rng.shuffle(names)
    ids = list(range(1001, 5000))
    rng.shuffle(ids)
    for index in range(220):
        segment = rng.choice(tuple(CAPS_MILLION))
        accounts.append(
            (
                f"C-{ids[index]}",
                "Công ty " + names[index],
                REGIONS[index % len(REGIONS)],
                segment,
                rng.choice(("active", "active", "paused", "pending")),
                rng.randint(10, CAPS_MILLION[segment]) * 1_000_000,
                stamp(),
            )
        )
    orders = [
        (
            f"O-{2001 + i}",
            accounts[i % len(accounts)][0],
            rng.randint(1, 1_000) * 1_000_000,
            ("confirmed" if i < len(accounts) else rng.choice(("confirmed", "paid", "draft"))),
            stamp(),
        )
        for i in range(2_200)
    ]
    requests = [
        (
            f"R-{4001 + i}",
            accounts[i % len(accounts)][0],
            rng.randint(10, 500) * 1_000_000,
            rng.choice(("Dự trữ hàng", "Đơn hàng quý tới", "Mở thêm chi nhánh")),
            rng.choice(("submitted", "approved", "rejected")),
            hashlib.sha256(f"seed:{seed}:{i}".encode()).hexdigest(),
            stamp(),
        )
        for i in range(330)
    ]
    return (
        "BEGIN;\n"
        + insert(
            "crm.accounts",
            "id, display_name, region, segment, status, credit_vnd, updated_at",
            accounts,
        )
        + insert("erp.orders", "id, account_id, amount_vnd, status, updated_at", orders)
        + insert(
            "erp.credit_requests",
            "id, account_id, requested_vnd, reason, status, idempotency_key, updated_at",
            requests,
        )
        + "COMMIT;\n"
    ).encode("utf-8")


def write_seed(output: Path, seed: int) -> str:
    data = generate(seed)
    output.parent.mkdir(parents=True, exist_ok=True)
    if not output.exists() or output.read_bytes() != data:
        temporary = output.with_suffix(".tmp")
        temporary.write_bytes(data)
        temporary.replace(output)
    return hashlib.sha256(data).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=28)
    parser.add_argument("--output", type=Path, default=Path(".work/seed.sql"))
    args = parser.parse_args()
    print(f"SHA-256 {write_seed(args.output, args.seed)}")
