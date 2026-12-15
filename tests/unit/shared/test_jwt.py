"""Spec 01: verify_token phai tu choi 5 truong hop tan cong/hong token."""

import importlib
import time

import jwt as pyjwt
import pytest

from shared.auth import jwt as auth
from shared.contracts.identity import ISSUER


def _payload(**overrides: object) -> dict[str, object]:
    now = int(time.time())
    payload: dict[str, object] = {
        "iss": ISSUER,
        "sub": "user-analyst",
        "role": "analyst",
        "iat": now,
        "exp": now + 600,
    }
    payload.update(overrides)
    return payload


def test_token_hop_le_tra_claims() -> None:
    claims = auth.verify_token(auth.issue("user-analyst", "analyst", 600))
    assert claims.sub == "user-analyst"
    assert claims.role == "analyst"
    assert claims.iss == ISSUER


def test_tu_choi_alg_none() -> None:
    token = pyjwt.encode(_payload(), key="", algorithm="none")
    with pytest.raises(auth.InvalidToken):
        auth.verify_token(token)


def test_tu_choi_sai_issuer() -> None:
    token = pyjwt.encode(_payload(iss="ke-gia-mao"), auth.JWT_SECRET, algorithm="HS256")
    with pytest.raises(auth.InvalidToken):
        auth.verify_token(token)


def test_tu_choi_thieu_exp() -> None:
    payload = _payload()
    del payload["exp"]
    token = pyjwt.encode(payload, auth.JWT_SECRET, algorithm="HS256")
    with pytest.raises(auth.InvalidToken):
        auth.verify_token(token)


def test_tu_choi_token_het_han() -> None:
    now = int(time.time())
    token = pyjwt.encode(
        _payload(iat=now - 1200, exp=now - 600), auth.JWT_SECRET, algorithm="HS256"
    )
    with pytest.raises(auth.TokenExpired):
        auth.verify_token(token)


def test_role_la_tra_forbidden() -> None:
    token = pyjwt.encode(_payload(role="superuser"), auth.JWT_SECRET, algorithm="HS256")
    with pytest.raises(auth.Forbidden):
        auth.verify_token(token)


def test_tu_choi_chu_ky_sai() -> None:
    token = pyjwt.encode(_payload(), "khoa-khac", algorithm="HS256")
    with pytest.raises(auth.InvalidToken):
        auth.verify_token(token)


def test_tu_choi_claim_thua() -> None:
    token = pyjwt.encode(_payload(department="finance"), auth.JWT_SECRET, algorithm="HS256")
    with pytest.raises(auth.InvalidToken):
        auth.verify_token(token)


def test_thieu_jwt_secret_thi_fail_fast(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        importlib.reload(auth)
    monkeypatch.setenv("JWT_SECRET", "test-secret-khong-dung-cho-production")
    importlib.reload(auth)


@pytest.mark.parametrize("header", [None, "", "Token abc", "Bearer", "Bearer    "])
def test_bearer_token_tu_choi_header_sai(header: str | None) -> None:
    with pytest.raises(auth.InvalidToken):
        auth.bearer_token(header)


def test_bearer_token_tach_duoc() -> None:
    assert auth.bearer_token("Bearer abc.def.ghi") == "abc.def.ghi"
    assert auth.bearer_token("bearer abc.def.ghi") == "abc.def.ghi"


def test_ttl_khong_duong_bi_tu_choi() -> None:
    with pytest.raises(ValueError, match="ttl_seconds"):
        auth.issue("user", "analyst", 0)
