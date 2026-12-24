---
paths:
  - "src/**"
  - "projects/**"
  - "tests/**"
---

# Testing

- Test observable behavior, not the internal shape of a pattern.
- Tests run offline: use in-memory fakes for databases, queues and remote services. Keep real-service checks separate
  and opt-in.
- Control time, randomness and concurrency. Inject clocks and seeds; never rely on `sleep` for ordering.
- For distributed behavior, cover the failure paths: timeout, retry, duplicate, reordering and partial failure.
- A simulation shows how the model behaves. It is not evidence of production performance.
