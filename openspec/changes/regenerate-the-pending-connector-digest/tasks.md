## 1. Generator

- [x] 1.1 `scripts/dump-tool-schemas.py` sets both pending digest fields while `refresh_required` is true, and leaves a registered attestation unchanged.
- [x] 1.2 Running the generator on a stale pending digest restores the current fingerprint byte for byte; running it on a current one leaves the file unchanged.

## 2. Delivery

- [ ] 2.1 Archive this change in the delivery that ships it, after the merge.
