"""Ingestion / canonical-store shape tests (ticket 7)."""

CANONICAL_COLS = {
    "row_id", "source_month", "period", "voucher_no", "voucher_date", "voucher_type",
    "supplier_code", "supplier_name", "supplier_state", "invoice_no", "invoice_date",
    "grn_no", "grn_date", "item_category", "item_code", "item_desc", "quantity_kg",
    "rate_dc", "gross_amount_dc", "tax_amount_dc", "net_amount_dc", "accounting_status",
    "payment_status", "posting_date", "due_date",
}


def test_schema_columns_present(frame):
    assert CANONICAL_COLS.issubset(set(frame.columns))


def test_row_id_unique_and_sequential(frame):
    assert frame.row_id.is_unique
    assert frame.row_id.min() == 1
    assert frame.row_id.max() == len(frame)


def test_key_columns_not_null(frame):
    for col in ["voucher_no", "supplier_code", "item_code", "gross_amount_dc", "source_month"]:
        assert frame[col].isna().sum() == 0, col


def test_formula_integrity(frame):
    # gross == qty * rate  and  net == gross + tax  (verified clean at ingest)
    assert ((frame.gross_amount_dc - frame.quantity_kg * frame.rate_dc).abs() < 2).all()
    assert ((frame.net_amount_dc - (frame.gross_amount_dc + frame.tax_amount_dc)).abs() < 2).all()


def test_dtypes(frame):
    import pandas as pd
    assert pd.api.types.is_float_dtype(frame.gross_amount_dc)
    assert pd.api.types.is_datetime64_any_dtype(frame.voucher_date)


def test_golden_row_count(frame, golden):
    if not golden:
        import pytest
        pytest.skip("not the reference dataset")
    assert len(frame) == 1533
    assert sorted(frame.source_month.unique()) == ["Apr-26", "Jun-26", "May-26"]
