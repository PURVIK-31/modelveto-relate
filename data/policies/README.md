# data/policies — versioned policy profiles

YAML profiles per `docs/POLICY_SPEC.md` §3, e.g. `strict-permissive.yaml` (created in MV-009). Policy id =
`policy:<name>@<version>`; the exact file bytes are hashed into decisions and certificates, so never edit a
released version in place — bump `version`.

Shipped: `strict-permissive@1` (organization attestations only), `publisher-documented-origin@1` (+ bound publisher
documentation) and `acme-illustrative-strict@1` — an ILLUSTRATIVE example that trusts only the fictional ACME
organization registry in `data/org-registries/` (D-035). Its results are demonstrations, never genuine attestations.
