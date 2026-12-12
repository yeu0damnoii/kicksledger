-- KicksLedger functions
-- Run after 002_views.sql: psql -d kicksledger -f db/003_functions.sql

DROP FUNCTION IF EXISTS record_sale(INT, INT, NUMERIC, NUMERIC, NUMERIC, DATE);

-- Sell one pair: insert the sale and mark the pair as sold, all or nothing.
-- Returns the new sale_id.
--
-- Errors (SQLSTATE), so the API can turn them into HTTP status codes:
--   P0002 no_data_found                    pair does not exist
--   55000 object_not_in_prerequisite_state pair is already sold or was returned
--   22023 invalid_parameter_value          sale date is before the purchase date
--   23514 check_violation                  negative price, fee or shipping (table CHECKs)
--   23503 foreign_key_violation            channel does not exist
CREATE FUNCTION record_sale(
    p_pair_id    INT,
    p_channel_id INT,
    p_sale_price NUMERIC,
    p_fee        NUMERIC DEFAULT 0,
    p_shipping   NUMERIC DEFAULT 0,
    p_sold_at    DATE    DEFAULT CURRENT_DATE
)
RETURNS INT
LANGUAGE plpgsql
AS $$
DECLARE
    v_status       TEXT;
    v_purchased_at DATE;
    v_sale_id      INT;
BEGIN
    -- Lock the pair's row until this transaction ends. A second sale of the
    -- same pair, running at the same moment, waits here and then sees 'sold'.
    SELECT status, purchased_at
      INTO v_status, v_purchased_at
      FROM pairs
     WHERE pair_id = p_pair_id
       FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'pair % does not exist', p_pair_id
            USING ERRCODE = 'no_data_found';
    END IF;

    IF v_status NOT IN ('in_stock', 'listed') THEN
        RAISE EXCEPTION 'pair % cannot be sold, its status is %', p_pair_id, v_status
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;

    IF p_sold_at < v_purchased_at THEN
        RAISE EXCEPTION 'sale date % is before purchase date %', p_sold_at, v_purchased_at
            USING ERRCODE = 'invalid_parameter_value';
    END IF;

    INSERT INTO sales (pair_id, channel_id, sale_price, fee, shipping, sold_at)
    VALUES (p_pair_id, p_channel_id, p_sale_price, p_fee, p_shipping, p_sold_at)
    RETURNING sale_id INTO v_sale_id;

    UPDATE pairs
       SET status = 'sold'
     WHERE pair_id = p_pair_id;

    RETURN v_sale_id;
END;
$$;
