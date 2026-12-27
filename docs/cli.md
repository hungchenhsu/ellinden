# Command-line client

`ellinden-cli` is a thin client over the [operations API](api/operations.md)
([ADR-0019](adr/0019-cli.md)). It has one command per API call and adds no
behavior of its own.

Set `ELLINDEN_TOKEN` to the token that `admin connect` printed
([quickstart](quickstart.md#connect-your-agent)), or read it from the credential file of
the quickstart's scripted demo, as here. Every archive on the
[releases page](https://github.com/hungchenhsu/ellinden/releases) has the client too, so you
can use that one instead of building it:

```sh
cargo build --release -p ellinden-cli
export ELLINDEN_TOKEN="$(python3 -c 'import json; print(json.load(open(".ellinden-bootstrap.json"))["token"])')"
target/release/ellinden-cli operations
target/release/ellinden-cli call create_repository --input '{"name":"project"}' --idempotency-key create-project
target/release/ellinden-cli --json call list_repositories
```

| Option | Meaning |
| --- | --- |
| `--url` | HTTP or HTTPS API base URL. Defaults to `ELLINDEN_URL`, then `http://127.0.0.1:8080` |
| `--token-file` | Read the token from a file. Otherwise `ELLINDEN_TOKEN` is used. Tokens are never accepted as arguments |
| `--json` | Print exactly the API's JSON response body on one line, for success and failure alike. For `operations`, print the `tools/list` result |
| `call <operation>` | `POST /v1/operations/<operation>` |
| `--input` | A JSON object, `@path` to read a file, or `-` for standard input. Defaults to `{}` |
| `--idempotency-key` | Sent as `Idempotency-Key`. Reuse it with the same input to retry a mutation safely |
| `operations` | List the operations that the token may call, from MCP `tools/list` |

Token files, input files and standard input must be UTF-8; a byte order mark at
the start is ignored. Windows PowerShell 5.1 writes UTF-16 with `>`, which is
refused with a usage error.

Exit status: `0` success, `1` API error, `2` usage error, `3` the server could
not be reached or did not answer with an API response. With `--json`, standard
output contains only the response body, so scripts can branch on
`error.code`. Without it, results are indented JSON, and errors, retry hints,
and replay notices go to standard error as messages from the selected Fluent catalog.

The CLI selects the first nonempty value of `LC_ALL`, `LC_MESSAGES`, and
`LANG`. It removes any codeset or modifier suffix, treats underscores as
hyphens, and matches the entire language tag without regard to ASCII case.
For example, `zh_TW.UTF-8` selects [Traditional Chinese (Taiwan)](../crates/ellinden-cli/locales/zh-TW/cli.ftl).
An unset or unsupported locale selects [English](../crates/ellinden-cli/locales/en/cli.ftl).
With `--json`, diagnostics also use English. API values and operation
descriptions come from the server. Clap supplies command help and syntax errors.

## HTTPS and private CAs

Set `ELLINDEN_URL` to an HTTPS endpoint or pass it with `--url`. The CLI verifies
the certificate chain and the hostname in the URL. A verification failure exits
with status 3 and leaves standard output empty.

```sh
ellinden-cli --url https://ellinden.example.org --json call list_repositories
```

By default, rustls uses trust anchors loaded from the host. To select a private
CA for one invocation, point `SSL_CERT_FILE` at a PEM bundle containing the CA
certificates you trust. You can also set `SSL_CERT_DIR` to one or more
directories containing PEM files, separated by `:` on Unix or `;` on Windows.
When both variables are set, the loader reads the file and scans the listed
directories without descending into subdirectories. Setting the file or
supplying at least one directory overrides platform store discovery.

```sh
SSL_CERT_FILE=/path/to/private-ca.pem ellinden-cli --url https://ellinden.example.org operations
```

Importing trust anchors does not delegate verification to the operating system.
The loopback tests cover an explicit CA file. Platform store loading on
Windows, macOS and Linux and compatibility with enterprise trust policies,
including native revocation and OS-specific constraints, remain unverified.
See [ADR-0021](adr/0021-cli-tls.md).
