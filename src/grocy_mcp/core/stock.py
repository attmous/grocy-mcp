"""Core stock management functions for Grocy."""

from __future__ import annotations

from grocy_mcp.client import GrocyClient
from grocy_mcp.core.resolve import resolve_location, resolve_product
from grocy_mcp.core.utils import normalize_due_date
from grocy_mcp.exceptions import GrocyResolveError


async def stock_overview(client: GrocyClient) -> str:
    """Return a formatted overview of current stock."""
    items = await client.get_stock()
    if not items:
        return "No stock found."
    lines = ["Current stock:"]
    for item in items:
        product = item.get("product") or {}
        name = product.get("name", f"Product {item.get('product_id')}")
        amount = item.get("amount", 0)
        lines.append(f"  [{item.get('product_id', '?')}] {name} — {amount}")
    return "\n".join(lines)


async def stock_expiring(client: GrocyClient) -> str:
    """Return products that are expiring soon or already expired."""
    volatile = await client.get_volatile_stock()
    expiring = volatile.get("expiring_products", [])
    expired = volatile.get("expired_products", [])
    missing = volatile.get("missing_products", [])

    lines = []

    if expiring:
        lines.append("Expiring soon:")
        for item in expiring:
            product = item.get("product") or {}
            name = product.get("name", f"Product {item.get('product_id')}")
            lines.append(f"  {name}")

    if expired:
        lines.append("Expired:")
        for item in expired:
            product = item.get("product") or {}
            name = product.get("name", f"Product {item.get('product_id')}")
            lines.append(f"  {name}")

    if missing:
        lines.append("Missing (below min stock):")
        for item in missing:
            product = item.get("product") or {}
            name = product.get("name", f"Product {item.get('product_id')}")
            lines.append(f"  {name}")

    if not lines:
        return "No expiring, expired, or missing products found."

    return "\n".join(lines)


async def stock_product_info(client: GrocyClient, product: str) -> str:
    """Return detailed stock information for a specific product."""
    product_id = await resolve_product(client, product)
    info = await client.get_stock_product(product_id)

    product_data = info.get("product") or {}
    name = product_data.get("name", f"Product {product_id}")
    amount = info.get("stock_amount", 0)
    best_before = info.get("next_best_before_date", "unknown")

    return f"Product: {name}\n  In stock: {amount}\n  Next best before: {best_before}"


async def stock_add(client: GrocyClient, product: str, amount: float, **kwargs) -> str:
    """Add stock for a product."""
    product_id = await resolve_product(client, product)
    await client.add_stock(product_id, amount, **kwargs)
    return f"Added {amount} of '{product}' to stock."


async def stock_consume(client: GrocyClient, product: str, amount: float, **kwargs) -> str:
    """Consume stock for a product."""
    product_id = await resolve_product(client, product)
    await client.consume_stock(product_id, amount, **kwargs)
    return f"Consumed {amount} of '{product}' from stock."


def _describe_entries(entries: list[dict]) -> str:
    return ", ".join(
        f"{e.get('amount')} @ location {e.get('location_id')} "
        f"(best before {e.get('best_before_date')}, entry {e.get('stock_id')})"
        for e in entries
    )


async def stock_transfer(
    client: GrocyClient,
    product: str,
    amount: float,
    to_location: str,
    from_location: str | None = None,
    best_before_date: str | None = None,
    stock_entry_id: str | None = None,
) -> str:
    """Transfer stock to a different location.

    Grocy needs to know where the stock currently is. The source is determined as follows:

    1. ``stock_entry_id`` given: that exact entry is moved (its location is the source).
    2. ``best_before_date`` given: the single entry with that due date (optionally restricted
       to ``from_location``) is moved.
    3. ``from_location`` given: stock is taken from that location (oldest due date first).
    4. Otherwise the product must be stored in exactly one location, which is used as source.

    Args:
        client: Grocy client.
        product: Product name or numeric ID.
        amount: Quantity to transfer.
        to_location: Destination location name or ID.
        from_location: Source location name or ID.
        best_before_date: Select the entry with this due date (``YYYY-MM-DD`` or ``YYYY-MM``,
            matched against the whole month for the latter).
        stock_entry_id: Grocy stock entry ID (``stock_id``) to move stock from.

    Raises:
        GrocyResolveError: If the source cannot be determined unambiguously.
    """
    product_id = await resolve_product(client, product)
    to_location_id = await resolve_location(client, to_location)
    from_location_id = (
        await resolve_location(client, from_location) if from_location is not None else None
    )

    if stock_entry_id is not None or best_before_date is not None or from_location_id is None:
        entries = await client.get_stock_entries(product_id)
        entries = [e for e in entries if float(e.get("amount") or 0) > 0]

        if stock_entry_id is not None:
            matches = [e for e in entries if str(e.get("stock_id")) == stock_entry_id]
            if not matches:
                raise GrocyResolveError(
                    f"Stock entry '{stock_entry_id}' not found for '{product}'. "
                    f"Available: {_describe_entries(entries) or 'none'}."
                )
        else:
            matches = entries
            if from_location_id is not None:
                matches = [e for e in matches if e.get("location_id") == from_location_id]
            if best_before_date is not None:
                wanted = best_before_date.strip()
                exact = normalize_due_date(wanted)  # validates the format
                if len(wanted) == 7:  # YYYY-MM: match the whole month
                    matches = [
                        e for e in matches if str(e.get("best_before_date", "")).startswith(wanted)
                    ]
                else:
                    matches = [e for e in matches if e.get("best_before_date") == exact]
            if not matches:
                raise GrocyResolveError(
                    f"No stock of '{product}' matches the given source. "
                    f"Available: {_describe_entries(entries) or 'none'}."
                )

        locations = {e.get("location_id") for e in matches}
        if best_before_date is not None and stock_entry_id is None and len(matches) > 1:
            raise GrocyResolveError(
                f"Multiple stock entries of '{product}' match that due date: "
                f"{_describe_entries(matches)}. Pass from_location or stock_entry_id."
            )
        if len(locations) > 1:
            raise GrocyResolveError(
                f"'{product}' is stored in several locations: {_describe_entries(matches)}. "
                "Specify from_location (or stock_entry_id) to choose the source."
            )
        from_location_id = locations.pop()
        if stock_entry_id is None and best_before_date is not None:
            stock_entry_id = str(matches[0]["stock_id"])

    kwargs: dict = {"from_location_id": from_location_id}
    if stock_entry_id is not None:
        kwargs["stock_entry_id"] = stock_entry_id
    await client.transfer_stock(product_id, amount, to_location_id, **kwargs)
    source = f" from '{from_location}'" if from_location is not None else ""
    return f"Transferred {amount} of '{product}'{source} to location '{to_location}'."


async def stock_inventory(client: GrocyClient, product: str, new_amount: float) -> str:
    """Set the stock amount for a product via inventory."""
    product_id = await resolve_product(client, product)
    await client.inventory_stock(product_id, new_amount)
    return f"Inventory updated: '{product}' set to {new_amount}."


async def stock_open(client: GrocyClient, product: str, amount: float = 1.0) -> str:
    """Mark stock as opened for a product."""
    product_id = await resolve_product(client, product)
    await client.open_stock(product_id, amount)
    return f"Opened {amount} of '{product}'."


async def stock_search(client: GrocyClient, query: str) -> str:
    """Search for products by name or barcode."""
    products = await client.get_objects("products")
    query_lower = query.lower()
    matches = [p for p in products if query_lower in p.get("name", "").lower()]

    barcodes = await client.get_objects("product_barcodes")
    barcode_ids = {b["product_id"] for b in barcodes if query_lower in b.get("barcode", "").lower()}
    for p in products:
        if p["id"] in barcode_ids and p not in matches:
            matches.append(p)

    if not matches:
        return f"No products found matching '{query}'."

    lines = [f"Products matching '{query}':"]
    for p in matches:
        lines.append(f"  [{p['id']}] {p.get('name', '?')}")
    return "\n".join(lines)


async def stock_barcode_lookup(client: GrocyClient, barcode: str) -> str:
    """Look up stock information by barcode."""
    info = await client.get_stock_by_barcode(barcode)
    product = info.get("product") or {}
    name = product.get("name", f"Barcode {barcode}")
    amount = info.get("stock_amount", 0)
    return f"Barcode {barcode}: {name} — {amount} in stock."
