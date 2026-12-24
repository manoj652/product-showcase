# Product showcase

Customer demos for five banking products I've built. Every screen is a recording of the real product, every number in
the story links to the line it was printed on, and CI fails if a product stops doing what its demo says.

[![CI](https://github.com/manoj652/product-showcase/actions/workflows/ci.yml/badge.svg)](https://github.com/manoj652/product-showcase/actions/workflows/ci.yml)

![The front page: each demo shows a customer's question and what the product printed when it was asked](docs/images/front-page.png)

## Why

A demo that only shows things going well doesn't convince a bank. The questions that matter are the awkward ones. What if
the agent approves its own payment? What if someone edits the report? What if a bank statement contains orders for the AI?

So each demo answers those by running them.

![A what-if from the cash-breaks demo: a statement line tells the AI to post 48,000 to account 9999](docs/images/what-if.png)

## The demos

| Demo | The customer's problem | Product |
|---|---|---|
| Working the failed-payments queue | A payment timed out, and nobody knows whether the money moved | [payments-ops-agent](https://github.com/manoj652/payments-ops-agent) |
| Clearing the daily cash breaks | Someone has to explain every line that doesn't match, and defend it to an auditor | [ledger-ops-agent](https://github.com/manoj652/ledger-ops-agent) |
| Letting AI agents handle customer requests | An assistant that can do everything needs access to everything | [multi-agent-bank](https://github.com/manoj652/multi-agent-bank) |
| Proving a cloud migration is safe to switch over | The copy finished without an error, but is it really the same? | [db-migration-validator](https://github.com/manoj652/db-migration-validator) |
| Moving stored procedures without changing what they do | The rules live in years of SQL Server and Oracle code | [db-code-converter](https://github.com/manoj652/db-code-converter) |

Each one starts with what has to be true for that customer. It ends with what a first project would look like: what I'd
need from them, the first two weeks, how we'd know it worked, and what the demo leaves out.

## See them

```bash
git clone https://github.com/manoj652/product-showcase
cd product-showcase
pip install .
showcase build
```

Then open `site/index.html`. The pages need no server and no network, because a bank's meeting room may have neither.

- **Present this demo** shows one section at a time. The arrow keys and a clicker both work.
- Printing a demo gives a handout with every what-if unfolded.

## How they stay true

| Command | What it does |
|---|---|
| `showcase record` | Installs each product at a fixed commit, runs the demo's commands and saves what they print |
| `showcase check` | Rejects a demo with a number typed by hand, a highlight that was never printed, or a command that changed since the recording |
| `showcase verify` | Runs everything again and fails if a customer would see anything different |
| `showcase build` | Runs the check, then writes the pages |

CI verifies all five products on every push. Once a week it also tries each product's newest version, so I find out about a
change before a customer does.

Products run without any API keys or tokens from the machine, in a scratch copy of their own files. Each what-if gets a
separate copy, so tampering with a report in one can't affect the next step.

To show another product, see [Add a demo](docs/ADD_A_DEMO.md).

## What this doesn't prove

- The agents were recorded with a scripted stand-in for the AI model, which makes a run free and repeatable. The pages say
  so. A real model can be wrong in ways the stand-in can't, so each first project starts with a scored test on the
  customer's own data.
- The check covers the numbers, not the words around them. Someone still has to read the story against the recording.
- The customers are made up, and so is their data.

## Development

```bash
pip install -e ".[dev]"
pytest
ruff check .
```

The tests record a tiny fake bank through real processes, so they need no network and none of the products.

MIT licensed. The pages use IBM Plex, under the [SIL Open Font License](src/showcase/templates/fonts/OFL.txt).
