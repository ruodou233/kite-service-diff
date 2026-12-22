# Kite Service Diff

Review a Kite x402 service before publishing a changed manifest. Compare two files locally, without a wallet, network calls, API keys or a running server. The output is Markdown suitable for a pull request.

## Try it

From the repository root, with Python 3.11+ on macOS or Linux:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
kite-service-diff examples/weather.yaml examples/candidate.yaml --calls 1000
```

The example intentionally returns **1**. The first file is a real [Kite catalog draft](https://github.com/gokite-ai/kite-x402-services/tree/893a27509648b660bbba626b0da59619a94f04ab/services/open-meteo-weather). The second is a synthetic price increase, not an observed change. [Example report](examples/report.md).

## Contract

`kite-service-diff OLD.yaml NEW.yaml [--calls N]` assumes N calls **to each matched endpoint**, default 1,000, range 1–100,000,000. Costs use USD list prices only. No gas, conversion, traffic prediction or settlement evidence is included.

| Exit | Meaning |
|---|---|
| 0 | No flagged changes. Price decreases, endpoint additions and status-only transitions are informational. |
| 1 | Review a higher price, removed endpoint, network switch, changed payee or added, removed or changed `base_url`. |
| 2 | Input error. Check stderr, file names, quoted prices and addresses, matching service names and unique routes. No partial report. |

Draft and zero-address notices are advisory even on exit 0. Never infer deployment readiness from the exit code. The service address (`base_url`) is compared literally, including case. The report signals the change without printing either URL. Other metadata such as upstream URLs and example bodies are outside the comparison. An endpoint rename appears as removal and addition. Prices accept up to six fractional digits. Quote decimal strings and hex addresses in YAML.

## Architecture and integration

1. `kite_diff.read` loads YAML 1.2 in safe mode, checks the bundled Kite schema with Draft 2020-12 and format validation, and rejects duplicate routes and missing examples on deployed endpoints.
2. `compare` matches a single service by name, endpoints by HTTP method and path. It compares address values case-insensitively and uses Decimal from the original price strings. Endpoint order does not affect the result.
3. `main` writes Markdown to stdout or errors to stderr. No state is persisted. Git provides the baseline. In a catalog checkout with the tool installed, for example:

```sh
git show HEAD:services/open-meteo-weather/service.yaml > /tmp/previous-kite-weather.yaml
kite-service-diff /tmp/previous-kite-weather.yaml services/open-meteo-weather/service.yaml > review.md
```

For CI, preserve the exit code when redirecting. Treat 1 as a request for human review and 2 as an invalid comparison. Use trusted local manifests. This offline subset does not check repository layout, file presence beyond the inputs or changes to the upstream schema. Run the upstream catalog validator before submitting to Kite.

## Development and maintenance

```sh
python -m unittest discover -s tests -v
python -m pip wheel --no-deps . -w dist
```

Install the wheel in a fresh virtual environment for deployment. Dependencies are needed at installation only. No environment variables or secrets are required. On command-not-found, activate the installation environment or run `python -m kite_diff`. Tests cover both sample files, input failures, ordering, amount precision, network and payee transitions. CI also exercises the installed CLI outside the source tree.

Contributions should include a minimal non-sensitive fixture, regression test and changelog entry. When updating the schema, pin the upstream revision, update NOTICE, rerun upstream validation and compare expected outputs. See [NOTICE](NOTICE), [Apache 2.0](LICENSE) and [changelog](CHANGELOG.md). This project is independent of Kite.
