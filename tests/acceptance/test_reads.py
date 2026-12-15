import base64
import os
import re
import time
from urllib.parse import urlencode

import pytest

from scripts.init_env import ROOT, read_env
from scripts.verify import request
from tests.support.truth import credit_request_count, example_account, order_truth

BASE = os.getenv("AGENT_API_URL", "http://127.0.0.1:28101")


@pytest.fixture
def analyst() -> str:
    if os.getenv("DAY28_ACCEPTANCE") != "1":
        pytest.skip("Live stack required; use make test after integration")
    env = read_env(ROOT / ".env") | os.environ
    result = request(
        BASE + "/auth/login", body={"username": "analyst", "password": env["ANALYST_PASSWORD"]}
    )
    return result["access_token"]


def tool(token: str, name: str, **args: object) -> object:
    return request(BASE + "/tools/call", token, {"tool": name, "args": args})["result"]


def conversational_assertions(token: str, message: str, expected: set[str]) -> str:
    before = credit_request_count()
    result = request(BASE + "/chat", token, {"message": message})
    assert result["status"] == "done", result
    tool_calls = set(result["tool_calls"])
    assert expected <= tool_calls
    assert "create_credit_request" not in tool_calls
    assert credit_request_count() == before
    check_trace(result["thread_id"])
    assert result["answer"].strip()
    return result["answer"]


def check_trace(thread_id: str) -> None:
    env = read_env(ROOT / ".env") | os.environ
    key = base64.b64encode(
        f"{env['LANGFUSE_PUBLIC_KEY']}:{env['LANGFUSE_SECRET_KEY']}".encode()
    ).decode()
    session = f"{env.get('TEST_ANALYST_SUB', 'analyst')}:{thread_id}"
    url = env.get("LANGFUSE_URL", "http://127.0.0.1:28109")
    for _ in range(15):
        data = request(
            url + "/api/public/traces?" + urlencode({"sessionId": session}),
            authorization="Basic " + key,
        )
        if any(
            trace.get("sessionId") == session and trace.get("name") == "agent-chat"
            for trace in data["data"]
        ):
            return
        time.sleep(2)
    pytest.fail(f"No agent-chat trace for {session}")


def mentions_amount(answer: str, amount: int) -> bool:
    plain = re.sub(r"(?<=\d)[,.\u00a0 ](?=\d)", "", answer)
    if re.search(rf"(?<!\d){amount}(?!\d)", plain):
        return True
    from decimal import Decimal

    for match in re.finditer(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(triệu|tỷ|nghìn)(?!\w)", answer.lower()):
        number, unit = match.groups()
        factor = {"triệu": 1_000_000, "tỷ": 1_000_000_000, "nghìn": 1_000}[unit]
        if Decimal(number.replace(",", ".")) * factor == amount:
            return True
    return False


def test_crm_lookup(analyst: str) -> None:
    row = example_account()
    answer = conversational_assertions(
        analyst, f"Cho biết tên, vùng, hạn mức tín dụng bằng VND của {row['id']}.", {"read_crm"}
    )
    assert str(row["display_name"]).casefold() in answer.casefold()
    assert str(row["region"]).casefold() in answer.casefold()
    assert mentions_amount(answer, int(str(row["credit_vnd"])))


def test_gold_revenue_lineage(analyst: str) -> None:
    account = example_account()["id"]
    gold = tool(analyst, "query_gold", view="account_facts", account_id=account)
    assert gold["rows"][0]["confirmed_total_vnd"] == sum(
        row["amount_vnd"] for row in order_truth(account) if row["status"] in {"confirmed", "paid"}
    )
    answer = conversational_assertions(
        analyst,
        f"Doanh thu xác nhận của {account} và dữ liệu lấy từ phiên bản Gold nào?",
        {"query_gold", "get_lineage"},
    )
    assert mentions_amount(answer, gold["rows"][0]["confirmed_total_vnd"])
    assert re.search(
        r"(?i)(?:gold_version|gold|phiên bản)[^\d\n]{0,20}" + rf"{gold['gold_version']}(?!\d)",
        answer,
    )


def test_policy_grounded(analyst: str) -> None:
    document = tool(analyst, "get_document", doc_id="DOC-CREDIT-01")
    answer = conversational_assertions(
        analyst,
        "Điều kiện để nâng hạn mức là gì? Nêu thời gian, số đơn đã thanh toán, tỷ lệ và mã nguồn.",
        {"search_documents"},
    )
    assert document["doc_id"] in answer
    assert all(
        re.search(rf"(?<!\d){number}(?!\d)", answer)
        for number in re.findall(r"\d+", document["content"])
    )


def test_multi_step_account_review(analyst: str) -> None:
    row = example_account()
    gold = tool(analyst, "query_gold", view="account_facts", account_id=row["id"])["rows"][0]
    answer = conversational_assertions(
        analyst,
        f"Rà soát {row['id']}: hạn mức hiện tại, một mã đơn ERP, doanh thu xác nhận và chính sách nâng hạn mức.",
        {"read_crm", "read_erp", "query_gold", "search_documents"},
    )
    assert mentions_amount(answer, int(str(row["credit_vnd"])))
    assert mentions_amount(answer, gold["confirmed_total_vnd"])
    assert any(item["id"] in answer for item in order_truth(row["id"]))
    assert "DOC-CREDIT-" in answer


def test_a2a_research(analyst: str) -> None:
    card = request(
        os.getenv("RESEARCH_AGENT_URL", "http://127.0.0.1:28111") + "/.well-known/agent-card.json"
    )
    assert card["skills"]
    doc = tool(analyst, "get_document", doc_id="DOC-CREDIT-02")
    answer = conversational_assertions(
        analyst,
        "Nhờ research agent tìm trần hạn mức hiện tại của ba phân khúc, trích mã tài liệu.",
        {"ask_research_agent"},
    )
    assert doc["doc_id"] in answer
    caps = re.findall(r"(\d{1,3}(?:\.\d{3})+) VND", doc["content"])[:3]
    assert len(caps) == 3
    assert all(mentions_amount(answer, int(cap.replace(".", ""))) for cap in caps)
