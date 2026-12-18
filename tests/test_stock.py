"""Tests for the stock core module."""

from unittest.mock import AsyncMock, patch

import pytest

from grocy_mcp.core.stock import (
    stock_add,
    stock_barcode_lookup,
    stock_consume,
    stock_expiring,
    stock_inventory,
    stock_open,
    stock_overview,
    stock_product_info,
    stock_search,
    stock_transfer,
)
from grocy_mcp.exceptions import GrocyResolveError, GrocyValidationError


@pytest.fixture
def mock_client():
    client = AsyncMock()
    client.get_stock.return_value = [
        {"product_id": 1, "amount": 3, "product": {"id": 1, "name": "Milk", "location_id": 1}}
    ]
    client.get_volatile_stock.return_value = {
        "expiring_products": [{"product_id": 1, "amount": 3, "product": {"id": 1, "name": "Milk"}}],
        "expired_products": [],
        "missing_products": [],
    }
    client.get_objects.return_value = [
        {"id": 1, "name": "Milk"},
        {"id": 2, "name": "Bread"},
    ]
    client.add_stock.return_value = [{"id": 10}]
    client.consume_stock.return_value = [{"id": 10}]
    return client


async def test_stock_overview(mock_client):
    result = await stock_overview(mock_client)
    assert "Milk" in result
    assert "3" in result


async def test_stock_expiring(mock_client):
    result = await stock_expiring(mock_client)
    assert "Milk" in result


async def test_stock_add(mock_client):
    with patch("grocy_mcp.core.stock.resolve_product", return_value=1) as mock_resolve:
        result = await stock_add(mock_client, "Milk", 2.0)
        mock_resolve.assert_called_once_with(mock_client, "Milk")
        mock_client.add_stock.assert_called_once_with(1, 2.0)
        assert "added" in result.lower() or "milk" in result.lower()


async def test_stock_consume(mock_client):
    with patch("grocy_mcp.core.stock.resolve_product", return_value=1):
        result = await stock_consume(mock_client, "Milk", 1.0)
        mock_client.consume_stock.assert_called_once_with(1, 1.0)
        assert result


async def test_stock_search(mock_client):
    result = await stock_search(mock_client, "Milk")
    assert "Milk" in result


async def test_stock_product_info(mock_client):
    mock_client.get_stock_product.return_value = {
        "product": {"id": 1, "name": "Milk"},
        "stock_amount": 3,
        "next_best_before_date": "2026-04-01",
    }
    with patch("grocy_mcp.core.stock.resolve_product", return_value=1):
        result = await stock_product_info(mock_client, "Milk")
        mock_client.get_stock_product.assert_called_once_with(1)
        assert "Milk" in result


async def test_stock_transfer(mock_client):
    mock_client.transfer_stock.return_value = [{"id": 10}]
    with (
        patch("grocy_mcp.core.stock.resolve_product", return_value=1),
        patch("grocy_mcp.core.stock.resolve_location", return_value=2),
    ):
        mock_client.get_stock_entries.return_value = [
            {"stock_id": "s1", "amount": 3, "best_before_date": "2026-04-01", "location_id": 1}
        ]
        result = await stock_transfer(mock_client, "Milk", 1.0, "Fridge")
        # Grocy requires location_id_from: it is auto-detected from the single stock location.
        mock_client.transfer_stock.assert_called_once_with(1, 1.0, 2, from_location_id=1)
        assert result


async def test_stock_inventory(mock_client):
    mock_client.inventory_stock.return_value = [{"id": 10}]
    with patch("grocy_mcp.core.stock.resolve_product", return_value=1):
        result = await stock_inventory(mock_client, "Milk", 5.0)
        mock_client.inventory_stock.assert_called_once_with(1, 5.0)
        assert result


async def test_stock_open(mock_client):
    mock_client.open_stock.return_value = [{"id": 10}]
    with patch("grocy_mcp.core.stock.resolve_product", return_value=1):
        result = await stock_open(mock_client, "Milk", 1.0)
        mock_client.open_stock.assert_called_once_with(1, 1.0)
        assert result


async def test_stock_barcode_lookup(mock_client):
    mock_client.get_stock_by_barcode.return_value = {
        "product": {"id": 1, "name": "Milk"},
        "stock_amount": 3,
    }
    result = await stock_barcode_lookup(mock_client, "1234567890")
    mock_client.get_stock_by_barcode.assert_called_once_with("1234567890")
    assert "Milk" in result


async def test_stock_overview_empty(mock_client):
    mock_client.get_stock.return_value = []
    result = await stock_overview(mock_client)
    assert result == "No stock found."


async def test_stock_overview_format(mock_client):
    result = await stock_overview(mock_client)
    assert "Current stock:" in result
    assert "[1] Milk" in result


async def test_stock_expiring_empty(mock_client):
    mock_client.get_volatile_stock.return_value = {
        "expiring_products": [],
        "expired_products": [],
        "missing_products": [],
    }
    result = await stock_expiring(mock_client)
    assert "No expiring, expired, or missing products found." in result


async def test_stock_add_quotes_name(mock_client):
    with patch("grocy_mcp.core.stock.resolve_product", return_value=1):
        result = await stock_add(mock_client, "Milk", 2.0)
        assert "'Milk'" in result


async def test_stock_consume_quotes_name(mock_client):
    with patch("grocy_mcp.core.stock.resolve_product", return_value=1):
        result = await stock_consume(mock_client, "Milk", 1.0)
        assert "'Milk'" in result


async def test_stock_transfer_quotes_names(mock_client):
    mock_client.transfer_stock.return_value = [{"id": 10}]
    with (
        patch("grocy_mcp.core.stock.resolve_product", return_value=1),
        patch("grocy_mcp.core.stock.resolve_location", return_value=2),
    ):
        mock_client.get_stock_entries.return_value = [
            {"stock_id": "s1", "amount": 3, "best_before_date": "2026-04-01", "location_id": 1}
        ]
        result = await stock_transfer(mock_client, "Eggs", 3.0, "Fridge")
        assert "'Eggs'" in result
        assert "'Fridge'" in result


async def test_stock_inventory_quotes_name(mock_client):
    mock_client.inventory_stock.return_value = [{"id": 10}]
    with patch("grocy_mcp.core.stock.resolve_product", return_value=1):
        result = await stock_inventory(mock_client, "Milk", 5.0)
        assert "'Milk'" in result


async def test_stock_open_quotes_name(mock_client):
    mock_client.open_stock.return_value = [{"id": 10}]
    with patch("grocy_mcp.core.stock.resolve_product", return_value=1):
        result = await stock_open(mock_client, "Milk", 1.0)
        assert "'Milk'" in result


async def test_stock_search_uses_bracket_ids(mock_client):
    mock_client.get_objects.side_effect = [
        [{"id": 1, "name": "Milk"}, {"id": 2, "name": "Bread"}],
        [],
    ]
    result = await stock_search(mock_client, "Milk")
    assert "[1] Milk" in result


async def test_stock_search_no_results(mock_client):
    mock_client.get_objects.side_effect = [
        [{"id": 1, "name": "Milk"}],
        [],
    ]
    result = await stock_search(mock_client, "Cheese")
    assert "No products found matching 'Cheese'." in result


# --- stock_transfer: source resolution ---

ENTRIES = [
    {"stock_id": "e1", "amount": 5, "best_before_date": "2027-07-15", "location_id": 19},
    {"stock_id": "e2", "amount": 10, "best_before_date": "2027-08-05", "location_id": 17},
]


@pytest.fixture
def transfer_client(mock_client):
    mock_client.transfer_stock.return_value = [{"id": 1}]
    mock_client.get_stock_entries.return_value = [dict(e) for e in ENTRIES]
    return mock_client


def _patch_resolve(location_ids):
    """Patch product -> 143 and resolve_location by a name -> id mapping."""

    async def fake_location(_client, name):
        return location_ids[name]

    return (
        patch("grocy_mcp.core.stock.resolve_product", return_value=143),
        patch("grocy_mcp.core.stock.resolve_location", side_effect=fake_location),
    )


async def test_stock_transfer_explicit_from_location(transfer_client):
    p, loc = _patch_resolve({"Upper": 21, "Lower": 17})
    with p, loc:
        await stock_transfer(transfer_client, "Pummaro", 8, "Upper", from_location="Lower")
    transfer_client.transfer_stock.assert_called_once_with(143, 8, 21, from_location_id=17)
    transfer_client.get_stock_entries.assert_not_called()


async def test_stock_transfer_single_location_is_auto_detected(transfer_client):
    transfer_client.get_stock_entries.return_value = [dict(ENTRIES[1])]
    p, loc = _patch_resolve({"Upper": 21})
    with p, loc:
        await stock_transfer(transfer_client, "Pummaro", 8, "Upper")
    transfer_client.transfer_stock.assert_called_once_with(143, 8, 21, from_location_id=17)


async def test_stock_transfer_multiple_locations_requires_source(transfer_client):
    p, loc = _patch_resolve({"Upper": 21})
    with p, loc, pytest.raises(GrocyResolveError, match="several locations"):
        await stock_transfer(transfer_client, "Pummaro", 8, "Upper")
    transfer_client.transfer_stock.assert_not_called()


async def test_stock_transfer_no_stock_raises(transfer_client):
    transfer_client.get_stock_entries.return_value = []
    p, loc = _patch_resolve({"Upper": 21})
    with p, loc, pytest.raises(GrocyResolveError, match="No stock"):
        await stock_transfer(transfer_client, "Pummaro", 8, "Upper")


async def test_stock_transfer_ignores_empty_entries(transfer_client):
    transfer_client.get_stock_entries.return_value = [
        {"stock_id": "gone", "amount": 0, "best_before_date": "2027-01-01", "location_id": 19},
        dict(ENTRIES[1]),
    ]
    p, loc = _patch_resolve({"Upper": 21})
    with p, loc:
        await stock_transfer(transfer_client, "Pummaro", 8, "Upper")
    transfer_client.transfer_stock.assert_called_once_with(143, 8, 21, from_location_id=17)


async def test_stock_transfer_by_due_date_selects_entry(transfer_client):
    p, loc = _patch_resolve({"Upper": 21})
    with p, loc:
        await stock_transfer(transfer_client, "Pummaro", 8, "Upper", best_before_date="2027-08-05")
    transfer_client.transfer_stock.assert_called_once_with(
        143, 8, 21, from_location_id=17, stock_entry_id="e2"
    )


async def test_stock_transfer_by_due_month_selects_entry(transfer_client):
    p, loc = _patch_resolve({"Upper": 21})
    with p, loc:
        await stock_transfer(transfer_client, "Pummaro", 8, "Upper", best_before_date="2027-08")
    transfer_client.transfer_stock.assert_called_once_with(
        143, 8, 21, from_location_id=17, stock_entry_id="e2"
    )


async def test_stock_transfer_due_date_no_match_lists_available(transfer_client):
    p, loc = _patch_resolve({"Upper": 21})
    with p, loc, pytest.raises(GrocyResolveError, match="2027-07-15"):
        await stock_transfer(transfer_client, "Pummaro", 8, "Upper", best_before_date="2030-01-01")
    transfer_client.transfer_stock.assert_not_called()


async def test_stock_transfer_due_date_matching_several_entries_is_ambiguous(transfer_client):
    transfer_client.get_stock_entries.return_value = [
        {"stock_id": "a", "amount": 1, "best_before_date": "2027-08-05", "location_id": 17},
        {"stock_id": "b", "amount": 1, "best_before_date": "2027-08-05", "location_id": 19},
    ]
    p, loc = _patch_resolve({"Upper": 21})
    with p, loc, pytest.raises(GrocyResolveError, match="Multiple stock entries"):
        await stock_transfer(transfer_client, "Pummaro", 1, "Upper", best_before_date="2027-08-05")
    transfer_client.transfer_stock.assert_not_called()


async def test_stock_transfer_due_date_disambiguated_by_from_location(transfer_client):
    transfer_client.get_stock_entries.return_value = [
        {"stock_id": "a", "amount": 1, "best_before_date": "2027-08-05", "location_id": 17},
        {"stock_id": "b", "amount": 1, "best_before_date": "2027-08-05", "location_id": 19},
    ]
    p, loc = _patch_resolve({"Upper": 21, "Left": 19})
    with p, loc:
        await stock_transfer(
            transfer_client,
            "Pummaro",
            1,
            "Upper",
            from_location="Left",
            best_before_date="2027-08-05",
        )
    transfer_client.transfer_stock.assert_called_once_with(
        143, 1, 21, from_location_id=19, stock_entry_id="b"
    )


async def test_stock_transfer_by_stock_entry_id(transfer_client):
    p, loc = _patch_resolve({"Upper": 21})
    with p, loc:
        await stock_transfer(transfer_client, "Pummaro", 8, "Upper", stock_entry_id="e2")
    transfer_client.transfer_stock.assert_called_once_with(
        143, 8, 21, from_location_id=17, stock_entry_id="e2"
    )


async def test_stock_transfer_unknown_stock_entry_id(transfer_client):
    p, loc = _patch_resolve({"Upper": 21})
    with p, loc, pytest.raises(GrocyResolveError, match="not found"):
        await stock_transfer(transfer_client, "Pummaro", 8, "Upper", stock_entry_id="nope")
    transfer_client.transfer_stock.assert_not_called()


async def test_stock_transfer_invalid_due_date(transfer_client):
    p, loc = _patch_resolve({"Upper": 21})
    with p, loc, pytest.raises(GrocyValidationError, match="Invalid date"):
        await stock_transfer(transfer_client, "Pummaro", 8, "Upper", best_before_date="08/2027")
    transfer_client.transfer_stock.assert_not_called()


# --- utils.normalize_due_date ---


def test_normalize_due_date():
    from grocy_mcp.core.utils import normalize_due_date

    assert normalize_due_date("2028-12-31") == "2028-12-31"
    assert normalize_due_date("2028-12") == "2028-12-31"
    assert normalize_due_date("2028-02") == "2028-02-29"  # leap year
    assert normalize_due_date("2027-02") == "2027-02-28"
    assert normalize_due_date(" 2027-08 ") == "2027-08-31"
    for bad in ("12/2028", "2028-13", "2028-02-30", "", "tomorrow"):
        with pytest.raises(GrocyValidationError):
            normalize_due_date(bad)
