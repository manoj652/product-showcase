# Add a demo

You need a product with a command-line tool that installs with `pip` from a public repository and runs without an API key.

## 1. Add the product

In `showcase.yaml`, under the command it installs:

```yaml
products:
  payops:
    name: payments-ops-agent
    repo: https://github.com/manoj652/payments-ops-agent
    commit: f25e75ef0ba3cab29d9de48853eab12d305157a4
    volatile: ['RUN-[0-9a-f]{12}']   # text that differs on every run
```

Then add the demo's name to `demos:`, in the place it should have on the front page.

## 2. Write the story

Create `demos/<name>.yaml`. Start from what the customer needs, not from what the product can do.

```yaml
product: payops
title: Working the failed-payments queue
customer: Payments company, operations team     # made up, and never a real company
problem: >-
  When a payment times out, nobody knows yet whether the money moved.
must_have:
  - A payment that may already have gone through is never sent again blind.
result: "{exceptions} payments out of {payments} need a decision."   # shown on the front page
strip: {screen: approve/1, line: WIRE is DOWN}                       # the printed line shown beside it
stand_in: true          # recorded without calling an AI model, and the page will say so

steps:
  - id: day
    title: A business day goes through the gateway
    say: "{payments} payments go in and {exceptions} are left over. The agent proposes what to do about each."
    run:
      - payops day --seed 1
      - payops run
    facts:              # each number in the story, and where the product prints it
      payments: '"payments": (\d+)'
      exceptions: '"exceptions": (\d+)'
    question: How many of your payments end the day in a queue like this?

  - id: approve
    title: A named person approves
    say: Only then does money move.
    run: payops approve RRT-00002 --approver "Jordan Ellis"
    mark: [submitted on WIRE]       # text to highlight
    what_if:
      - ask: What if a rail goes down just before someone approves?
        answer: The approval is refused.
        run:
          - payops rail WIRE DOWN
          - payops approve RRT-00002 --approver "Jordan Ellis"
        exit: 1                     # it should fail, and the check makes sure it did

pilot:
  needs: [One day's exception queue, with customer details removed.]
  plan: ["First week: replay that day and compare every decision with what your team did."]
  done_when: No payment is sent twice.
  limits: [The rails are simulated.]
```

Some things worth knowing:

- `{payments}` works in `result`, `say` and `answer`. Numbers typed by hand are refused in all the story's text, apart
  from "one" and "once". Questions for the customer and the first project can say what they like.
- Steps share a folder, so each one sees what the last one did. A what-if runs in a copy made just before its step, or just
  after it with `after: true`.
- Use `excerpt: {start: ..., end: ...}` on a long printout. The rest is folded away, not dropped.
- `strip` can point at a step (`approve`) or at one of its what-ifs (`approve/1` is the first).

## 3. Choose the commands

A demo can only run commands that a customer could paste into a Linux shell:

| Command | For |
|---|---|
| `payops day --seed 1` | the product |
| `PAYOPS_HOME=x payops queue` | the product with a setting |
| `echo '{"id": 1}' \| payops listen` | the product with input |
| `cat .payops/outbox/notices/NTC-00001.md` | showing a file it wrote |
| `sed -i 's/NOT READY/READY/' reports/demo/report.html` | playing someone who edits a file |

Nothing goes through a shell, so pipes, redirects and other programs are refused.

## 4. Record it, check it, look at it

```bash
showcase record <name>
showcase check
showcase build
```

`check` explains anything it won't accept. Commit the recording with the demo, so the diff shows what a customer will see.
Recording again leaves the file alone if only run ids and the like have changed.

## Move a product to a newer version

Change its `commit`, run `showcase record`, and read the diff. If a sentence in the story is no longer true, the numbers in
it update by themselves but the words don't.
