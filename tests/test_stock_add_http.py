"""End-to-end test of stock add through the HTTP layer (respx-mocked Grocy)."""

import json

import httpx
import pytest

from grocy_mcp.client import GrocyClient
from grocy_mcp.core.stock import stock_add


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


async def test_add_posts_due_date_and_location(client, mock_api):
    route = mock_api.post("/stock/products/143/add").mock(
        return_value=httpx.Response(200, json=[{"id": 1}])
    )
    await stock_add(client, "Pummaro", 6, best_before_date="2028-12", location="upper half")
    assert json.loads(route.calls.last.request.content) == {
        "amount": 6,
        "best_before_date": "2028-12-31",
        "location_id": 21,
    }
