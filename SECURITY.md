# Security and privacy

## Report a problem

This repository does not have GitHub's private vulnerability reporting enabled, and it does not publish a security email address.

To report a vulnerability or an unintended disclosure, open an [issue](https://github.com/israelcervantes31416/crypto-futures-quant-lab/issues/new/choose) titled "Private contact request". Say only that you need a private channel. Do not include the details, the affected file, secret values or personal data. I will reply there to agree on one. Responses are best effort.

Ordinary bugs that expose nothing sensitive can go straight to a public issue.

## What is supported

Fixes go to the `main` branch. They cover the [offline quick start](docs/PUBLIC_QUICKSTART.md) and the modules that it tests. Those parts need no third-party packages, credentials or network access.

The historical runtimes and their dependency lists are kept as records and do not receive security updates. Some listed versions have known advisories, so do not install them for new work.

## Use it safely

- `StageStore.load_pickle` in `b26engine/durable.py` uses Python's `pickle`, which can run code while loading. Its checksum detects changes to a file but does not make an unknown file safe. Load only artifacts that you created.
- Keep credentials and local data outside the repository.
