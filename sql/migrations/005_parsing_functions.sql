-- Parsing functions used by the silver models (dbt) to turn bronze text into typed values.
-- Each returns NULL for anything it can't read safely, never an error, so one bad value
-- quarantines one row instead of failing the whole build. Silver decides what NULL means.

-- Date from ISO 'YYYY-MM-DD' or UK 'DD/MM/YYYY' (the convention of these source reports).
-- Impossible dates (e.g. 30/02/2026) return NULL.
CREATE OR REPLACE FUNCTION silver.parse_date_mixed(raw text)
RETURNS date
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
    v text := btrim(raw);
    m text[];
BEGIN
    IF v IS NULL OR v = '' THEN
        RETURN NULL;
    END IF;
    m := regexp_match(v, '^(\d{4})-(\d{2})-(\d{2})$');
    IF m IS NOT NULL THEN
        RETURN make_date(m[1]::int, m[2]::int, m[3]::int);
    END IF;
    m := regexp_match(v, '^(\d{1,2})/(\d{1,2})/(\d{4})$');
    IF m IS NOT NULL THEN
        RETURN make_date(m[3]::int, m[2]::int, m[1]::int);
    END IF;
    RETURN NULL;
EXCEPTION WHEN others THEN   -- out-of-range day or month
    RETURN NULL;
END;
$$;

-- 'D/M/YYYY' dates, i.e. the ones silver had to convert (flagged DATE_DMY_COERCED).
CREATE OR REPLACE FUNCTION silver.is_dmy_date(raw text)
RETURNS boolean
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT coalesce(btrim(raw) ~ '^\d{1,2}/\d{1,2}/\d{4}$', false)
$$;

-- Number from plain text ('1234.5', '-3') or currency text ('£1,234.50', '(£12.00)').
CREATE OR REPLACE FUNCTION silver.parse_money(raw text)
RETURNS numeric
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
    v text := btrim(raw);
    neg boolean;
BEGIN
    IF v IS NULL OR v = '' THEN
        RETURN NULL;
    END IF;
    IF v ~ '^-?\d+(\.\d+)?$' THEN
        RETURN v::numeric;
    END IF;
    IF v ~ '^\(?-?[£$€]?\s?-?\d{1,3}(,\d{3})*(\.\d+)?\)?$' OR v ~ '^\(?-?[£$€]\s?-?\d+(\.\d+)?\)?$' THEN
        neg := (v LIKE '(%)') OR (v LIKE '%-%');
        v := regexp_replace(v, '[^0-9.]', '', 'g');
        RETURN CASE WHEN neg THEN -v::numeric ELSE v::numeric END;
    END IF;
    RETURN NULL;
EXCEPTION WHEN others THEN
    RETURN NULL;
END;
$$;

-- Values that needed currency-text conversion (flagged CURRENCY_TEXT_COERCED).
CREATE OR REPLACE FUNCTION silver.is_currency_text(raw text)
RETURNS boolean
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT coalesce(btrim(raw) !~ '^-?\d+(\.\d+)?$' AND silver.parse_money(raw) IS NOT NULL, false)
$$;

GRANT EXECUTE ON FUNCTION silver.parse_date_mixed(text), silver.is_dmy_date(text),
    silver.parse_money(text), silver.is_currency_text(text) TO if_pipeline;
