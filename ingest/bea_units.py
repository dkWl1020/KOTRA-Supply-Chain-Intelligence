"""Derive GDP units from official metadata; never assume nominal millions."""
def unit_from_metadata(result,row):
    text=str(row.get('CL_UNIT') or result.get('UnitOfMeasure') or '').strip().lower()
    if text=='thousands of chained 2017 dollars':return 'thousand_chained_2017_usd'
    if text=='millions of chained 2017 dollars':return 'million_chained_2017_usd'
    if text=='thousands of dollars':return 'thousand_current_usd'
    if text=='millions of dollars':return 'million_current_usd'
    return 'bea_unit_unconfirmed'
