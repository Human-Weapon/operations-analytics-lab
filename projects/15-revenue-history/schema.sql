CREATE TABLE customer (
    customer_id VARCHAR PRIMARY KEY
);

CREATE TABLE contract (
    contract_id VARCHAR PRIMARY KEY,
    customer_id VARCHAR NOT NULL REFERENCES customer(customer_id)
);

CREATE TABLE region_history (
    customer_id VARCHAR NOT NULL REFERENCES customer(customer_id),
    valid_from VARCHAR NOT NULL,
    valid_until VARCHAR NOT NULL,
    recorded_on VARCHAR NOT NULL,
    region VARCHAR NOT NULL,
    PRIMARY KEY(customer_id, valid_from, recorded_on),
    CHECK (valid_from < valid_until)
);

CREATE TABLE price_history (
    contract_id VARCHAR NOT NULL REFERENCES contract(contract_id),
    valid_from VARCHAR NOT NULL,
    valid_until VARCHAR NOT NULL,
    recorded_on VARCHAR NOT NULL,
    cents INTEGER NOT NULL CHECK (cents > 0),
    PRIMARY KEY(contract_id, valid_from, recorded_on),
    CHECK (valid_from < valid_until)
);

CREATE TABLE invoice (
    invoice_id VARCHAR PRIMARY KEY,
    contract_id VARCHAR NOT NULL REFERENCES contract(contract_id),
    service_day VARCHAR NOT NULL
);

CREATE TABLE quantity_history (
    invoice_id VARCHAR NOT NULL REFERENCES invoice(invoice_id),
    recorded_on VARCHAR NOT NULL,
    units INTEGER NOT NULL CHECK (units > 0),
    PRIMARY KEY(invoice_id, recorded_on)
);

CREATE TABLE receipt (
    receipt_id VARCHAR PRIMARY KEY,
    invoice_id VARCHAR NOT NULL REFERENCES invoice(invoice_id),
    effective_on VARCHAR NOT NULL,
    recorded_on VARCHAR NOT NULL,
    cents INTEGER NOT NULL CHECK (cents > 0),
    CHECK (effective_on <= recorded_on)
);
