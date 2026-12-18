"""End-to-end tests of stock transfer through the HTTP layer (respx-mocked Grocy)."""

import json

import httpx
import pytest

from grocy_mcp.client import GrocyClient
from grocy_mcp.core.stock import stock_transfer
from grocy_mcp.exceptions import GrocyResolveError


@pytest.fixture
async def client(base_url, api_key, mock_api):
    mock_api.get("/objects/products").mock(
        return_value=httpx.Response(200, json=[{"id": 143, "name": "Pummaro"}])
    )
    mock_api.get("/objects/locations").mock(
        return_value=httpx.Response(
            200,
            json=[
                {"id": 17, "name": "Center top cupboard - lower half"},
                {"id": 21, "name": "Center top cupboard - upper half"},
            ],
        )
    )
    async with GrocyClient(base_url, api_key) as c:
        yield c


async def test_transfer_posts_location_id_from(client, mock_api):
    mock_api.get("/stock/products/143/entries").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "stock_id": "s1",
                    "amount": 10,
                    "best_before_date": "2027-08-05",
                    "location_id": 17,
                }
            ],
        )
    )
    route = mock_api.post("/stock/products/143/transfer").mock(
        return_value=httpx.Response(200, json=[{"id": 1}])
    )
    await stock_transfer(client, "Pummaro", 8, "upper half")
    assert json.loads(route.calls.last.request.content) == {
        "amount": 8,
        "location_id_from": 17,
        "location_id_to": 21,
    }


async def test_transfer_by_due_date_posts_stock_entry_id(client, mock_api):
    mock_api.get("/stock/products/143/entries").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "stock_id": "s0",
                    "amount": 5,
                    "best_before_date": "2027-07-15",
                    "location_id": 17,
                },
                {
                    "stock_id": "s1",
                    "amount": 10,
                    "best_before_date": "2027-08-05",
                    "location_id": 17,
                },
            ],
        )
    )
    route = mock_api.post("/stock/products/143/transfer").mock(
        return_value=httpx.Response(200, json=[{"id": 1}])
    )
    await stock_transfer(client, "Pummaro", 8, "upper half", best_before_date="2027-08")
    assert json.loads(route.calls.last.request.content) == {
        "amount": 8,
        "location_id_from": 17,
        "location_id_to": 21,
        "stock_entry_id": "s1",
    }


async def test_transfer_ambiguous_source_makes_no_post(client, mock_api):
    mock_api.get("/stock/products/143/entries").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "stock_id": "s0",
                    "amount": 5,
                    "best_before_date": "2027-07-15",
                    "location_id": 19,
                },
                {
                    "stock_id": "s1",
                    "amount": 10,
                    "best_before_date": "2027-08-05",
                    "location_id": 17,
                },
            ],
        )
    )
    # No transfer route is mocked: an attempted POST would fail the test (respx rejects it).
    with pytest.raises(GrocyResolveError):
        await stock_transfer(client, "Pummaro", 8, "upper half")
