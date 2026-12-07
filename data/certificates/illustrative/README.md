# ILLUSTRATIVE certificates (fictional organization registry)

`demo-local-assistant--acme-illustrative-strict/` was produced under `policy:acme-illustrative-strict@1`, whose only
foundation-root evidence is the **fictional** ACME Corp registry (`data/org-registries/acme-illustrative.yaml`). Its
PASS depends on invented organizational approvals: the bundled `org_attestation` evidence and the
`FOUNDATION_ROOT_EVIDENCED` reason both say `ILLUSTRATIVE`. It verifies offline and replays natively, which proves only
that the decision follows from the bundle — never that ACME exists or approved anything. Real certificates are under
`data/certificates/real/`.
