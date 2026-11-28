-- The Beta request-keyed projection remains available to existing R37 readers.
CREATE TABLE model_receipts (
    request_id text NOT NULL, version text NOT NULL, model_sha256 text NOT NULL,
    received_at timestamptz NOT NULL DEFAULT now(), observation jsonb NOT NULL,
    conflicted boolean NOT NULL DEFAULT false,
    PRIMARY KEY(request_id, version, model_sha256)
);
CREATE INDEX model_receipts_clock ON model_receipts(received_at);
INSERT INTO model_receipts
SELECT request_id, observation->>'version', observation->>'model_sha256', received_at, observation, conflicted
FROM https_research_observations
WHERE observation->>'version' IS NOT NULL AND observation->>'model_sha256' IS NOT NULL;

CREATE TABLE model_inputs (
    request_id text NOT NULL, version text NOT NULL, model_sha256 text NOT NULL,
    receipt_ns bigint NOT NULL, received_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(request_id,version,model_sha256)
);
CREATE INDEX model_inputs_clock ON model_inputs(received_at);

-- Keep the Beta-era identifier and typed payload but make the origin of a
-- reconstructed source observation explicit to every v2 consumer.
ALTER VIEW foundation_records_v2 RENAME TO foundation_records_v2_base;
CREATE VIEW foundation_records_v2 AS
SELECT kind,record_id,schema_version,observed_at,source,provenance,
       CASE WHEN kind='observed_event' THEN 'PROJECTED' ELSE processing_status END AS processing_status,
       CASE WHEN kind='observed_event' THEN 'DERIVED' ELSE assertion_class END AS assertion_class,
       payload
FROM foundation_records_v2_base;
