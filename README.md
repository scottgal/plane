# Plane · A Very Clean Tree

**Plane is an experimental search engine for reusable code. You describe the behaviour you need. Plane looks for implementations with evidence that they can do the job.**

It's part of [Clean Tree Development](https://mostlylucid.net/blog/clean-tree-development). The aim is to let a coding agent assemble an application from existing source, down to an individual function where that makes sense.

## Why search by behaviour?

We asked a reader for eight bytes. It copied one byte and reported one. It copied another and reported eight. Then it carried on and delivered all eight.

Would you use it?

For a progress bar, no. But suppose your code only asks whether the **first** copy got everything. This reader always answers that question correctly. It only gets confused later.

## Try it

From the repository root, with Python 3 and Z3 on your path, run these two offline searches.

```sh
python3 fetch/composition/phases.py SingleCopy
python3 fetch/composition/phases.py SingleCopy History
```

The first search finds **seven of nine readers** that get the first decision and final count right. Require an accurate progress history too and **three qualify**. [See what happened when we ran the code](fetch/composition/README.md#does-it-matter-when-the-consumer-looks).

## How it works

A **recipe** breaks a requirement into smaller jobs. Each job has a contract describing what it expects and what it promises.

Plane uses tests and source code to find candidates. A search for [“adjacent solids”](RESEARCH.md#the-original-packing-experiment), for example, led from a test of an entire packing algorithm to the small function that decides whether two boxes overlap.

Finding the function leaves an important question open. Do two boxes that share a face count as overlapping? That's where the contract comes in. Plane uses test results, observations from running the code and, for some properties, mathematical proofs to check the answer.

The goal is to reuse that evidence when the assumptions still hold, and check any new code needed to join the pieces together.

The demo rebuilds a small index from saved .NET experiments. Automated assembly of arbitrary applications is still a research goal.

[Research notes and experiments](RESEARCH.md) · [Living specification](SPEC.md) · [Plane Fetch](fetch/README.md) · [Generating missing C#](khloe/README.md)
